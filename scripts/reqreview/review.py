"""One read-only analysis entry point. Results contain the premises, scope and witnesses."""

from __future__ import annotations

import hashlib

from .effects import check_effects
from .finite import example_tests, exhaustive
from .logic import Logic
from .questions import contrast, rules_cover
from .readings import readings
from .relations import analyze_choices
from .sampling import branch_samples, properties
from .timecheck import bounded, explore

HARD = {
    "空域",
    "冲突",
    "遗漏",
    "规则越界",
    "违反不变条件",
    "数值越界",
    "违反保证",
    "例外越界",
    "引用不适用项",
    "例子超出范围",
    "验收不符",
    "待定与裁定并存",
    "无满足例子",
    "候选无解",
    "多解不符",
}
PENDING = {
    "存在性未决",
    "已注明待定",
    "保证未覆盖",
    "例子未决",
    "保证前提不成立",
    "完全被覆盖",
    "条件不可达",
}


def textmap(x):
    if not x:
        return "无额外条件"
    return "，".join(f"{k}={v}" for k, v in x.items())


def evidence(rec):
    code = rec["code"]
    ids = rec.get("ids", [])
    more = rec.get("more", {})
    label = "、".join(ids)
    values = more.get("values", [])
    if code == "保证前提不成立":
        return f"{label} 所说的前提从未发生，不能用它的通过说明该情形已验证。"
    if code == "条件不可达":
        return f"{label} 的条件在限定范围内从不成立。"
    if code == "完全被覆盖":
        return f"{label} 的条件可以成立，但总有例外覆盖它。"
    if code == "例子超出范围":
        return f"{label} 的前提无法补全为合法输入。"
    if code == "保证未覆盖":
        return f"{label} 涉及尚未确定或不适用的结果，无法对所有合法输入判断。"
    if code == "引用不适用项":
        return f"{label} 用到了当前场景不适用的项。"
    if code == "待定与裁定并存":
        return f"{label} 标了待定，其他规则却已经给出结论。"
    if code == "冲突":
        return f"{ids[0]} 要求“{more['field']}”为“{values[0]}”，{ids[1]} 却要求为“{values[1]}”。"
    if code == "同值重叠":
        return f"{label} 同时适用，给出的结果相同。这条提示用于复核重复规定。"
    if code == "遗漏":
        return "有一组允许的输入，所有条款都没有说明“" + label + "”的结果。"
    if code == "已注明待定":
        return more["ask"]
    if code == "数值越界":
        return (
            f"按 {label} 算出的{more['field']}为 {more['value']}，超出声明的范围 {more['range']}。"
        )
    if code == "验收不符":
        return f"例子 {ids[0]} 期望{ids[1]}为 {more['expected']}，按规则得到 {more['actual']}。"
    if code == "例子未决":
        return f"例子 {ids[0]} 对 {ids[1]} 给出了期望，但规则尚无确定答案。"
    if code == "无满足例子":
        return f"{label} 要求至少有一种办法可以做到。但在声明的条件里，一种也找不到。"
    if code == "存在性未决":
        return f"有些结论仍待讨论，不能断定 {label} 提出的目标能否做到。"
    if code == "空域":
        return (
            "所有前提不能同时为真。删除任意一项即可解除这一组内部的矛盾，涉及 "
            + "、".join(more.get("core", []))
            + "。"
        )
    if code == "违反保证":
        return f"{label} 不成立。" + textmap(values)
    if code == "例外越界":
        return f"{ids[0]} 自称是 {ids[1]} 的例外，却使用了后者不适用的输入。"
    if code == "违反不变条件":
        return f"条件 {label} 可被破坏。必须再核对该状态能否从初始状态到达。"
    return code + " · " + label


