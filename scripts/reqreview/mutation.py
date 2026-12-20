"""Challenge rules one at a time. An observed difference is not, by itself, a defect."""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from itertools import islice
from pathlib import Path

from .changes import brief, context
from .finite import accepts, assess
from .logic import Unknown, compare
from .portfolio import joins
from .reach import first_difference
from .regression import contracts, evaluate_obligations, freeze
from .review import inspect, textmap
from .spec import Spec
from .terms import BOOL, Invalid, need

LABEL = {
    "caught": "本专题拦住",
    "consumer": "引用方拦住",
    "survived": "有变化未报警",
    "equivalent": "同域未变",
    "unreachable": "只影响不可达状态",
    "uncertain": "未能判定",
    "invalid": "试改不合法",
}
SWAP = {
    "<": "<=",
    "<=": "<",
    ">": ">=",
    ">=": ">",
    "==": "!=",
    "!=": "==",
    "且": "或",
    "或": "且",
    "是": "否",
    "否": "是",
    "&&": "||",
    "||": "&&",
    "true": "false",
    "false": "true",
}
# Scan only the expression suffix of an already parsed source line. Never
# substitute numbers from an identifier, comment, example, guarantee or premise.
TOKEN = re.compile(r"[<>]=?|[!=]=|(?<!\w)(?:[0-9]+|且|或|是|否)(?!\w)")


@dataclass(frozen=True)
class Edit:
    module: str
    ids: tuple
    line: int
    column: int
    original: str
    trial: str
    kind: str
    old: str
    new: str

    def apply(self, s):
        lines = s.files[self.module].splitlines(keepends=True)
        raw = lines[self.line - 1]
        start = self.column - 1
        need(raw[start : start + len(self.old)] == self.old, "入口使用了不同版本的条款")
        lines[self.line - 1] = raw[:start] + self.new + raw[start + len(self.old) :]
        return Spec(s.name, sources={**s.files, self.module: "".join(lines)})

    def describe(self):
        return dict(
            module=self.module,
            ids=list(self.ids),
            line=self.line,
            column=self.column,
            kind=self.kind,
            original=self.original,
            trial=self.trial,
            old=self.old,
            new=self.new,
        )


SYMBOLS = re.compile(r"=>|->|[<>]=?|[!=]=|&&|\|\||(?<![\w@$])(?:[0-9]+|true|false)(?![\w@$])")


def replacements(text, step, syntax=TOKEN):
    for token in syntax.finditer(text):
        if token[0] in ("=>", "->"):
            continue
        op = token[0]
        if op in SWAP:
            kind = "boundary" if op[0] in "<>" else "logic"
            yield kind, token, SWAP[op]
        else:
            for value in (int(op) - step, int(op) + step):
                if abs(value) <= 10**12:
                    yield "number", token, str(value)


