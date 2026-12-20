"""Recheck the frozen V1 obligations against V2, including assertions V2 no longer contains."""

from __future__ import annotations

from copy import copy
from dataclasses import dataclass

import z3 as z

from .effects import check_effects
from .logic import Logic
from .spec import Row, Spec
from .terms import need
from .timecheck import explore


@dataclass(frozen=True)
class Obligation:
    key: str
    row: Row
    fields: set[str]


def contracts(s):
    for c in s.checks:
        names = c.expr.names | (c.trigger.names if c.trigger else set())
        yield Obligation(c.key, c.row, names)
    for c in s.cases:
        yield Obligation(c.key, c.row, set(c.given) | set(c.expect))
    for e in s.effects:
        yield Obligation(e["id"], s.named[e["id"]], {e["origin"], e["target"]})


def freeze(baseline, target, items):
    # Do not reparse old assertions against new conversion factors, or inherit V1 rules into V2.
    # Formula trees carry the original units, numeric conversions and enum encodings.
    p = copy(target)
    p.checks = baseline.checks
    p.cases = baseline.cases
    p.effects = baseline.effects
    p.named = {**target.named, **{c.key: c.row for c in items}}
    return p


def evaluate(s, items):
    q = Logic(s)
    report = q.inspect()
    need("空域/" not in report["issues"], "输入范围为空，无法核对承诺。请先 check。")
    graph = explore(s) if s.states else {}
    return q, evaluate_obligations(items, report, check_effects(s), graph)


def evaluate_obligations(items, report, effect_rows, graph):
    """Classify checks against the already-frozen obligations of this analysis."""
    effects = {e["id"]: e for e in effect_rows}
    goals = {g["id"]: g for g in graph.get("obligations", [])}
    data = {}
    for c in items:
        key = c.key
        kind = c.row.kind
        status = "通过"
        observations = []
        if kind in ("始终", "可达", "终须"):
            goal = goals.get(key, {"result": "未定"})
            result = goal["result"]
            observations = [goal] + [
                a for a in graph.get("failures", {}).values() if a["id"] == key
            ]
            if result in ("违反", "不可达", "可能永不兑现"):
                status = "违反"
            elif result not in ("成立", "可达"):
                status = "未决"
        elif kind == "影响":
            e = effects[key]
            observations = [e]
            if e["status"] in ("要求有影响但恒等", "要求不变却有差异"):
                status = "违反"
            elif e["status"] in ("仍有未决", "无法只改这一项"):
                status = "未决"
        else:
            # These are universal or existential single-step questions, including partial examples.
            for entry in report["issues"].values():
                if entry["ids"][:1] != [key]:
                    continue
                if entry["code"] in ("验收不符", "违反保证", "无满足例子"):
                    status = "违反"
                elif entry["code"] in (
                    "例子超出范围",
                    "例子未决",
                    "保证前提不成立",
                    "保证未覆盖",
                    "存在性未决",
                ):
                    if status != "违反":
                        status = "未决"
                else:
                    continue
                observations.append(entry)
        data[key] = {"status": status, "evidence": observations}
    return data


def regress(before: Spec, after: Spec):
    need(
        not before.choice_name and not after.choice_name,
        "候选集合请先逐版检查，没有自动的候选映射。",
    )
    need(
        before.sources == after.sources and before.states == after.states,
        "两版输入或状态定义不同，先明确同名同域映射。",
    )
    need(before.initial == after.initial, "起点不同，请先对齐初态或分别核对可达性。")
    need(set(before.choices) == set(after.choices), "待选口径不同，请先给出解释间的映射。")
    items = list(contracts(before))
    current = {c.key: c for c in contracts(after)}
    for c in items:
        for k in c.fields:
            need(
                before.domains[k] == after.domains.get(k),
                f"旧承诺 {c.key} 依赖的字段 {k} 已删除或改变类型，需要映射。",
            )
        need(
            c.key not in after.named or c.key in current,
            f"旧承诺编号 {c.key} 已改作其他用途，需先核对。",
        )
    a, v1 = evaluate(before, items)
    b, v2 = evaluate(freeze(before, after, items), items)
    need(a.query(b.legal), "两版没有共同合法输入，不能给出回归结论。")
    lost = a.query(z.Not(b.legal), True)
    added = b.query(z.Not(a.legal), True)
    rows = []
    before_keys, after_keys = before.clause_keys(), after.clause_keys()
    for c in items:
        old = v1[c.key]
        new = v2[c.key]
        if c.key not in current:
            change = "删除"
        else:
            now = current[c.key].row
            same = now.text == c.row.text or (
                bool(now.source) != bool(c.row.source) and before_keys[c.key] == after_keys[c.key]
            )
            change = "保留" if same else "改写"
        if new["status"] == "违反":
            outcome = (
                "原有违反"
                if old["status"] == "违反"
                else ("新增违反" if old["status"] == "通过" else "由未决变为违反")
            )
        elif new["status"] == "未决":
            outcome = "现未决"
        elif old["status"] == "通过":
            outcome = "仍满足"
        else:
            outcome = "现满足"
        rows.append(
            dict(
                id=c.key,
                kind=c.row.kind,
                source=c.row.loc,
                original=c.row.display,
                change=change,
                before=old,
                after=new,
                outcome=outcome,
            )
        )
    fail = any(r["after"]["status"] == "违反" for r in rows)
    pending = (
        not rows
        or lost is not None
        or added is not None
        or bool(before.choices)
        or any(r["after"]["status"] == "未决" or r["change"] != "保留" for r in rows)
    )
    return dict(
        old=before.name,
        new=after.name,
        status="有反例" if fail else "有待确认项" if pending else "范围内未见违反",
        removedInput=before.pretty(lost) if lost is not None else None,
        addedInput=after.pretty(added) if added is not None else None,
        readings=list(before.choices),
        contracts=rows,
        note="只核对旧承诺。合法输入按各版限定，例子和保证按单步解释。两版还需分别 check。",
    )


def describe_regression(data):
    from .review import event_name, evidence, textmap

    out = [data["old"] + " → " + data["new"] + "　旧承诺核对　" + data["status"], data["note"]]
    for k, label in [("removedInput", "新版排除的输入示例"), ("addedInput", "新版新增的输入示例")]:
        if data[k] is not None:
            out.append(label + "　" + textmap(data[k]))
    if not data["contracts"]:
        out.append("旧版没有可复核的例子或性质。请确认原始承诺。")
    if data["readings"]:
        out.append("仍有待选口径。逐版 check 查看哪些解释尚未排除。")
    for r in data["contracts"]:
        out.append(
            f"{r['source']}  {r['id']}  {r['kind']}  {r['change']}  {r['before']['status']} → {r['after']['status']}  {r['outcome']}"
        )
        if r["after"]["status"] == "通过":
            continue
        for e in r["after"]["evidence"]:
            if "ids" in e:
                out.append("  " + evidence(e) + "  " + textmap(e.get("input")))
            elif "result" in e:
                out.append("  " + e["result"])
            elif "path" in e:
                path = " → ".join(event_name(t) for t in e["path"])
                if path:
                    out.append("  " + path)
                if e.get("cycle"):
                    out.append("  循环 " + " → ".join(event_name(t) for t in e["cycle"]))
            elif "status" in e:
                out.append("  " + e["status"] + " " + str(e.get("example") or ""))
    return "\n".join(out)
