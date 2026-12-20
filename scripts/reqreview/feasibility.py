"""Join an independent requirement with explicit, versioned capability evidence."""

import hashlib
import json
import tomllib
from pathlib import Path

from .capabilities import matrix
from .decisions import (
    BLOCK,
    PASS,
    UNKNOWN,
    decision,
    fields,
    finding,
    signal,
    stated,
    strategy,
    timing,
)
from .logic import Logic, Unknown
from .review import inspect
from .terms import Invalid, compose, need

GROUPS = ("decision", "signal", "clock", "device", "platform", "path", "target")
SINGLE = ("strategy", "project", "fleet", "history")
LABEL = {PASS: "符合", BLOCK: "受阻", UNKNOWN: "未知"}


def compose_refs(row, *keys):
    """Normalize DSL references only. Leave evidence, prose and vendor IDs alone."""
    for key in keys:
        value = row.get(key)
        if isinstance(value, str):
            row[key] = compose(value)
        elif isinstance(value, list):
            row[key] = [compose(k) if isinstance(k, str) else k for k in value]


def read_profile(s, profile, catalogs):
    data = {}
    material = []
    for n, file in enumerate([profile, *catalogs]):
        raw = Path(file).read_bytes()
        try:
            part = tomllib.loads(raw.decode("utf-8-sig"))
        except (ValueError, OverflowError) as err:
            raise Invalid(f"{file} 不是有效的 TOML　{err}") from err
        basis = part.pop("basis", "hypothesis")
        need(basis in ("hypothesis", "evidence"), "basis 仅接受 hypothesis 或 evidence")
        material.append(dict(file=str(file), basis=basis, digest=hashlib.sha256(raw).hexdigest()))
        if n == 0:
            compose_refs(part, "topic")
            need(part.pop("topic", None) == s.name, "profile 的 topic 必须与本次规格模块名一致")
        fields(part, " ".join((*GROUPS, *SINGLE, "bench")), str(file))
        for key, value in part.items():
            if key == "bench":
                need(type(value) is list, "bench 应写成 [[bench]] 数组")
                data.setdefault(key, []).extend(value)
            elif key in SINGLE:
                need(key not in data and type(value) is dict, f"{key} 要求唯一一张表")
                data[key] = value
            else:
                need(type(value) is dict, f"{key} 需要分名登记")
                rows = data.setdefault(key, {})
                for name, row in value.items():
                    need(
                        stated(name) and name not in rows and type(row) is dict,
                        f"{key}.{name} 重复或不是表",
                    )
                    rows[name] = row
    for row in data.get("decision", {}).values():
        compose_refs(row, "output", "visible")
        if isinstance(row.get("precision"), dict):
            compose_refs(row["precision"], "unit")
    compose_refs(data.get("strategy", {}), "safe", "controls")
    compose_refs(data.get("history", {}), "unit")
    for section in ("clock", "signal"):
        for row in data.get(section, {}).values():
            compose_refs(row, "unit")
    need(
        any(data.get(k) for k in ("fleet", "decision", "signal", "strategy")),
        "未指定任何决策、时限、策略或终端评审范围",
    )
    need(
        not ({"target", "path", "history", "bench"} & data.keys()) or "fleet" in data,
        "检查具体路径、设备预算和实测需要声明 fleet 支持范围",
    )
    for key, c in data.get("clock", {}).items():
        need(key != "per_path", "per_path 保留给按路径选择的时钟")
        fields(c, "step phase unit source", "clock")
    # TOML datetimes and non-finite numbers cannot be silently normalized as evidence.
    try:
        json.dumps(data, allow_nan=False)
    except (TypeError, ValueError) as err:
        raise Invalid("资料使用字符串、布尔和整数，时间戳请加引号") from err
    return data, material


def evaluate(s, data, items):
    q = Logic(s)
    clocks = data.get("clock", {})
    for key, row in data.get("decision", {}).items():
        meta = dict(
            id=key,
            actor=row.get("actor"),
            commit=row.get("commit"),
            output=row.get("output"),
            visible=row.get("visible"),
            source=row.get("source"),
        )
        checks = decision(s, q, row)
        if "clock" in row:
            rule = row["clock"]
            fields(rule, "execution late observer observe_late publish_first", "decision.clock")
            if rule.get("execution") == "per_path":
                need("fleet" in data, "per_path 时钟需要 fleet 和路径")
            else:
                checks.extend(timing(s, q, row.get("output"), rule, clocks))
        items.extend(dict(**meta, **entry) for entry in checks)
    for key, row in data.get("signal", {}).items():
        items.append(dict(id=key, source=row.get("source"), **signal(row, clocks)))
    if "strategy" in data:
        items.append(
            dict(
                id="strategy",
                source=data["strategy"].get("source"),
                **strategy(s, data["strategy"]),
            )
        )
    if "fleet" in data:
        items.append(dict(id="fleet", source=data["fleet"].get("source"), **matrix(s, q, data)))


