"""A small typed expression language. Deliberately no eval, attributes, callbacks or implicit unit casts."""

from __future__ import annotations

import ast
import keyword
import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache

BOOL = "判断"
LITERAL = "(整数字面量)"
SCALAR = "整数"
DISPLAY_STATES = {"未确定", "不适用"}

# Compose only modern Hangul syllables and voiced kana. Applying Unicode
# normalization to the entire document would also fold unrelated identifiers
# (e.g. the Kelvin sign into K), change quoted evidence and shift edit columns.
DECOMPOSED = re.compile(
    r"[\u3041-\u3096\u309d\u30a1-\u30fa\u30fd][\u3099\u309a]"
    r"|[\u1100-\u1112][\u1161-\u1175][\u11a8-\u11c2]?"
    r"|[\uac00-\ud7a3][\u11a8-\u11c2]"
)


def compose(text):
    if text.isascii():
        return text
    return DECOMPOSED.sub(lambda m: unicodedata.normalize("NFC", m[0]), text)


class Invalid(ValueError):
    pass


def need(ok, why):
    if not ok:
        raise Invalid(why)


@dataclass(frozen=True)
class Domain:
    kind: str
    lo: int = 0
    hi: int = 1
    labels: tuple = ()

    def values(self):
        return (False, True) if self.kind == BOOL else range(self.lo, self.hi + 1)

    def size(self):
        return self.hi - self.lo + 1

    def encode(self, value):
        if self.kind == BOOL:
            need(value in ("是", "否"), f"判断只接受是或否，收到 {value}")
            return value == "是"
        if self.labels:
            value = compose(value)
            # A report qualifies only labels that would otherwise be confused
            # with a missing answer. Accept these back as observation values.
            if value.startswith(self.kind + ".") and value[len(self.kind) + 1 :] in DISPLAY_STATES:
                value = value[len(self.kind) + 1 :]
            need(value in self.labels, f"{value} 不属于 {self.kind}")
            return self.labels.index(value)
        need(re.fullmatch("-?[0-9]+", value), "期望整数，收到 " + value)
        result = int(value)
        need(self.lo <= result <= self.hi, f"{value} 超出 {self.kind}[{self.lo}..{self.hi}]")
        return result

    def pretty(self, value):
        if value is None:
            return "未确定"
        if self.kind == BOOL:
            return "是" if value else "否"
        if self.labels and 0 <= value < len(self.labels):
            label = self.labels[value]
            return f"{self.kind}.{label}" if label in DISPLAY_STATES else label
        return value

    def numeric(self):
        return self.kind != BOOL and not self.labels

    def signature(self):
        return (self.kind, self.lo, self.hi, self.labels)


@dataclass(frozen=True)
class Term:
    op: str
    kind: str
    args: tuple = ()
    value: object = None

    @property
    def names(self):
        if self.op == "var":
            return {self.value}
        return set().union(*(a.names for a in self.args))

    def calc(self, values):
        op = self.op
        if op == "var":
            return values[self.value]
        if op == "val":
            return self.value
        if op == "and":
            return all(a.calc(values) for a in self.args)
        if op == "or":
            return any(a.calc(values) for a in self.args)
        if op == "if":
            return self.args[1 if self.args[0].calc(values) else 2].calc(values)
        x = self.args[0].calc(values)
        if op == "not":
            return not x
        if op == "neg":
            return -x
        if op == "abs":
            return abs(x)
        y = self.args[1].calc(values)
        if op == "eq":
            return x == y
        if op == "ne":
            return x != y
        if op == "lt":
            return x < y
        if op == "le":
            return x <= y
        if op == "gt":
            return x > y
        if op == "ge":
            return x >= y
        if op == "add":
            return x + y
        if op == "sub":
            return x - y
        if op == "mul":
            return x * y
        if op == "div":
            return x // y
        if op == "mod":
            return x % y
        if op == "min":
            return min(x, y)
        if op == "max":
            return max(x, y)
        if op == "implies":
            return (not x) or y
        raise Invalid(op)

    def encode(self, env, z):
        if self.op == "var":
            return env[self.value]
        if self.op == "val":
            return z.BoolVal(self.value) if self.kind == BOOL else z.IntVal(self.value)
        args = [a.encode(env, z) for a in self.args]
        if self.op == "and":
            return z.And(*args)
        if self.op == "or":
            return z.Or(*args)
        if self.op == "if":
            return z.If(*args)
        x = args[0]
        y = args[1] if len(args) > 1 else None
        return {
            "not": lambda: z.Not(x),
            "neg": lambda: -x,
            "abs": lambda: z.If(x < 0, -x, x),
            "eq": lambda: x == y,
            "ne": lambda: x != y,
            "lt": lambda: x < y,
            "le": lambda: x <= y,
            "gt": lambda: x > y,
            "ge": lambda: x >= y,
            "add": lambda: x + y,
            "sub": lambda: x - y,
            "mul": lambda: x * y,
            "div": lambda: x / y,
            "mod": lambda: x % y,
            "min": lambda: z.If(x <= y, x, y),
            "max": lambda: z.If(x >= y, x, y),
            "implies": lambda: z.Implies(x, y),
        }[self.op]()


