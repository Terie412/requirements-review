"""Lexical rules for the requirements DSL. Never execute expressions or documentation."""

from __future__ import annotations

import json
import re
from functools import lru_cache

from .terms import Invalid, compose, need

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
FUNCTION = {"min", "max", "if", "abs", "implies", "any", "all", "count"}
ROUNDING = {"floor": "向下", "ceil": "向上", "nearest": "就近"}
TYPES = {"bool": "判断", "int": "整数"}
VALUES = {"true", "false", "na"}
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
    need(k not in RESERVED, "名称与 DSL 保留字冲突 " + k)
    return k


def field_name(k, states):
    m = re.fullmatch(r"next\((\w+)\)", k)
    if m:
        need(m[1] in states, "next 需要声明过的状态 " + m[1])
        return "后" + m[1]
    need(not (k.startswith("后") and k[1:] in states), "后继请写 next(" + k[1:] + ")")
    return name(k)


@lru_cache(maxsize=2048)
def expression(src):
    """Group calls before splitting implications. ! binds to one primary, != is atomic."""
    if re.fullmatch(r"[\w@$]+", src):
        need(src not in {"非", "否", "是", "总是", "na"}, "判断常量请使用 true 或 false")
        return src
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
                val = "implies(" + left + ", " + val + ")"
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
                    need(not tok.startswith("__"), "不能直接调用内部函数")
                    val = ("__if" if tok == "if" else tok) + "(" + ", ".join(args2) + ")"
                else:
                    need(
                        tok not in {"and", "or", "not", "且", "或", "非", "是", "否", "总是", "na"},
                        "逻辑表达式请使用 &&、||、!、true、false",
                    )
                    val = tok
            else:
                need(not neg, "! 后需要判断或括号")
                val = {"&&": "and", "||": "or"}.get(tok, tok)
            if neg:
                val = "(not " * neg + val + ")" * neg
                neg = 0
            parts.append(val)
        need(not nested, "缺少右括号")
        close_arg()
        return args

    return group(False, 0)[0]


PAIR = re.compile(r"(\w+|next\(\w+\))\s*=\s*(-?\w+)")


def kind_of(line):
    word, sep, body = line.partition(" ")
    need(word in KEYWORDS, "未知 DSL 关键字 " + word + "。请使用 spec、input、rule 等英文关键字")
    need(sep and body.strip(), word + " 缺少内容")
    return KEYWORDS[word]


def clause(text):
    _, body = text.split(" ", 1)
    key, refs, tail = match(r"(\w+)\s*\[([\w, ]+)\]\s*(.+)", body, "条款编号 [依据编号] 正文")
    ids = tuple(i.strip() for i in refs.split(","))
    need(all(re.fullmatch(r"\w+", i) for i in ids), "依据编号之间用逗号分隔")
    return key, ids, tail


def statements(lines, module):
    """Continuation lines must be indented. Preserve physical spans for edits and reports."""
    parts = []
    start = 0
    end = 0

    def emit():
        try:
            text = " ".join(parts)
            return (
                text,
                module,
                start,
                kind_of(text),
                "\n".join(lines[start - 1 : end]).strip(),
                end,
            )
        except Invalid as exc:
            raise Invalid(f"{module}.req:{start} {exc}") from exc

    for i, full in enumerate(lines, 1):
        line = uncomment(full).strip()
        if not line:
            continue
        # Keep quotes, comments and the raw physical spans untouched.
        code, sep, tail = line.partition('"')
        code = compose(code)
        if "\t" in code or "  " in code or "\u3000" in code:
            code = " ".join(code.split()) + (" " if code[-1:].isspace() else "")
        line = code + sep + tail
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
