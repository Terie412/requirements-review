"""Mechanical checks of authoring choices and of an independent reader's trace.

Neither a matching digest nor complete links establish fidelity or independence.
"""

from __future__ import annotations

import re
from pathlib import Path

import z3 as z

from .logic import Logic, Unknown
from .observations import read_json
from .packet import material_id
from .questions import rules_cover
from .regression import contracts
from .review import textmap
from .syntax import quoted
from .terms import SCALAR, Invalid, compose, need

REVIEW_CODES = {
    "match": "对应",
    "missing": "遗漏",
    "unsupported": "无依据",
    "mismatch": "偏差",
    "decision": "待裁决",
    "context": "背景",
}
VERDICTS = {"对应", "遗漏", "无依据", "偏差", "待裁决", "背景"}


def trace(s, source, review=None):
    lines = {i: t for i, t in enumerate(source.splitlines(), 1) if t.strip()}
    need(lines, "需求原文为空")
    digest = material_id(s, source)
    known = {**s.named, **{k: s.origins[k] for k in s.choices}}
    owned = {k: r for k, r in known.items() if r.module == s.name}
    by_line = {n: [] for n in lines}
    by_id = {k: [] for k in owned}
    decisions = []
    if review is not None:
        need(
            type(review) is dict and review.get("digest") == digest,
            "原话或规格已改变，复核材料编号不匹配。请按本次材料重新核对。",
        )
        need(type(review.get("items")) is list and review["items"], "复核结果需要非空 items")
        for i, item in enumerate(review["items"], 1):
            label = f"复核第 {i} 项"
            need(type(item) is dict, label + " 需要一个对象")
            ns, ks = item.get("lines"), item.get("refs")
            if isinstance(ks, list) and all(isinstance(k, str) for k in ks):
                ks = [compose(k) for k in ks]
            v, note = item.get("verdict"), item.get("note")
            if isinstance(v, str):
                v = REVIEW_CODES.get(v, v)
            need(
                isinstance(v, str) and v in VERDICTS and isinstance(note, str) and note.strip(),
                label + " 请填写有效 verdict 和具体 note",
            )
            need(
                type(ns) is list
                and all(type(n) is int and n in lines for n in ns)
                and len(set(ns)) == len(ns),
                label + " 原文行号无效、空行或重复",
            )
            need(
                type(ks) is list
                and all(type(k) is str and k in known for k in ks)
                and len(set(ks)) == len(ks),
                label + " 条款编号无效或重复",
            )
            need(
                (ns or ks or v == "背景")
                and (ns or v in ("无依据", "待裁决", "背景"))
                and (ks or v in ("遗漏", "背景", "待裁决")),
                label + " 缺少行号或条款",
            )
            need(v != "背景" or not ks, label + " 背景不能代替条款依据")
            if v in ("偏差", "待裁决", "遗漏", "无依据"):
                need(
                    isinstance(item.get("scenario"), str) and item["scenario"].strip(),
                    label + " 请用 scenario 记录有区别的情形或无法举例的原因",
                )
            for n in ns:
                by_line[n].append(i)
            for k in ks:
                by_id.setdefault(k, []).append(i)
            decisions.append(
                {
                    **{k: item[k] for k in ("lines", "refs", "note", "scenario") if k in item},
                    "verdict": v,
                }
            )
    return dict(
        digest=digest,
        received=review is not None,
        source=[dict(line=n, text=t, items=by_line[n]) for n, t in lines.items()],
        clauses=[
            dict(id=k, location=known[k].loc, text=known[k].display, items=v)
            for k, v in by_id.items()
        ],
        missingLines=[n for n, v in by_line.items() if not v],
        missingIds=[k for k, v in by_id.items() if not v],
        findings=[i for i, r in enumerate(decisions, 1) if r["verdict"] not in ("对应", "背景")],
        items=decisions,
        scope="仅核对材料编号与双向引用。语义和复核者是否独立需要另行确认。",
    )


def guards(s):
    """Trace potential observers, not proofs that they can catch a given mistake."""
    indirect = {}
    for key in s.order:
        names = {key}
        for dep in s.dependencies[key]:
            names.update(indirect.get(dep, {dep}))
        indirect[key] = names
    observers = {k: set() for k in s.outputs}
    for c in contracts(s):
        fields = c.fields
        if c.row.kind in ("始终", "可达", "终须"):
            fields = {"后" + v for v in fields if v in s.states}
        for field in fields:
            for v in indirect.get(field, ()):
                if v in observers:
                    observers[v].add(c.key)
    return {k: sorted(v) for k, v in observers.items()}


