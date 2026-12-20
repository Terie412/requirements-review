"""Non-destructive .req migration. Publish only after an in-memory typed comparison."""

from __future__ import annotations

import json
import re
from pathlib import Path

from .packet import topics
from .spec import Spec
from .syntax import EFFECT, FUNCTION, KEYWORDS, MODES, ROUNDING, TYPES, VALUES, match
from .terms import Invalid, need


def reverse(d):
    return {v: k for k, v in d.items()}


WORDS = reverse(KEYWORDS)
NAMES = {
    **reverse(VALUES),
    **reverse(FUNCTION),
    "总是": "true",
    "且": "&&",
    "或": "||",
    "非": "!",
    "and": "&&",
    "or": "||",
    "not": "!",
}
TYPE = reverse(TYPES)


def quote(value):
    return json.dumps(value.strip(), ensure_ascii=False)


def formula(raw):
    # In 0.2 非 binds more loosely than a comparison. Group its whole operand.
    tokens = re.findall(r"[\w@$]+|[(),]|[^\w@$(),]+", raw)
    for i in range(len(tokens) - 1, -1, -1):
        if tokens[i] not in ("非", "not"):
            continue
        j = i + 1
        depth = 0
        while j < len(tokens):
            t = tokens[j]
            if not depth and t in (",", ")", "且", "或", "and", "or"):
                break
            depth += (t == "(") - (t == ")")
            j += 1
        arg = "".join(tokens[i + 1 : j]).strip()
        suffix = " " if j < len(tokens) and tokens[j] in ("且", "或", "and", "or") else ""
        if re.fullmatch(r"[\w@$]+", arg):
            converted = NAMES.get(arg, arg)
        else:
            converted = "(" + re.sub(r"[\w@$]+", lambda m: NAMES.get(m[0], m[0]), arg) + ")"
        tokens[i:j] = ["!" + converted + suffix]
    value = "".join(NAMES.get(t, t) for t in tokens).strip()
    # Only strip the outer call when it is a complete, two-operand implication.
    if value.startswith("implies(") and value.endswith(")"):
        depth = 0
        split = None
        for i, ch in enumerate(value[8:-1], 8):
            depth += (ch == "(") - (ch == ")")
            if depth < 0:
                return value
            if depth == 0 and ch == ",":
                split = i
        if split is not None and not depth:
            return value[8:split].strip() + " => " + value[split + 1 : -1].strip()
    return value


def convert_line(line):
    key, tail = line.split(" ", 1)
    tail = tail.strip()
    need(key in WORDS, "无法迁移语句 " + key)
    start = WORDS[key] + " "
    if key in ("专题", "意图", "范围", "术语", "出处"):
        return start + quote(tail)
    if key in ("依据", "假设"):
        k, why = tail.split(" ", 1)
        return start + k + " " + quote(why)
    if key in ("单位", "枚举", "引入"):
        return start + tail
    if key == "逐个":
        group, text = tail.split(" ", 1)
        return start + group + " " + convert_line(text)
    if key in ("输入", "状态", "结论"):
        k, t, rest = match(r"([\w@]+)\s*:\s*(\w+)(.*)", tail, "字段声明")
        typ, mode, initial = rest.partition(" 初始 ")
        return (
            start + k + " : " + TYPE.get(t, t) + typ + (" init " + formula(initial) if mode else "")
        )
    if key == "候选":
        decl, mode = tail.rsplit(" ", 1)
        return start + decl + " " + reverse(MODES)[mode]
    if key == "例子":
        k, g, e = match(r"(\w+) 给 (.+?) 应 (.+)", tail, "例子")
        return start + k + "\n    given " + formula(g) + "\n    expect " + formula(e)
    code, refs, body = match(r"([\w@]+) 据 ([\w@,]+) (.+)", tail, "依据")
    start += code + " [" + refs.replace(",", ", ") + "]"
    if key == "例外":
        parent, body = match(r"覆盖 ([\w@]+) (.+)", body, "例外")
        start += " overrides " + parent
    if key in ("例外", "规则"):
        cond, field, val = match(r"当 (.+?) 则 ([\w@]+) *= *(.+)", body, "规则")
        result = field + " = " + formula(val)
        if cond == "总是":
            return start + "\n    " + result
        return start + "\n    when " + formula(cond) + "\n    then " + result
    if key == "换算":
        a, b, m, d, r = match(r"从 (\w+) 到 (\w+) 乘 (\d+) 除 (\d+) (\w+)", body, "换算")
        return start + f" {TYPE.get(a, a)} -> {TYPE.get(b, b)} * {m} / {d} {reverse(ROUNDING)[r]}"
    if key == "分档":
        return start + " by " + body[2:].replace(" 取 ", " ", 1)
    if key == "影响":
        _, x, mode, y = body.split()
        return start + f" {x} {reverse(EFFECT)[mode]} {y}"
    if key == "撤下":
        return start + " " + body
    if key == "适用":
        cond, k = match(r"仅当 (.+?) 才问 ([\w@]+)", body, "适用")
        return start + " " + k + " when " + formula(cond)
    if key == "待选":
        ty, q = match(r": *(\w+) *\| *(.+)", body, "待选")
        return start + " : " + ty + " " + quote(q)
    if key == "待定":
        cond, k, q = match(r"当 (.+?) 问 ([\w@]+) *\| *(.+)", body, "待定")
        return start + " when " + formula(cond) + " ask " + k + " " + quote(q)
    if key == "终须":
        cond, goal = match(r"若 (.+?) 最终 (.+)", body, "终须")
        return start + " when " + formula(cond) + " then " + formula(goal)
    need(body.startswith("要求 "), "未识别的迁移条款 " + key)
    return start + " " + formula(body[3:])