def inspect(s, sample=True, limit=60000, depth=6, budget=80, seed=27, *, crosscheck=True):
    resolved = Logic(s).inspect()
    exact = (
        exhaustive(s, limit)
        if crosscheck
        else {"skipped": "内存试改不重复逐项枚举，请用 check 复核定稿。"}
    )
    local = resolved["issues"]
    if "skipped" not in exact:
        ref = exact["issues"]
        if local.keys() != ref.keys() or any(
            x["input"] != ref[k]["input"] for k, x in local.items()
        ):
            raise AssertionError(
                "有限枚举与 SMT 的分类或第一个输入不一致 "
                + s.name
                + " "
                + str(local.keys() ^ ref.keys())
            )
        for k in local:
            local[k]["count"] = ref[k]["count"]
    for rec in local.values():
        rec["meaning"] = evidence(rec)
    uncertain = [key for key in s.rules if s.rules[key].question]
    alternatives = contrast(s)
    interpretations = readings(s, HARD)
    relations = analyze_choices(s)
    effects = check_effects(s, crosscheck=crosscheck)
    notes = rules_cover(s)
    unresolved = [x["id"] for x in notes if x["kind"] == "假设"]
    if s.states:
        graph = explore(s, limit=min(limit, 30000))
        sym = bounded(s, depth=depth)
        if graph.get("complete"):
            for k, v in sym["checks"].items():
                entry = next(a for a in graph["obligations"] if a["id"] == k)
                if v["kind"] == "始终":
                    bug = graph["failures"].get("违反不变条件/" + k)
                    expected = len(bug["path"]) if bug else None
                else:
                    expected = len(entry["path"]) if "path" in entry else None
                if expected is not None and expected > depth:
                    expected = None
                if v["witness"] != expected:
                    raise AssertionError("可达性与独立有界展开不符 " + s.name + " " + k)
        relevant = graph.get("local", {})
        errors = [k for k, r in relevant.items() if r["code"] in HARD] + list(
            graph.get("failures", {})
        )
        for k, v in sym["checks"].items():
            if v["kind"] == "始终" and v["witness"] is not None:
                errors.append("违反不变条件/" + k)
        if "空域/" in local and "空域/" not in errors:
            errors += ["空域/"]
        errors = list(dict.fromkeys(errors))
    else:
        graph = None
        sym = None
        errors = [k for k, r in local.items() if r["code"] in HARD]
        if relations:
            errors += relations["problems"]
    errors += [
        e["status"] + "/" + e["id"]
        for e in effects
        if e["status"] in ("要求有影响但恒等", "要求不变却有差异")
    ]
    conditional = []
    if interpretations:
        # A conflict under one reading is not an unconditional rejection of a draft.
        blocked = set().union(*(o["blocked"].keys() for o in interpretations["options"]))
        if interpretations["notRuledOut"]:
            conditional = [k for k in errors if k in blocked]
            errors = [k for k in errors if k not in blocked]
        elif not errors:
            errors = ["没有统一口径"]
    warnings = [x["id"] for x in notes if not x["linked"]]
    open_items = (
        uncertain
        + list(s.choices)
        + unresolved
        + warnings
        + [e["id"] for e in effects if e["status"] in ("仍有未决", "无法只改这一项")]
    )
    status = (
        "有反例"
        if errors
        else (
            "检查未完成"
            if graph and not graph.get("complete")
            else "有待确认项"
            if open_items
            or any(r["code"] in PENDING for r in local.values())
            or (relations and "候选仍未决" in relations["results"])
            else "范围内未见违反"
        )
    )
    report = dict(
        id=s.name,
        title=s.title,
        domain=s.size,
        imports=list(s.files),
        status=status,
        issues=errors,
        facts=notes,
        questions=[{"id": k, "text": s.rules[k].question} for k in uncertain]
        + [{"id": k, "text": v["question"]} for k, v in s.choices.items()],
        references={
            k: {"line": r.row.loc, "text": r.row.display, "basis": r.refs}
            for k, r in s.rules.items()
        },
        inputs=list(s.sources),
        outputs=s.order,
        dependencies={k: sorted(v) for k, v in s.dependencies.items()},
        assumptions=unresolved,
        unlinked=warnings,
        examples=example_tests(s),
        smt=resolved,
        finite={k: v for k, v in exact.items() if k != "issues"},
        variants=alternatives,
        readings=interpretations,
        conditionalIssues=conditional,
        relation=relations,
        effects=effects,
        temporal=graph,
        bounded=sym,
        digest=hashlib.sha256(s.expand().encode("utf8")).hexdigest(),
    )
    if sample and not relations:
        report.update(
            boundary=branch_samples(s, budget, seed), propertyTests=properties(s, budget, seed)
        )
        witness = report["propertyTests"]["witness"]
        if witness and s.states and report["status"] == "检查未完成":
            issue = witness["issue"]
            report["issues"].append(issue["code"] + "/" + "/".join(issue["ids"]))
            report["status"] = "有反例"
    return report


def event_name(t):
    record = t["event"] or t.get("after", t["before"])
    return str(next(iter(record.values()))) if len(record) == 1 else textmap(record)