def ranges(s):
    """Flag broad declared output domains. Never infer design bounds by trusting a rule."""
    out = []
    candidates = [
        k
        for k, d in s.outputs.items()
        if d.numeric()
        and d.size() >= 16
        and s.origins[k].kind == "结论"
        and s.origins[k].module == s.name
    ]
    if not candidates:
        return out
    q = Logic(s)
    if not q.query(True):
        raise Invalid("限定无解，不能核对数值范围。请先 check。")
    for k in candidates:
        dom = s.outputs[k]
        val = q.env[k]
        valid = q.valid[k]
        if not q.query(valid):
            out.append(dict(field=k, location=s.origins[k].loc, reason="没有可确定的合法输出"))
            continue
        # Find exact extrema only when at least one outer quarter cannot occur.
        width = dom.size() // 4
        if q.query(z.And(valid, val < dom.lo + width)) and q.query(
            z.And(valid, val > dom.hi - width)
        ):
            continue

        def minimum(sign, lo, hi, valid=valid, val=val):
            while lo < hi:
                mid = (lo + hi) // 2
                if q.query(z.And(valid, sign * val <= mid)):
                    hi = mid
                else:
                    lo = mid + 1
            return lo

        low = minimum(1, dom.lo, dom.hi)
        high = -minimum(-1, -dom.hi, -dom.lo)
        if dom.size() >= 8 * (high - low + 1):
            out.append(
                dict(
                    field=k,
                    location=s.origins[k].loc,
                    declared=[dom.lo, dom.hi],
                    computed=[low, high],
                    unit=dom.kind,
                    reason="声明范围较宽，请对照设计依据确认上下界。",
                )
            )
    return out


POSITIVE = re.compile(
    r"正整数|正数|大于\s*(?:零|0(?!\d|\.\d))|\bpositive\b|greater than (?:zero\b|0(?!\d|\.\d))|"
    r"正の(?:数|整数|値)|(?:0|ゼロ)より大き|양의\s*(?:수|정수)|양수|0보다\s*(?:큰|커)|>\s*0(?!\d|\.\d)",
    re.I,
)
NEGATED_OR_INCLUSIVE = re.compile(
    r"\b(?:non[ -]?positive|not|never|zero or positive|positive or (?:zero|0)|greater than or equal)\b|"
    r"(?:zero|0)\s+or\s+(?:greater|more|positive)\b|"
    r"不(?:是|为|必|要求|一定|大于)|非正|(?:正数|正整数|零|0)\s*(?:或|或者)(?:等于)?\s*(?:零|0|正数|正整数)|"
    r"ではな|でなく|でない|とは限ら|なくても|(?:0|ゼロ)(?:または|も可)|または(?:0|ゼロ)|"
    r"아니|아닌|않|(?:0|영)\s*(?:또는|도 가능)|또는\s*(?:0|영)",
    re.I,
)


def scope_fields(phrase, keys):
    # Match whole Latin identifiers while allowing attached Japanese and
    # Korean particles. Prefer the longest field where domain terms overlap.
    if not keys or not POSITIVE.search(phrase) or NEGATED_OR_INCLUSIVE.search(phrase):
        return set()
    pattern = "|".join(re.escape(k) for k in sorted(keys, key=len, reverse=True))
    return set(re.findall(rf"(?<![A-Za-z0-9_])(?:{pattern})(?![A-Za-z0-9_])", phrase))


def scope_questions(s, sections):
    # This is a reading prompt, never an inferred product restriction.
    result = []
    q = None
    for row in sections:
        prose = quoted(row["text"].split(" ", 1)[1])
        for phrase in re.split(r"[，。、；,;!?！？]|\.(?=\s|$)", prose):
            fields = scope_fields(compose(phrase), s.sources)
            if not fields:
                continue
            for k, d in s.sources.items():
                if not (k in fields and d.numeric() and d.lo <= 0 <= d.hi):
                    continue
                q = q or Logic(s)
                local = [
                    f
                    for f in s.outputs
                    if s.origins[f].module == s.name and s.origins[f].kind == "结论"
                ]
                if not local:
                    continue
                x = q.query(z.And(q.inputs[k] == 0, z.Or(*(q.valid[f] for f in local))), True)
                if x is None:
                    continue
                result.append(
                    dict(
                        location=row["location"],
                        field=k,
                        phrase=phrase,
                        input=s.pretty(x),
                        question=f"文字提到正数，但 {k}=0 时仍有本专题的结论。零值合法、应排除，还是仅某个问题不适用？",
                    )
                )
    return result