def convert(raw, module):
    lines = raw.splitlines()
    first = next((r.strip() for r in lines if r.strip() and not r.lstrip().startswith("#")), "")
    if re.match("[a-zA-Z]", first):
        return raw
    result = []
    for i, full in enumerate(lines, 1):
        code, sep, comment = full.partition("#")
        if not code.strip():
            result.append(full)
            continue
        try:
            result.append(convert_line(code.strip()) + ("  #" + comment if sep else ""))
        except (Invalid, ValueError, KeyError, IndexError) as exc:
            raise Invalid(f"{module}.req:{i} 无法自动迁移 {exc}") from exc
    return "\n".join(result) + "\n"


def meaning(s):
    """Ignore physical source layout only. Keep types, provenance, order and all contracts."""

    def checks(rows):
        return [(c.key, c.row.module, c.row.kind, c.refs, c.expr, c.trigger) for c in rows]

    return dict(
        modules=list(s.files),
        headings=s.headings,
        docs=[(r.module, r.text) for r in s.docs],
        facts=[(k, r.module, r.text) for k, r in s.facts.items()],
        units=s.units,
        enums=s.enums,
        domains=s.domains,
        initial=s.initial,
        fields=[(k, v.module, v.kind) for k, v in s.origins.items()],
        order=s.order,
        choices=s.choices,
        candidate=(s.choice_name, getattr(s, "choice_mode", None)),
        scales=s.scales,
        used=s.used,
        withdrawn=[(k, r.module, r.text) for k, r in s.amendments.items()],
        rules=[
            (k, r.row.module, r.row.kind, r.refs, r.cond, r.out, r.result, r.parent, r.question)
            for k, r in s.rules.items()
        ],
        cases=[(c.key, c.row.module, c.given, c.expect) for c in s.cases],
        constraints=checks(s.where),
        properties=checks(s.checks),
        criteria=checks(s.criteria),
        applies=list(s.applicability),
        applicability=checks(s.applicability.values()),
        effects=[{k: v for k, v in e.items() if k != "line"} for e in s.effects],
    )


def checked_files(specs):
    files = {}
    originals = {}
    for s in specs.values():
        for k, raw in s.files.items():
            need(originals.setdefault(k, raw) == raw, "迁移中途同一模块出现不同版本 " + k)
            if k not in files:
                files[k] = convert(raw, k)
        after = Spec(s.name, sources=files)
        a, b = meaning(s), meaning(after)
        diff = [k for k, v in a.items() if b[k] != v]
        need(not diff, f"{s.name} 迁移后有变化，未写入。请核对 " + ", ".join(diff))
    return files


def migrate(file, dest):
    need(not dest.exists(), "迁移目标必须是新目录，已有文件不会覆盖。")
    specs = topics(file)
    files = checked_files(specs)
    dest.mkdir(parents=True, exist_ok=False)
    for k, body in files.items():
        with (dest / (k + ".req")).open("x", encoding="utf8", newline="\n") as stream:
            stream.write(body)
    index = Path(file)
    if index.suffix == ".list":
        (dest / index.name).write_bytes(index.read_bytes())
    return dict(
        entries=len(specs),
        modules=len(files),
        directory=str(dest),
        scope="已对照类型、规则、来源、验收和时序要求。只迁移显式引用的规格。原有审查记录须按新材料重新核对。",
    )
