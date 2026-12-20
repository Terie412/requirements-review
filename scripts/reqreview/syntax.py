"""DSL 0.3 surface syntax. Lower to the same declarations and typed expressions as 0.2.

Only the grammar is translated. Prose, identifiers and the original source remain separate.
No evaluation of user strings, no engine-specific builtins.
"""

from __future__ import annotations

import json
import re
from functools import lru_cache

from .terms import Invalid, need

DOC = {"spec": "专题", "scope": "范围", "intent": "意图", "term": "术语", "source": "出处"}
FACT = {"fact": "依据", "assume": "假设"}
FIELD = {"input": "输入", "output": "结论", "state": "状态"}
PROPERTY = {
    "constraint": "限定",
    "assert": "保证",
    "exists": "存在",
    "always": "始终",
    "reachable": "可达",
    "require": "合规",
}
CLAUSE = {
    "rule": "规则",
    "exception": "例外",
    "pending": "待定",
    "option": "待选",
    "convert": "换算",
    "tier": "分档",
    "applies": "适用",
    "effect": "影响",
    "remove": "撤下",
    "eventually": "终须",
    **PROPERTY,
}
FUNCTION = {
    "min": "最小",
    "max": "最大",
    "abs": "绝对值",
    "if": "如果",
    "implies": "蕴含",
    "any": "任一",
    "all": "每个",
    "count": "计数",
}
ROUNDING = {"floor": "向下", "ceil": "向上", "nearest": "就近"}
TYPES = {"bool": "判断", "int": "整数"}
VALUES = {"true": "是", "false": "否", "na": "不适用"}
MODES = {"any": "允许多解", "unique": "必须唯一"}
EFFECT = {"changes": "应能改变", "preserves": "不应改变"}
OTHER = {
    "case": "例子",
    "each": "逐个",
    "unit": "单位",
    "enum": "枚举",
    "candidate": "候选",
    "import": "引入",
}
KEYWORDS = {**DOC, **FACT, **FIELD, **CLAUSE, **OTHER}
RESERVED = (
    set(TYPES) | set(VALUES) | set(FUNCTION) | {"next", "when", "then", "given", "expect", "init"}
)
NAME = r"[\w@$]+"
TOK = re.compile(r"\s+|[\w@$]+|=>|==|!=|<=|>=|&&|\|\||//|[!(),+*%<>-]")
QUOTED = re.compile(r'"(?:[^"\\]|\\.)*"|#.*')


def uncomment(line):
    if "#" not in line:
        return line
    for m in QUOTED.finditer(line):
        if m[0].startswith("#"):
            return line[: m.start()]
    return line


def quoted(text):
    try:
        value = json.loads(text)
        need(
            isinstance(value, str)
            and value.strip()
            and len(value.splitlines()) == 1
            and not any(ord(c) < 32 for c in value),
            "需要单行非空说明",
        )
        value.encode("utf8")
        return value
    except (ValueError, UnicodeError) as exc:
        raise Invalid("说明需用双引号包围，按 JSON 字符串转义") from exc


def match(pattern, text, usage):
    m = re.fullmatch(pattern, text)
    need(m, "期望 " + usage)
    return m.groups()


def name(k):
    need(k not in RESERVED, "名称与 0.3 保留字冲突 " + k)
    return k


def field_name(k):
    if not k.startswith("next("):
        return name(k)
    m = re.fullmatch(r"next\(([\w@]+)\)", k)
    return "后" + m[1] if m else name(k)