OPS = {
    ast.Add: "add",
    ast.Sub: "sub",
    ast.Mult: "mul",
    ast.FloorDiv: "div",
    ast.Mod: "mod",
    ast.Eq: "eq",
    ast.NotEq: "ne",
    ast.Lt: "lt",
    ast.LtE: "le",
    ast.Gt: "gt",
    ast.GtE: "ge",
}
FUN = {"min": "min", "max": "max", "abs": "abs", "__if": "if", "implies": "implies"}
RESERVED = set(FUN) | {
    "true",
    "false",
    "na",
    "next",
    "if",
    "any",
    "all",
    "count",
    "是",
    "否",
    "总是",
    "且",
    "或",
    "非",
    "当",
    "则",
    "要求",
    "问",
    "据",
    "给",
    "应",
    "最终",
    "覆盖",
    "初始",
    "若",
    "and",
    "or",
    "not",
    "True",
    "False",
}


# Keep the lexer, expression whitelist and module boundary grammar in sync.
# Reject compatibility spellings before Python can silently fold two distinct names.
LETTERS = (
    r"\u3005-\u3007\u3041-\u3096\u309d-\u309f\u30a1-\u30fa\u30fc-\u30ff"
    r"\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7a3\U00020000-\U0002ebef\U00030000-\U000323af"
)
IDENT = re.compile(rf"[A-Za-z_{LETTERS}][A-Za-z_0-9{LETTERS}]*")
MODULE_NAME = rf"[a-z{LETTERS}][a-z0-9_{LETTERS}]*"
EXPRESSION = re.compile(rf"[{LETTERS}A-Za-z0-9_(), +*/%<>=!-]+")


def ident(name):
    need(
        len(name) <= 60
        and IDENT.fullmatch(name)
        and name.isidentifier()
        and not keyword.iskeyword(name)
        and unicodedata.normalize("NFKC", name) == name
        and name not in RESERVED
        and not name.startswith("__"),
        "名称不可用 " + name,
    )
    return name


@lru_cache(maxsize=2048)
def expression_tree(cooked):
    # Only cache syntax. Type checking and substitution always use the current module.
    return ast.parse(cooked, mode="eval").body


