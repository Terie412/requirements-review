"""Finite quantifiers expanded into the same typed formulas. No selection order is assumed."""

import re

from .syntax import kind_of
from .terms import Invalid, need

QUANTIFIER = re.compile(r"(?<!\w)(any|all|count)\(")


def aggregate(expr, groups):
    for _ in range(16):
        m = QUANTIFIER.search(expr)
        if not m:
            need("$" not in expr and "@" not in expr, "未绑定的成员占位符")
            return expr
        name = m[1]
        i = m.end()
        j = expr.find(",", i)
        need(j >= i, "量词缺少范围")
        kind = expr[i:j].strip()
        need(
            kind in groups and 1 <= len(groups[kind]) <= 8, "有限量词需要已声明的枚举，最多八名成员"
        )
        end = j + 1
        depth = 1
        while end < len(expr) and depth:
            depth += (expr[end] == "(") - (expr[end] == ")")
            end += 1
        need(depth == 0, "量词括号不匹配")
        body = expr[j + 1 : end - 1].strip()
        need("$" in body and not QUANTIFIER.search(body), "量词中要用 $ 指定成员，不允许嵌套")
        cells = [body.replace("$", nm) for nm in groups[kind]]
        if name == "count":
            part = " + ".join("__if(" + x + ", 1, 0)" for x in cells)
        else:
            part = (" or " if name == "any" else " and ").join("(" + x + ")" for x in cells)
        expr = expr[: m.start()] + "(" + part + ")" + expr[end:]
        need(len(expr) < 1900, "量词展开过大")
    raise Invalid("同一行量词过多")


def expand_rows(rows):
    groups = {}
    for row in rows:
        if row.kind == "枚举":
            typ, _, texts = row.text[5:].partition("=")
            groups[typ.strip()] = [x.strip() for x in texts.split("|")]
    out = []
    for row in rows:
        if row.kind != "逐个":
            out.append(row)
            continue
        try:
            _, group, text = row.text.split(" ", 2)
            need(
                group in groups and 1 <= len(groups[group]) <= 8,
                "each 需要已声明的枚举，最多八名成员",
            )
            kind = kind_of(text)
            code, quote, prose = text.partition('"')
            need(
                "@" in code
                and kind
                in {
                    "输入",
                    "结论",
                    "状态",
                    "规则",
                    "保证",
                    "合规",
                    "限定",
                    "始终",
                    "例外",
                    "适用",
                    "待定",
                    "存在",
                },
                "each 后需要使用 @ 成员的字段或条款",
            )
            for k in groups[group]:
                out.append(
                    type(row)(
                        code.replace("@", k) + quote + prose,
                        row.module,
                        row.line,
                        kind,
                        row.source,
                        row.end,
                    )
                )
        except (ValueError, IndexError) as exc:
            raise Invalid(row.loc + " " + str(exc)) from exc
    return out