@lru_cache(maxsize=2048)
def expression(src):
    """Group calls before splitting implications. ! binds to one primary, != is atomic."""
    if re.fullmatch(r"[\w@$]+", src):
        need(src not in {"非", "否", "是", "总是", "na"}, "判断常量请使用 true 或 false")
        return VALUES.get(src, src)
    tokens = []
    pos = 0
    for m in TOK.finditer(src):
        need(m.start() == pos, "表达式含有未定义的符号 " + src[pos : m.start()])
        if not m[0].isspace():
            tokens.append(m[0])
        pos = m.end()
    need(pos == len(src) and tokens and len(tokens) <= 1200, "表达式为空、含非法符号或过长")
    i = 0

    def group(nested, depth):
        nonlocal i
        need(depth <= 100, "表达式嵌套过深")
        args = []
        chain = []
        parts = []
        neg = 0

        def close_arg():
            need(parts and not neg, "缺少表达式")
            val = " ".join(parts)
            for left in reversed(chain):
                val = "蕴含(" + left + ", " + val + ")"
            args.append(val)
            parts.clear()
            chain.clear()

        while i < len(tokens):
            tok = tokens[i]
            i += 1
            if tok == ")":
                need(nested, "多余的右括号")
                close_arg()
                return args
            if tok == ",":
                need(nested, "逗号只能用于函数参数")
                close_arg()
                continue
            if tok == "=>":
                need(parts and not neg, "蕴含缺少前提")
                chain.append(" ".join(parts))
                parts.clear()
                continue
            if tok == "!":
                neg += 1
                need(neg <= 64, "取反层数过多")
                continue
            if tok == "(":
                values = group(True, depth + 1)
                need(len(values) == 1, "括号内需要单个表达式")
                val = "(" + values[0] + ")"
            elif re.fullmatch(NAME, tok):
                if i < len(tokens) and tokens[i] == "(":
                    i += 1
                    args2 = group(True, depth + 1)
                    if tok == "next":
                        need(len(args2) == 1 and re.fullmatch(NAME, args2[0]), "next 只接受状态名")
                        val = "后" + args2[0]
                    else:
                        val = FUNCTION.get(tok, tok) + "(" + ", ".join(args2) + ")"
                else:
                    need(
                        tok not in {"and", "or", "not", "且", "或", "非", "是", "否", "总是", "na"},
                        "逻辑表达式请使用 &&、||、!、true、false",
                    )
                    val = VALUES.get(tok, tok)
            else:
                need(not neg, "! 后需要判断或括号")
                val = {"&&": "且", "||": "或"}.get(tok, tok)
            if neg:
                val = "(非 " * neg + val + ")" * neg
                neg = 0
            parts.append(val)
        need(not nested, "缺少右括号")
        close_arg()
        return args

    return group(False, 0)[0]


PAIR = re.compile(r"(\w+|next\(\w+\))\s*=\s*(-?\w+)")


def bindings(body):
    out = []
    for pair in body.split(","):
        parsed = PAIR.fullmatch(pair.strip())
        need(parsed, "例子需要 字段 = 值")
        key, v = parsed.groups()
        out.append(field_name(key) + "=" + VALUES.get(v, v))
    return ", ".join(out)