def decisions(s, module, kind, step, rules):
    # Edit the one original source token, including a group template, then
    # re-expand with the regular parser. A template is a single shared rule.
    active = {}
    for key, rule in s.rules.items():
        if rule.result is not None:
            active.setdefault(rule.row.loc, []).append(key)
    for a in s.applicability.values():
        active.setdefault(a.row.loc, []).append(a.key)
    for k in s.scales_used:
        active[s.named[k].loc] = [k]
    lines = s.files[module].splitlines()
    for row in s.raw_rows:
        if row.module != module or row.loc not in active:
            continue
        ids = tuple(sorted(active[row.loc]))
        if rules and not any(k in rules or module + "." + k in rules for k in ids):
            continue
        if row.source:
            # Scan only the physical code after [references], never the template prefix.
            started = False
            for physical in range(row.line, row.end + 1):
                line = lines[physical - 1]
                code = line.partition("#")[0]
                offset = 0
                if not started:
                    if "]" not in code:
                        continue
                    offset = code.index("]") + 1
                    started = True
                for flavor, token, change in replacements(code[offset:], step, SYMBOLS):
                    if kind != "all" and kind != flavor:
                        continue
                    left, right = offset + token.start(), offset + token.end()
                    trial = line[:left] + change + line[right:]
                    yield Edit(
                        module,
                        ids,
                        physical,
                        left + 1,
                        line.strip(),
                        trial.strip(),
                        flavor,
                        token[0],
                        change,
                    )
            continue
        logical = row.text.split(" ", 2)[-1] if row.kind == "逐个" else row.text
        marker = {
            "规则": " 当 ",
            "例外": " 当 ",
            "适用": " 仅当 ",
            "分档": "=",
            "换算": " 乘 ",
        }.get(logical.split()[0])
        if not marker or marker not in row.text:
            continue
        line = lines[row.line - 1]
        offset = line.index(marker) + len(marker)
        body = line[offset:].split("#", 1)[0]
        for flavor, token, change in replacements(body, step):
            if kind != "all" and kind != flavor:
                continue
            left, right = offset + token.start(), offset + token.end()
            trial = line[:left] + change + line[right:]
            yield Edit(
                module,
                ids,
                row.line,
                left + 1,
                line.strip(),
                trial.strip(),
                flavor,
                token[0],
                change,
            )


def plan(focus, users, include_imports, kind, step, rules):
    seen = set()
    for root in focus.values():
        for module in [root.name] if not include_imports else root.files:
            for edit in decisions(root, module, kind, step, rules):
                if edit in seen:
                    continue
                seen.add(edit)
                # Prefer the defining module if it is itself an entry point.
                entries = [s for s in users.values() if module in s.files]
                entries.sort(key=lambda s: (s.name != module, s.name != root.name, s.name))
                if entries[0].name != module:
                    # Shared modules need not be listed as roots. If self-contained,
                    # test them in isolation before crediting an importing topic.
                    try:
                        entries.insert(0, Spec(module, sources=root.files))
                    except Invalid:
                        pass  # Some fragments require definitions from a parent.
                yield edit, entries


def protection(s, report):
    checked = evaluate_obligations(
        list(contracts(s)), report["smt"], report["effects"], report["temporal"] or {}
    )
    return {k: v["status"] for k, v in checked.items()}