def feasibility(s, profile, catalogs=()):
    data, material = read_profile(s, profile, catalogs)
    conditional = any(m["basis"] != "evidence" for m in material)
    items = []
    report = dict(
        topic=s.name,
        materials=material,
        conditional=conditional,
        checks=items,
        scope="只评审绑定的承诺、允许的路径、列明的设备与条件。来源由提交者核实，工具不探测真机、不批准替代方案。",
    )
    try:
        # Do not derive a positive answer from an empty domain, a broken rule or an unresolved choice.
        baseline = inspect(s, sample=False, crosscheck=False)
        report["spec"] = {
            k: baseline[k]
            for k in ("status", "digest", "issues", "assumptions", "questions", "unlinked")
        }
        if baseline["status"] == "有反例":
            empty = baseline["smt"]["issues"].get("空域/")
            report["spec"]["details"] = baseline["smt"]["issues"]
            items.append(
                finding(
                    "spec",
                    BLOCK,
                    "前提无解，请核对冲突组"
                    if empty
                    else "规格本身有反例，先用 check 定位，暂停技术推断",
                    id=s.name,
                    issues=baseline["issues"],
                    core=empty["more"]["core"] if empty else [],
                )
            )
        elif baseline["status"] == "检查未完成" or s.choices:
            items.append(finding("spec", UNKNOWN, "先固定待选解释或完成基准检查", id=s.name))
        else:
            evaluate(s, data, items)
    except Unknown as exc:
        items.append(finding("solver", UNKNOWN, str(exc), id=s.name))
    results = {x["result"] for x in items}
    report["result"] = BLOCK if BLOCK in results else PASS if results == {PASS} else UNKNOWN
    report["status"] = (
        "有反例"
        if BLOCK in results
        else "检查未完成"
        if UNKNOWN in results or not items
        else "有待确认项"
        if conditional or report["spec"]["status"] != "范围内未见违反"
        else "范围内未见违反"
    )
    return report


def short(row):
    skip = {
        "kind",
        "id",
        "source",
        "result",
        "reason",
        "targets",
        "groups",
        "policy",
        "losing",
        "actor",
        "commit",
        "visible",
    }
    info = {k: v for k, v in row.items() if k not in skip and v is not None}
    if "branch" in info and len(info["branch"]) > 6:
        info["branch"] = info["branch"][:6] + ["…"]
    detail = "　" + json.dumps(info, ensure_ascii=False) if info else ""
    return LABEL[row["result"]] + "　" + row["reason"] + detail


def feasibility_text(report):
    lines = [
        report["topic"]
        + "　"
        + report["status"]
        + "　"
        + ("假设推演" if report["conditional"] else "据所给证据"),
        report["scope"],
    ]
    if "spec" in report:
        lines.append("规格自身　" + report["spec"]["status"])
    labels = {
        "choice": "候选交集",
        "information": "可见信息",
        "precision": "数值精度",
        "execution": "执行时刻",
        "observation": "观察时刻",
        "strategy": "持续响应",
        "fleet": "终端支持",
        "signal": "消息截止",
        "spec": "规格前提",
        "solver": "求解",
    }
    for x in report["checks"]:
        title = labels[x["kind"]]
        if x["id"] != x["kind"]:
            title = str(x["id"]) + " " + title
        lines.append(title + "　" + short(x))
        for t in x.get("targets", []):
            lines.append(
                "  "
                + t["target"]
                + ("（必选）" if t["required"] else "（可选）")
                + LABEL[t["result"]]
                + "　"
                + t.get("reason", "")
            )
            for p in t["paths"]:
                lines.append("    " + p["path"] + "　" + LABEL[p["result"]])
                for c in p["checks"]:
                    if c["result"] != PASS:
                        lines.append("      " + short(c))
        for g in x.get("groups", []):
            lines.append("  " + g["group"] + " 共同合格路径　" + ("、".join(g["valid"]) or "尚无"))
    lines.append("用 --json 查看证据、未排除路径、反例和策略。")
    return "\n".join(lines)