def summary(x):
    out = [x["title"] + "　｜　" + x["status"], "模块 " + "、".join(x["imports"])]
    if x["temporal"] and "空域/" not in x["smt"]["issues"]:
        d = x["temporal"]
        if not d.get("complete"):
            out.append(d.get("skipped") or "状态图尚未完整，仍有未决或超出预算。")

        if not d.get("skipped"):
            out.append(
                f"从初始状态实际可达 {d['reachable']} 种，类型可以拼出 {d['potential']} 种。"
            )
            for key, issue in d.get("local", {}).items():
                if (
                    issue["code"] == "例子超出范围"
                    and key not in x["smt"]["issues"]
                    and d["complete"]
                ):
                    out.append(
                        "、".join(issue["location"])
                        + "　"
                        + issue["ids"][0]
                        + " 的前态和事件单步合法，但从初态走不到。若要检查防御性处理，请用 assert 或 ask。可达验收另选场景。"
                    )
            for v in d["failures"].values():
                out.append(
                    f"{v['code']} {v['id']}　" + " → ".join(event_name(t) for t in v["path"])
                )
                if v.get("cycle"):
                    out.append("可无限重复　" + " → ".join(event_name(t) for t in v["cycle"]))
            for v in d["obligations"]:
                out.append(v["id"] + " " + v["kind"] + "检查 · " + v["result"])
        for k, v in x["bounded"]["checks"].items():
            bound = x["bounded"]["bound"]
            point = v["witness"]
            description = "违反" if v["kind"] == "始终" else "到达目标"
            detail = (
                f"第 {point} 步{description}"
                if point is not None
                else f"{bound} 步内未发现{description}的路径"
            )
            out.append(f"Z3 有界路径 · {k}　{detail}")
    else:
        exact = x["finite"]
        out.append(
            "Z3 单步检查　"
            + (
                f"逐一核对了 {exact['legal']} 组合法输入"
                if "legal" in exact
                else "跳过枚举，" + exact.get("skipped", "")
            )
        )
    single_step_notice = False
    for item in x["smt"]["issues"].values():
        if x["temporal"] and item["code"] == "违反不变条件":
            # Arbitrary pre-states need not be reachable. Keep raw solver evidence in JSON only.
            continue
        if x["temporal"] and not single_step_notice and item["code"] != "空域":
            out.append("以下为未筛选可达性的单步观察。")
            single_step_notice = True
        out.append("、".join(item["location"]) + " " + item["meaning"])
        if item["input"]:
            out.append("  " + textmap(item["input"]))
    if x["relation"]:
        if not x["relation"]["results"] and x["relation"]["example"]:
            row = x["relation"]["example"]
            out.append(textmap(row["input"]) + "　合规候选 " + "、".join(row["yes"]))
        for k, v in x["relation"]["results"].items():
            out.append(
                k
                + "　"
                + textmap(v["input"])
                + "　"
                + ("、".join(v["yes"]) or "没有合法选择")
                + "　"
                + x["relation"]["mode"]
            )
            if v["core"]:
                out.append("  删除任一项即可解除该组冲突的条款 " + "、".join(v["core"]))
    if x.get("readings"):
        rd = x["readings"]
        out.append(rd["status"] + "。下列口径必须在全部场景采用同一解释。")
        for option in rd["options"]:
            reason = option["blocked"]
            out.append(
                "  "
                + textmap(option["reading"])
                + "　"
                + ("被排除，涉及 " + "、".join(reason) if reason else "没有发现排除它的反例")
            )
        if rd["core"]:
            out.append("  一组足以排除全部口径的检查项 " + "、".join(rd["core"]))
    for v in x["questions"]:
        if not any(item["meaning"] == v["text"] for item in x["smt"]["issues"].values()):
            out.append("待确认 " + v["id"] + " " + v["text"])
    for a in x["variants"]:
        out.append(textmap(a["left"]) + " / " + textmap(a["right"]) + "　" + a["status"])
        for d in a["differences"]:
            out.append(
                "  " + textmap(d["input"]) + "  →  " + d["field"] + f" {d['left']} / {d['right']}"
            )
    for e in x["effects"]:
        out.append(f"{e['id']} 只改变{e['origin']}，观察{e['target']}。{e['status']}")
        if e["example"]:
            w = e["example"]
            out.append(
                f"  {textmap(w['fixed'])}　{w['values'][0]} / {w['values'][1]} → {w['results'][0]} / {w['results'][1]}"
            )
    if x["assumptions"]:
        out.append("暂用假设 " + "、".join(x["assumptions"]))
    if x["unlinked"]:
        out.append("未连到现行条款的依据 " + "、".join(x["unlinked"]))
    if "propertyTests" in x:
        p = x["propertyTests"]
        if "accepted" in x["boundary"]:
            b = x["boundary"]
            out.append(f"边界抽样　{b['accepted']} 组合法输入，{len(b['issues'])} 类问题")
        outcome = "样本中未找到反例" if p["eligibleStarts"] else "没有合法起点，无法判断"
        if p["witness"]:
            w = p["witness"]
            route = (
                " → ".join(textmap(step) for step in w["path"])
                if w["path"]
                else textmap(w["issue"]["input"])
            )
            outcome = w["issue"]["code"] + " " + "/".join(w["issue"]["ids"]) + "　" + route
        out.append(f"Hypothesis　种子 {p['seed']}，预算 {p['maxExamples']}　{outcome}")
    return "\n".join(out)
