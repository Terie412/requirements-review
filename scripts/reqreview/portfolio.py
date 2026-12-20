"""Find the actual users of shared requirements. No directory-wide conflation of alternatives."""

import json

from .logic import Unknown, compare
from .packet import DEFAULT, pack, roots
from .regression import regress
from .review import inspect
from .spec import SPEC, Spec
from .terms import Invalid, need


def joins(s, goal):
    lines = s.raw_rows

    def find(k, ancestors):
        if k in goal:
            return [ancestors + [k]]
        out = []
        for row in lines:
            if row.kind == "引入" and row.module == k:
                out += find(row.text.split()[1], ancestors + [k])
        return out

    return find(s.name, [])


def combine(baseline, proposal):
    need(
        all(
            baseline.files[n].strip() == proposal.files[n].strip()
            for n in set(baseline.files) & set(proposal.files)
        ),
        "同名模块的正文不同，请先对齐基线",
    )
    files = {**baseline.files, **proposal.files}
    name = "joint_" + baseline.name
    need(name not in files, "组合名重复")
    files[name] = (
        f"spec {json.dumps(baseline.title + ' · 提案合并审查', ensure_ascii=False)}\nimport {baseline.name}\nimport {proposal.name}\n"
    )
    return Spec(name, sources=files)


def index_review(proposal, index=DEFAULT, folder=SPEC, packets=None):
    reports = []
    unrelated = []
    for name in roots(index):
        base = Spec(name, folder)
        shared = set(base.files) & set(proposal.files)
        if not shared:
            unrelated.append(name)
            continue
        pre = inspect(base, False)
        row = {
            "root": name,
            "title": base.title,
            "paths": joins(base, shared),
            "shared": sorted(shared),
            "before": pre["status"],
            "beforeIssues": pre["issues"],
        }
        reports.append(row)
        try:
            merged = combine(base, proposal)
            post = inspect(merged, False)
            if packets is not None:
                packets[merged.name] = pack(merged)
        except Invalid as exc:
            row.update(after="无法合并", reason=str(exc))
            continue
        row.update(
            after=post["status"],
            afterIssues=post["issues"],
            new=sorted(set(post["issues"]) - set(pre["issues"])),
            open=post["unlinked"],
            findings=post["smt"]["issues"],
            pending=post["questions"],
            assumptions=post["assumptions"],
            pathsToFailure=(post["temporal"] or {}).get("failures", {}),
            digest=post["digest"],
        )
        try:
            diff = compare(base, merged)
            row["delta"] = diff
        except (Invalid, Unknown) as exc:
            row["needMapping"] = str(exc)
        try:
            row["regression"] = regress(base, merged)
        except (Invalid, Unknown) as exc:
            row["regressionError"] = str(exc)
        if base.states:
            row["note"] = "差异表只比较当前一步，跨步性质请看各自从初态开始的检查。"
    unresolved = any(
        r.get("needMapping")
        or r.get("regressionError")
        or r.get("regression", {}).get("status") == "有待确认项"
        or r.get("after") != "范围内未见违反"
        or r.get("delta", {}).get("excluded") is not None
        or r.get("delta", {}).get("extra") is not None
        or any(v["status"] == "结构变更" for v in r.get("delta", {}).get("results", []))
        for r in reports
    )
    if not reports:
        status = "没有已声明的关联，需确认术语和共享条款"
    elif any(
        r["after"] == "有反例" or r.get("regression", {}).get("status") == "有反例" for r in reports
    ):
        status = "有反例"
    elif any(r["after"] in ("无法合并", "检查未完成") for r in reports):
        status = "检查未完成"
    elif unresolved:
        status = "有待确认项"
    else:
        status = "范围内未见违反"
    return dict(
        proposal=proposal.name,
        linked=reports,
        noDeclaredLink=unrelated,
        status=status,
    )


def digest_review(result):
    lines = [result["proposal"] + "  " + result["status"]]
    for row in result["linked"]:
        lines.append(row["title"] + "  " + row["before"] + " → " + row["after"])
        for path in row["paths"]:
            lines.append("  " + " ← ".join(path))
        if "new" in row:
            lines.append("  新出现的问题   " + ("、".join(row["new"]) or "未发现"))
        if "delta" in row:
            changes = [v["field"] for v in row["delta"]["results"] if v["status"] == "有差异"]
            structural = [v["field"] for v in row["delta"]["results"] if v["status"] == "结构变更"]
            if structural:
                lines.append("  结构变化需另行核对   " + "、".join(structural))
            gaps = [v["field"] for v in row["delta"]["results"] if v.get("gap") is not None]
            if changes:
                lines.append("  可以举出变化例子的结论   " + "、".join(changes))
            if gaps:
                lines.append("  确定性改变   " + "、".join(gaps))
            if row["delta"]["extra"] is not None or row["delta"]["excluded"] is not None:
                lines.append("  合法输入范围发生变化")
        if "regression" in row:
            lines.append("  旧承诺　" + row["regression"]["status"])
            for c in row["regression"]["contracts"]:
                if c["change"] != "保留" or c["outcome"] != "仍满足":
                    lines.append(f"    {c['id']}　{c['change']}　{c['outcome']}")
        for k in ["reason", "needMapping", "regressionError", "note"]:
            if row.get(k):
                lines.append("  " + row[k])
    if result["noDeclaredLink"]:
        lines.append(
            "无已声明的关联   " + "、".join(result["noDeclaredLink"]) + "。不能排除未被写下的联系。"
        )
    return "\n".join(lines)
