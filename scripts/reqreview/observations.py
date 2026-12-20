"""Read ordinary JSON observations. Recompute answers instead of accepting reported expectations."""

from __future__ import annotations

import json
import re
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from .finite import accepts, assess
from .terms import BOOL, Invalid, compose, need


def read_json(path):
    def obj(pairs):
        need(len(pairs) == len(dict(pairs)), "JSON 中的键重复")
        return dict(pairs)

    def bad(number):
        raise Invalid("不接受非有限数值 " + number)

    try:
        return json.loads(
            Path(path).read_text("utf-8-sig"), object_pairs_hook=obj, parse_constant=bad
        )
    except ValueError as exc:
        raise Invalid("无法读取 JSON " + str(exc)) from exc


def canonical(dom, value, *, observed=False):
    if observed and value in ("不适用", "na") and value not in dom.labels:
        return None
    if dom.kind == BOOL and type(value) is bool:
        return value
    if dom.numeric() and type(value) is int:
        if observed:
            return value  # Out-of-range readings are evidence of a disagreement.
        value = str(value)
    need(type(value) is str, "字段值需要符合声明的整数、判断或枚举")
    if dom.numeric() and observed and re.fullmatch("-?[0-9]+", value):
        return int(value)
    return dom.encode(value)


@dataclass
class Sample:
    label: int | str
    given: dict
    measured: dict
    point: object
    matched: dict


def field_keys(raw):
    if not isinstance(raw, dict):
        return raw
    fields = {compose(k): v for k, v in raw.items()}
    need(len(fields) == len(raw), "组合字符规范化后字段重复")
    return fields


def read_records(specs, path, *, require_measured):
    data = read_json(path)
    need(type(data) is list and data, "样本需为非空 JSON 数组")
    grouped = defaultdict(list)
    cache = {}
    problems = []
    for n, item in enumerate(data, 1):
        try:
            need(type(item) is dict, "样本必须是 JSON 对象")
            name = item.get("topic", next(iter(specs)) if len(specs) == 1 else None)
            if isinstance(name, str):
                name = compose(name)
            need(type(name) is str and name in specs, "请给出清单中的 topic，收到 " + str(name))
            s = specs[name]
            raw = field_keys(item.get("given"))
            need(
                type(raw) is dict and raw.keys() == s.sources.keys(),
                f"{name} 的 given 要给全且只给输入和当前状态。应给 " + "、".join(s.sources),
            )
            env = {k: canonical(d, raw[k]) for k, d in s.sources.items()}
            key = (name, tuple(env.values()))
            if key not in cache:
                need(accepts(s, env), f"{name} 输入不满足限定")
                cache[key] = assess(s, env)
            p = cache[key]
            raw = field_keys(item.get("measured", {}))
            if type(raw) is dict and s.states:
                names = {f"next({k})": "后" + k for k in s.states}
                mapped = {names.get(k, k): v for k, v in raw.items()}
                need(len(mapped) == len(raw), "同一后继字段不能重复记录")
                raw = mapped
            need(
                type(raw) is dict
                and raw.keys() <= s.outputs.keys()
                and (raw or not require_measured),
                f"{name} 的 measured 需要给出已声明的观测字段",
            )
            observed = {k: canonical(s.outputs[k], v, observed=True) for k, v in raw.items()}
            ok = {}
            for k, value in observed.items():
                d = s.outputs[k]
                if k in p.unresolved or p.env.get(k) != value:
                    problems.append(
                        dict(
                            row=n,
                            topic=name,
                            field=k,
                            given=s.pretty(env),
                            measured="不适用" if value is None else d.pretty(value),
                            expected="不适用" if k in p.inactive else d.pretty(p.env.get(k)),
                            rules=p.matches.get(k, []),
                            unknown=k in p.unresolved,
                        )
                    )
                else:
                    ok[k] = value
            grouped[name].append(Sample(n, env, observed, p, ok))
        except (Invalid, ValueError) as exc:
            raise Invalid(f"第 {n} 条观测　{exc}") from exc
    return grouped, problems


def batch(specs, path):
    grouped, problems = read_records(specs, path, require_measured=False)
    result = []
    for topic, records in grouped.items():
        s = specs[topic]
        for r in records:
            p = r.point
            answer = {
                k: "不适用" if k in p.inactive else d.pretty(p.env.get(k))
                for k, d in s.outputs.items()
            }
            row = dict(
                row=r.label,
                topic=topic,
                given=s.pretty(r.given),
                calculated=answer,
                rules=p.matches,
                issues=p.issues,
            )
            row["measured"] = {
                k: "不适用" if v is None else s.outputs[k].pretty(v) for k, v in r.measured.items()
            }
            row["unmeasured"] = sorted(s.outputs.keys() - r.measured.keys())
            if s.choice_name:
                row["criteria"] = {
                    c.key: c.expr.calc(p.env) if c.expr.names <= p.env.keys() else None
                    for c in s.criteria
                }
            result.append(row)
    return dict(
        rows=sorted(result, key=lambda r: r["row"]),
        differences=problems,
        scope="calculated 是规格推导，只有 measured 是输入文件提供的读数。逐条独立计算，未确认初态可达、候选集合整体或前后连续。",
    )