def parse_expr(raw, domains, enums, expected=None, scales=None, states=()):
    need(0 < len(raw) <= 650, "表达式为空或过长")
    literals = {lab: (kind, i) for kind, dom in enums.items() for i, lab in enumerate(dom.labels)}

    def numeric(k):
        return k not in enums and k != BOOL

    def unify(x, y):
        if x == y:
            return x
        if x == LITERAL and numeric(y):
            return y
        if y == LITERAL and numeric(x):
            return x
        raise Invalid("单位或类型不同 " + x + " 与 " + y)

    def walk(n):
        if type(n) is ast.Constant:
            need(
                type(n.value) is int and abs(n.value) <= 10**12,
                "只允许整数常数，百分比请明确写出分子和分母",
            )
            return Term("val", LITERAL, value=n.value)
        if type(n) is ast.Name:
            k = n.id
            if k in ("true", "false"):
                return Term("val", BOOL, value=k == "true")
            if k in literals:
                return Term("val", literals[k][0], value=literals[k][1])
            need(not (k.startswith("后") and k[1:] in states), "后继请写 next(" + k[1:] + ")")
            need(k in domains, "未声明的词 " + k)
            return Term("var", domains[k].kind, value=k)
        if type(n) is ast.BoolOp:
            args = tuple(map(walk, n.values))
            need(all(a.kind == BOOL for a in args), "且、或只连接判断")
            return Term("and" if type(n.op) is ast.And else "or", BOOL, args)
        if type(n) is ast.UnaryOp:
            a = walk(n.operand)
            if type(n.op) is ast.Not:
                need(a.kind == BOOL, "! 需要一个判断")
                return Term("not", BOOL, (a,))
            need(type(n.op) is ast.USub and numeric(a.kind), "不支持此一元操作")
            return Term("neg", a.kind, (a,))
        if type(n) is ast.Compare:
            need(len(n.ops) == 1 and type(n.ops[0]) in OPS, "请把连续比较拆成两句，用 && 连接")
            a, b = walk(n.left), walk(n.comparators[0])
            kind = unify(a.kind, b.kind)
            op = OPS[type(n.ops[0])]
            need(op in ("eq", "ne") or numeric(kind), "枚举和判断值没有大小顺序")
            return Term(op, BOOL, (a, b))
        if type(n) is ast.BinOp:
            need(type(n.op) in OPS, "仅支持 + - * // %，取整方式请显式说明")
            a, b = walk(n.left), walk(n.right)
            need(numeric(a.kind) and numeric(b.kind), "算术运算需要数字")
            op = OPS[type(n.op)]
            if op in ("div", "mod"):
                need(b.op == "val" and b.kind == LITERAL and b.value > 0, "除数必须是正整数常数")
                kind = a.kind
            elif op == "mul":
                need(
                    LITERAL in (a.kind, b.kind) or SCALAR in (a.kind, b.kind),
                    "相乘时至少一边需无量纲",
                )
                if a.kind == LITERAL:
                    kind = b.kind
                elif b.kind == LITERAL:
                    kind = a.kind
                else:
                    kind = b.kind if a.kind == SCALAR else a.kind
            else:
                kind = unify(a.kind, b.kind)
            return Term(op, kind, (a, b))
        if type(n) is ast.Call:
            if isinstance(n.func, ast.Name) and n.func.id == "next":
                need(
                    len(n.args) == 1
                    and not n.keywords
                    and isinstance(n.args[0], ast.Name)
                    and n.args[0].id in states,
                    "next 只接受已声明的状态名",
                )
                k = "后" + n.args[0].id
                return Term("var", domains[k].kind, value=k)
            if type(n.func) is ast.Name and scales and n.func.id in scales:
                scale = scales[n.func.id]
                need(len(n.args) == 1 and not n.keywords, "换算只接受一项")
                x = walk(n.args[0])
                unify(x.kind, scale["src"])
                k = scale["dst"]

                def num(v):
                    return Term("val", LITERAL, value=v)

                val = Term("mul", k, (x, num(scale["mul"])))
                d = scale["div"]
                if scale["round"] == "向上":
                    val = Term("add", k, (val, num(d - 1)))
                if scale["round"] == "就近":
                    val = Term("add", k, (val, num(d // 2)))
                return Term("div", k, (val, num(d)))
            need(
                type(n.func) is ast.Name and n.func.id in FUN and not n.keywords,
                "未定义的函数，请用 min、max、abs、if、implies 或已声明的换算",
            )
            op = FUN[n.func.id]
            args = tuple(map(walk, n.args))
            need(len(args) == {"if": 3, "abs": 1}.get(op, 2), "函数的参数个数不对")
            if op == "if":
                need(args[0].kind == BOOL, "if 的首项必须是判断")
                kind = unify(args[1].kind, args[2].kind)
            elif op == "implies":
                need(all(t.kind == BOOL for t in args), "蕴含两边都需要判断")
                kind = BOOL
            else:
                kind = unify(args[0].kind, args[-1].kind)
                need(numeric(kind), "最小、最大、绝对值只支持数字")
            return Term(op, kind, args)
        raise Invalid("不支持的表达式结构 " + type(n).__name__)

    # No object access, Python runtime calls, substitutions inside an identifier or implicit conversions.
    need(
        EXPRESSION.fullmatch(raw) and unicodedata.normalize("NFKC", raw) == raw and "**" not in raw,
        "表达式含有未定义的符号",
    )
    try:
        expr = walk(expression_tree(raw))
    except (SyntaxError, RecursionError, ValueError) as exc:
        raise Invalid(f"无法解析 {raw} ({exc})") from exc
    if expected:
        unify(expected, expr.kind)
    return expr