def audit(s, source=None, review=None):
    need(review is None or source is not None, "复核结果需与 --source 一起使用")
    table = None
    if source is not None:
        original = Path(source).read_text("utf-8-sig")
        replies = read_json(review) if review is not None else None
        need(review is None or type(replies) is dict, "复核结果必须是对象")
        table = trace(s, original, replies)
    watchers = guards(s)
    fields = []
    for key, domain in s.domains.items():
        origin = s.origins[key]
        if origin.module != s.name:
            continue
        hints = []
        if domain.kind == SCALAR and re.search(
            r"毫秒|秒数|时长|时刻|时间|距离|生命|金额|百分比|基点|冷却|時間|距離|秒間|ミリ秒|クールダウン|体力|金額|"
            r"밀리초|시간|거리|생명력|체력|금액|백분율|재사용|쿨다운|"
            r"(?:^|_)(?:duration|distance|hp|health|amount|percent|seconds|milliseconds|cooldown|ms)(?:_|$)",
            re.sub(r"([a-z])([A-Z])", r"\1_\2", key),
            re.I,
        ):
            hints.append("名称含量纲，类型为无量纲整数。请核对单位和换算。")
        if key in watchers and not watchers[key]:
            hints.append("没有追踪到直接或间接引用它的验收条款。")
        fields.append(
            dict(
                name=key,
                location=origin.loc,
                definition=origin.display,
                checks=watchers.get(key, []),
                hints=hints,
            )
        )
    scope = [
        dict(location=r.loc, text=r.text) for r in s.docs if r.kind == "范围" and r.module == s.name
    ]
    restrictions = [c.row.display for c in s.where] + [
        c.row.display for c in s.applicability.values()
    ]
    limits = []
    scope_checks = []
    error = None
    try:
        limits = ranges(s)
        limits.sort(
            key=lambda x: (
                0
                if "declared" not in x
                else -(x["declared"][1] - x["declared"][0] + 1)
                / (x["computed"][1] - x["computed"][0] + 1)
            )
        )
        scope_checks = scope_questions(s, scope)
    except (Unknown, Invalid) as exc:
        error = str(exc)
    pending = bool(
        s.unused
        or s.choices
        or s.choice_name
        or any(r.question for r in s.rules.values())
        or any(v.kind == "假设" for v in s.facts.values())
        or limits
        or scope_checks
        or any(r["hints"] for r in fields)
        or (table and (table["missingLines"] or table["missingIds"] or table["findings"]))
    )
    return dict(
        status="检查未完成" if error else "有待确认项" if pending else "范围内未见违反",
        id=s.name,
        trace=table,
        fields=fields,
        scope=scope,
        scopeQuestions=scope_checks,
        restrictions=restrictions,
        facts=rules_cover(s),
        wideRanges=limits,
        rangeError=error,
        note="范围文字不自动限制输入。范围估算只看有确定答案的单步结果，不能据此自动缩窄声明。引用过不代表能拦住错误。",
    )


def audit_text(data):
    lines = [data["id"] + "　编写复查　" + data["status"], data["note"]]
    if data["rangeError"]:
        lines.append(data["rangeError"])
    for item in data["wideRanges"]:
        limits = (
            f"声明 {item['declared']}，本版算出 {item['computed']}　" if "computed" in item else ""
        )
        lines.append(f"{item['location']} {item['field']}　{limits}{item['reason']}")
    for field in data["fields"]:
        if field["hints"]:
            lines.append(f"{field['location']} {field['name']}　" + " ".join(field["hints"]))
    for item in data["scopeQuestions"]:
        lines.append(f"{item['location']} {item['question']}　{textmap(item['input'])}")
    for row in data["scope"]:
        lines.append("核对文字　" + row["text"])
    if data["scope"]:
        lines.append(
            "限定与适用　"
            + ("、".join(data["restrictions"]) or "没有单列条件，请一并看字段定义和规则。")
        )
    for row in data["facts"]:
        if row["kind"] == "假设" or not row["linked"]:
            lines.append(f"{row['where']} {row['kind']} {row['id']}　{row['text']}")
    table = data["trace"]
    if not table:
        lines.append("未给原话，无法确认转写忠实度。")
    else:
        lines.extend(["材料编号　" + table["digest"], table["scope"]])
        if not table["received"]:
            lines.append("没有复核结果。请用 pack --source 准备材料，勿附本报告。")
        for k, label in (("missingLines", "未核对原文行"), ("missingIds", "未反查条款")):
            if table[k]:
                lines.append(label + "　" + "、".join(map(str, table[k])))
        for num in table["findings"]:
            item = table["items"][num - 1]
            lines.append(
                f"{item['verdict']}　原文 {item['lines']}　{'、'.join(item['refs'])}　"
                f"{item['note']}　{item['scenario']}"
            )
    return "\n".join(lines)