def numeric_witness(s, changed, edit):
    """A valid distinguishing point suffices. Lack of one still requires exact comparison."""
    if edit.kind != "number" or s.states:
        return None
    preferred = {s.rules[k].out for k in edit.ids if k in s.rules}
    fields = sorted(s.outputs, key=lambda f: (f not in preferred, f))
    low = {k: (False if d.kind == BOOL else d.lo) for k, d in s.sources.items()}
    high = {k: (True if d.kind == BOOL else d.hi) for k, d in s.sources.items()}
    middle = {k: (False if d.kind == BOOL else (d.lo + d.hi) // 2) for k, d in s.sources.items()}
    # Use domain representatives and prior fixtures only to look for a witness.
    # Correctness of a change is assessed separately against frozen obligations.
    points = [low, high, middle]
    for case in s.cases:
        points.append({**low, **case.given})
    for k, d in s.sources.items():
        if d.kind == BOOL:
            points.append({**high, k: False})
            points.append({**middle, k: True})
        elif d.numeric():
            points.append({**high, k: d.lo})
    for point in points:
        if not accepts(s, point):
            continue
        left, right = assess(s, point), assess(changed, point)
        for key in fields:
            if key in left.unresolved or key in right.unresolved:
                continue
            a, b = left.env.get(key), right.env.get(key)
            if a != b:
                d = s.outputs[key]
                return dict(
                    field=key,
                    input=s.pretty(point),
                    before="不适用" if key in left.inactive else d.pretty(a),
                    after="不适用" if key in right.inactive else d.pretty(b),
                )
    return None


def probe(s, edit, pre):
    item = dict(root=s.name, paths=joins(s, {edit.module}), base=pre["status"])
    if pre["status"] in ("有反例", "检查未完成"):
        item.update(reason="基准已有反例或未查完，先处理基准。", baselineIssues=pre["issues"])
        return item
    if s.choice_name or s.choices:
        item.update(reason="请先固定待选读法，或单独检查整个合规候选集合。")
        return item
    try:
        new = edit.apply(s)
    except Invalid as exc:
        item.update(invalid=str(exc))
        return item
    # Even a conversion reused inside a guarantee or legal-input predicate
    # must not silently change the acceptance oracle together with the rule.
    new = freeze(s, new, list(contracts(s)))
    new.where = s.where
    post = inspect(new, False, crosscheck=False)
    after = protection(s, post)
    issues = sorted(set(post["issues"]) - set(pre["issues"]))
    breached = [k for k, v in after.items() if v == "违反" and pre["obligations"][k] == "通过"]
    example = numeric_witness(s, new, edit)
    if example:
        results = [dict(**example, status="有差异", undecided=None)]
        item["comparisonScope"] = "给出一个可重放的数值差异，未逐字段查全。"
    else:
        try:
            results = compare(s, new)["results"]
            item["comparisonScope"] = "全部单步结论"
        except Unknown as exc:
            item.update(
                reason=str(exc),
                status=post["status"],
                issues=issues,
                regression=breached,
                detected=bool(issues or (not s.states and breached)),
            )
            return item
    changed = [v for v in results if v["status"] == "有差异"]
    affected = {s.rules[k].out for k in edit.ids if k in s.rules}
    changed.sort(key=lambda d: d["field"] not in affected)
    witness = None
    if changed:
        witness = {k: changed[0][k] for k in ("field", "before", "after", "input")}
    unknown = [v["field"] for v in results if v["undecided"] is not None]
    item.update(
        status=post["status"],
        issues=issues,
        regression=breached,
        changed=[d["field"] for d in changed],
        unresolvedFields=unknown,
    )
    if issues:
        # For a numeric overflow there may be no well-defined output to diff.
        # Keep the real location and the out-of-range value rather than inventing one.
        for code in issues:
            graph = post.get("temporal") or {}
            detail = graph.get("failures", {}).get(code) or post["smt"]["issues"].get(code)
            if detail:
                item["failure"] = detail
                break
    if s.states and (changed or unknown or issues or breached):
        edge = first_difference(s, new)
        witness = edge["witness"]
        if witness is None and edge["complete"] and not issues:
            item.update(unreachable=bool(changed or breached))
        if not edge["complete"]:
            item["reason"] = edge["reason"]
    if witness:
        item["witness"] = witness
    # Single-step regression can quantify over impossible pre-states. Only
    # the reachable check counts as a detection in a state machine.
    item["detected"] = bool(issues or (not s.states and breached))
    if post["status"] == "检查未完成":
        item["reason"] = "候选状态图没有查完"
    if not item["detected"] and unknown and not witness:
        item.setdefault("reason", "仍有输出未定，无法证明等价")
    if witness and witness.get("unresolved") and not item["detected"]:
        item["reason"] = "可达结果未定"
    return item


def classify(items, module):
    if items[0]["root"] == module and items[0].get("detected"):
        return "caught"
    if any(i.get("detected") for i in items):
        return "consumer"
    if any("reason" in i for i in items):
        return "uncertain"
    if any("invalid" in i for i in items):
        return "invalid"
    if any("witness" in i for i in items):
        return "survived"
    if any(i.get("unreachable") for i in items):
        return "unreachable"
    return "equivalent"


def mutate(file, *, index=None, kind="all", step=1, rules=(), limit=40, offset=0, imports=False):
    need(
        kind in ("all", "boundary", "logic", "number") and step > 0 and limit > 0 and offset >= 0,
        "无效试改选项",
    )
    focus, users, indexed = context(file, index)
    include = imports or Path(file).suffix == ".list"
    # A secondary index may itself import a different version of a dependency.
    definitions = {}
    for s in users.values():
        for module, raw in s.files.items():
            need(definitions.setdefault(module, raw) == raw, f"{module}.req 的正文不一致")
    edits = list(plan(focus, users, include, kind, step, set(rules)))
    if rules:
        ids = {name for edit, _ in edits for k in edit.ids for name in (k, edit.module + "." + k)}
        need(set(rules) <= ids, "找不到可试改的条款 " + "、".join(sorted(set(rules) - ids)))
    need(offset <= len(edits), "起始位置超出试改清单")
    baseline = {}
    rows = []
    for number, (edit, entries) in enumerate(islice(edits, offset, offset + limit), offset + 1):
        checks = []
        for s in entries:
            try:
                if s.name not in baseline:
                    checked = inspect(s, False)
                    baseline[s.name] = {**brief(checked), "obligations": protection(s, checked)}
                result = probe(s, edit, baseline[s.name])
            except (Unknown, Invalid) as exc:
                result = dict(root=s.name, reason=str(exc), paths=joins(s, {edit.module}))
            checks.append(result)
        outcome = classify(checks, edit.module)
        witnesses = [r for r in checks if r.get("witness")]
        rows.append(
            dict(
                number=number,
                **edit.describe(),
                outcome=outcome,
                witness=witnesses[0]["witness"] if witnesses else None,
                checks=checks,
            )
        )
    counts = Counter(row["outcome"] for row in rows)
    partial = offset != 0 or len(edits) > len(rows)
    incomplete = partial or any(
        x.get("reason") or x.get("invalid") for row in rows for x in row["checks"]
    )
    pending = (
        not rows
        or counts["survived"]
        or not indexed
        or any(x["status"] != "范围内未见违反" for x in baseline.values())
    )
    status = "检查未完成" if incomplete else ("有待确认项" if pending else "范围内未见违反")
    return dict(
        status=status,
        indexed=indexed,
        includeImports=include,
        kind=kind,
        step=step,
        total=len(edits),
        offset=offset,
        examined=len(rows),
        nextOffset=offset + len(rows) if offset + len(rows) < len(edits) else None,
        counts={k: counts[k] for k in LABEL},
        baseline=baseline,
        results=rows,
        scope="只在副本试改。看见变化不证明原规则或新规则有错。未被拦住的变化需要对照原话裁决。",
    )


def mutation_text(data):
    lines = [
        f"试改 {data['examined']} / {data['total']}　{data['status']}",
        data["scope"],
        "　".join(f"{v} {data['counts'][k]}" for k, v in LABEL.items() if data["counts"][k]),
    ]
    if not data["indexed"]:
        lines.append("没有入口清单，未检查外部引用方。")
    if data["nextOffset"] is not None:
        lines.append(f"还没查完。保留原选项，下一批用 --offset {data['nextOffset']}。")
    if not data["results"]:
        lines.append("本范围没有可试改的位置，不能据此判断保护充分。")
    for v in sorted(data["results"], key=lambda x: x["outcome"] != "survived"):
        lines.append(
            f"{v['number']}　{v['module']}.req:{v['line']}:{v['column']} "
            f"{'、'.join(v['ids'])}　{v['old']} → {v['new']}　{LABEL[v['outcome']]}"
        )
        if v["outcome"] == "survived":
            lines.append("  " + v["original"])
        if v["witness"]:
            x = v["witness"]
            lines.append(f"  {textmap(x['input'])}　{x['field']} {x['before']} → {x['after']}")
            if x.get("path"):
                lines.append("  从初态　" + " → ".join(map(textmap, x["path"])))
        for check in v["checks"]:
            note = check.get("invalid") or check.get("reason")
            if note:
                lines.append("  " + check["root"] + "　" + note)
            if check.get("detected"):
                failed = check["issues"] or check["regression"]
                lines.append("  " + " ← ".join(check["paths"][0]) + "　" + "、".join(failed))
    return "\n".join(lines)