@lru_cache(maxsize=8192)
def lower(line, *, template=False):
    word, _, body = line.partition(" ")
    need(word in KEYWORDS, "未知 0.3 语句 " + word)
    body = body.strip()
    prefix = KEYWORDS[word] + " "
    if word in DOC:
        return prefix + quoted(body)
    if word in FACT:
        key, why = match(r"(\w+) (.+)", body, word + ' ID "说明"')
        return prefix + key + " " + quoted(why)
    if word == "import":
        return prefix + body
    if word == "each":
        need(not template, "each 不能嵌套")
        kind, rest = match(r"(\w+) (.+)", body, "each 枚举名 语句")
        return prefix + kind + " " + lower(rest, template=True)
    if word == "unit":
        need(body, "unit 至少需要一个单位")
        return prefix + " ".join(name(t) for t in body.split())
    if word == "enum":
        k, vals = match(r"(\w+)\s*=\s*(.+)", body, "enum 名称 = 甲 | 乙")
        return prefix + name(k) + " = " + " | ".join(name(v.strip()) for v in vals.split("|"))
    if word in FIELD:
        k, ty, rng, init = match(
            r"([\w@]+)\s*:\s*(\w+)(\[-?\d+\.\.-?\d+\])?(?: init (-?\w+))?",
            body,
            word + " 名称 : 类型" + (" init 初值" if word == "state" else ""),
        )
        return (
            prefix
            + name(k)
            + " : "
            + TYPES.get(ty, ty)
            + (rng or "")
            + (" 初始 " + VALUES.get(init, init) if init else "")
        )
    if word == "case":
        k, g, e = match(
            r"(\w+) given (.+?) expect (.+)", body, "case ID given 输入 = 值 expect 结论 = 值"
        )
        return f"例子 {k} 给 {bindings(g)} 应 {bindings(e)}"
    if word == "candidate":
        k, t, mode = match(
            r"(\w+)\s*:\s*(\w+) (any|unique)", body, "candidate 变量 : 枚举 any 或 unique"
        )
        return f"候选 {name(k)} : {t} {MODES[mode]}"
    k, refs, tail = match(r"([\w@]+)\s*\[([\w@, ]+)\]\s*(.+)", body, word + " ID [依据编号] 正文")
    items = refs.split(",")
    need(all(re.fullmatch(r"[\w@]+", ref.strip()) for ref in items), "依据编号之间用逗号分隔")
    prefix += k + " 据 " + ",".join(i.strip() for i in items) + " "
    if word in PROPERTY:
        return prefix + "要求 " + expression(tail)
    if word == "remove":
        return prefix + tail
    if word in ("convert", "option"):
        name(k)
    if word == "convert":
        a, b, m, d, r = match(
            r"(\w+)\s*->\s*(\w+)\s*\*\s*(\d+)\s*/\s*(\d+) (floor|ceil|nearest)",
            tail,
            "来源单位 -> 目标单位 * 分子 / 分母 floor、ceil 或 nearest",
        )
        return prefix + f"从 {TYPES.get(a, a)} 到 {TYPES.get(b, b)} 乘 {m} 除 {d} {ROUNDING[r]}"
    if word == "tier":
        src, dst, values = match(r"by (\w+) (\w+)\s*=\s*(.+)", tail, "by 输入 结论 = 值, 值")
        return prefix + f"以 {src} 取 {dst} = {values}"
    if word == "effect":
        src, mode, dst = match(
            r"(\w+) (changes|preserves) (\w+)", tail, "输入 changes 或 preserves 结论"
        )
        return prefix + f"只改 {src} {EFFECT[mode]} {dst}"
    if word == "applies":
        dst, cond = match(r"([\w@]+) when (.+)", tail, "结论 when 条件")
        return prefix + "仅当 " + expression(cond) + " 才问 " + dst
    if word == "option":
        ty, prompt = match(r':\s*(\w+) (".+")', tail, ': 枚举 "待选问题"')
        return prefix + ": " + ty + " | " + quoted(prompt)
    if word == "pending":
        cond, dst, prompt = match(
            r'when (.+?) ask ([\w@]+) (".+")', tail, 'when 条件 ask 结论 "问题"'
        )
        return prefix + "当 " + expression(cond) + " 问 " + dst + " | " + quoted(prompt)
    if word == "eventually":
        cond, goal = match(r"when (.+?) then (.+)", tail, "when 触发 then 最终条件")
        return prefix + "若 " + expression(cond) + " 最终 " + expression(goal)
    if word == "exception":
        parent, tail = match(
            r"overrides ([\w@]+) (.+)", tail, "overrides 普通规则编号 when 条件 then 结论 = 表达式"
        )
        prefix += "覆盖 " + parent + " "
    cond = "总是"
    if tail.startswith("when "):
        condition, tail = match(r"when (.+?) then (.+)", tail, "when 条件 then 结论 = 表达式")
        cond = expression(condition)
    dst, value = match(r"([\w@]+|next\([\w@]+\))\s*=\s*(?!=)(.+)", tail, "结论 = 表达式")
    return prefix + "当 " + cond + " 则 " + field_name(dst) + " = " + expression(value)


def statements(lines, module):
    """Continuation lines must be indented. Preserve physical spans for edits and reports."""
    parts = []
    start = 0
    end = 0

    def emit():
        try:
            return start, end, lower(" ".join(parts)), "\n".join(lines[start - 1 : end]).strip()
        except Invalid as exc:
            raise Invalid(f"{module}.req:{start} {exc}") from exc

    for i, full in enumerate(lines, 1):
        line = uncomment(full).strip()
        if not line:
            continue
        # Normalize horizontal spacing outside quoted documentation only.
        code, sep, tail = line.partition('"')
        if "\t" in code or "  " in code:
            line = " ".join(code.split()) + (" " if code.endswith((" ", "\t")) else "") + sep + tail
        if full[0].isspace():
            need(parts, f"{module}.req:{i} 首条语句不能缩进")
        else:
            if parts:
                yield emit()
            start = i
            parts = []
        parts.append(line)
        end = i
    if parts:
        yield emit()
