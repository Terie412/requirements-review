"""Read UTF-8 requirements. Imports are local, acyclic, explicit and order independent."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from math import prod
from pathlib import Path

from .groups import aggregate, expand_rows
from .syntax import (
    EFFECT,
    MODES,
    PAIR,
    ROUNDING,
    TYPES,
    clause,
    expression,
    field_name,
    match,
    quoted,
    statements,
)
from .syntax import name as check_name
from .terms import (
    BOOL,
    FUN,
    MODULE_NAME,
    SCALAR,
    Domain,
    Invalid,
    Term,
    compose,
    ident,
    need,
    parse_expr,
)

ROOT = Path(__file__).resolve().parents[2]
SPEC = ROOT / "assets" / "examples"


@dataclass
class Row:
    text: str
    module: str
    line: int
    kind: str
    source: str
    end: int

    @property
    def display(self):
        return self.source

    @property
    def loc(self):
        return f"{self.module}.req:{self.line}"


@dataclass
class Rule:
    key: str
    row: Row
    refs: tuple
    cond: Term
    out: str
    result: Term | None
    parent: str = ""
    question: str = ""
    children: list = field(default_factory=list)
    tier_input: str = ""


@dataclass
class Check:
    key: str
    row: Row
    refs: tuple
    expr: Term
    trigger: Term | None = None


@dataclass
class Case:
    key: str
    row: Row
    given: dict
    expect: dict


class LocalFiles:
    """One read snapshot per catalogue. Check each imported path before caching its text."""

    def __init__(self, folder):
        self.folder = Path(folder).resolve()
        self.files = {}
        self.spellings = None

    def read(self, key):
        if key not in self.files:
            # Use the real spelling, even on case-insensitive filesystems.
            # Directory order must not decide which equivalent name wins.
            if self.spellings is None:
                self.spellings = {}
                need(self.folder.is_dir(), "缺少本地规格 " + key)
                for path in self.folder.iterdir():
                    if path.suffix == ".req":
                        self.spellings.setdefault(compose(path.stem), []).append(path)
            matches = self.spellings.get(key, [])
            need(matches, "缺少本地规格 " + key)
            need(len(matches) == 1, "组合字符规范化后模块名重复 " + key)
            file = matches[0]
            need(file.is_file() and file.resolve().parent == self.folder, "缺少本地规格 " + key)
            self.files[key] = file.read_text(encoding="utf-8-sig")
        return self.files[key]


def read_tree(name, folder=SPEC, sources=None):
    loaded = {}
    rows = []
    if sources is not None:
        normalized = {compose(key): body for key, body in sources.items()}
        need(len(normalized) == len(sources), "组合字符规范化后模块名重复")
        sources = normalized
    if sources is None and not isinstance(folder, LocalFiles):
        folder = LocalFiles(folder)

    def visit(n, path):
        need(
            re.fullmatch(MODULE_NAME, n)
            and n.isidentifier()
            and unicodedata.normalize("NFKC", n) == n,
            "模块名须以小写英文字母、汉字、假名或韩文音节开头，可接数字与下划线",
        )
        need(n not in path, "模块循环引用 " + " → ".join(path + [n]))
        if n in loaded:
            return
        if sources is not None:
            need(n in sources, "审查包缺少本地模块 " + n)
            raw = sources[n]
        else:
            raw = folder.read(n)
        body = raw.splitlines()
        if "# 模块 " in raw or "# module " in raw:
            for i, full in enumerate(body, 1):
                need(
                    not full.startswith(("# 模块 ", "# module ")),
                    f"{n}.req:{i} “# module ”和“# 模块 ”只用于独立审查包的文件边界",
                )
        local = [Row(*args) for args in statements(body, n)]
        for row in local:
            if row.kind == "引入":
                visit(row.text.split(" ", 1)[1].strip(), path + [n])
        loaded[n] = raw
        rows.extend(local)

    visit(compose(name), [])
    return loaded, rows


class Spec:
    def __init__(self, name, folder=SPEC, sources=None):
        name = compose(name)
        self.name = name
        self.files, self.raw_rows = read_tree(name, folder, sources)
        self.rows = expand_rows(self.raw_rows)
        self.title = ""
        self.headings = {}
        self.docs = []
        self.units = {SCALAR}
        self.enums = {}
        self.domains = {}
        self.inputs = {}
        self.states = {}
        self.initial = {}
        self.outputs = {}
        self.facts = {}
        self.named = {}
        self.rules = {}
        self.cases = []
        self.checks = []
        self.where = []
        self.used = set()
        self.effects = []
        self.by_output = {}
        self.order = []
        self.origins = {}
        self.amendments = {}
        self.choice_name = None
        self.criteria = []
        self.applicability = {}
        self.choices = {}
        self.scales = {}
        self.scales_used = set()
        loc = "规格"

        def unique(k, row):
            ident(k)
            need(k not in self.named and k not in self.domains, "条目编号重复或与字段重名 " + k)
            self.named[k] = row

        def factrefs(refs):
            for k in refs:
                need(k in self.facts, "未声明依据 " + k)
            self.used.update(refs)
            return refs

        def declare(key, d, where, *, successor=False):
            # The extra internal prefix is not part of the user's 60-character name.
            if not successor:
                ident(key)
            need(
                key not in self.named and key not in self.domains and key not in symbols,
                "变量重复或与枚举选项重名 " + key,
            )
            self.domains[key] = d
            self.origins[key] = where

        def expr(raw, kind=BOOL, allowed=None):
            code = expression(raw)
            if "$" in code or "@" in code or re.search(r"\b(?:any|all|count)\(", code):
                code = aggregate(code, {k: d.labels for k, d in self.enums.items()})
            term = parse_expr(code, self.domains, self.enums, kind, self.scales, self.states)
            self.scales_used.update(k for k in self.scales if re.search(r"\b" + k + r" *\(", raw))
            if allowed is not None:
                need(
                    term.names <= set(allowed),
                    "引用了不允许的变量 " + ", ".join(sorted(term.names - set(allowed))),
                )
            return term

        def literal(domain, value):
            if domain.kind == BOOL:
                need(value in ("true", "false"), "bool 值请写 true 或 false")
                return value == "true"
            return domain.encode(value)

        def type_name(token):
            need(token not in (BOOL, SCALAR), "内置类型请写 bool 或 int")
            return TYPES.get(token, token)

        def parse_pairs(text, domain):
            values = {}
            for part in text.split(","):
                pair = PAIR.fullmatch(part.strip())
                need(pair, "case 需要 字段 = 值")
                field = field_name(pair[1], self.states)
                need(
                    field in domain and field not in values,
                    "case 引用了不存在或重复的字段 " + field,
                )
                value = pair[2]
                if value == "na":
                    need(domain is self.outputs, "na 只用于 expect")
                    values[field] = None
                else:
                    values[field] = literal(domain[field], value)
            return values

        symbols = set()
        try:
            for row in self.rows:
                loc = row.loc
                k = row.kind
                body = row.text.split(" ", 1)[1].strip()
                if k == "专题":
                    need(row.module not in self.headings, "每份文件只能有一个专题")
                    body = quoted(body)
                    self.headings[row.module] = body
                    if row.module == name:
                        self.title = body
                elif k in ("范围", "意图", "出处", "术语", "引入"):
                    if k != "引入":
                        quoted(body)
                    self.docs.append(row)
                elif k in ("依据", "假设"):
                    code, sp, why = body.partition(" ")
                    need(sp and why.strip(), "需要解释具体的依据或假设")
                    quoted(why)
                    unique(code, row)
                    self.facts[code] = row
                elif k == "单位":
                    for u in body.split():
                        check_name(ident(u))
                        need(
                            u not in self.units and u not in self.enums and u != BOOL,
                            "重复单位或类型 " + u,
                        )
                        self.units.add(u)
                elif k == "枚举":
                    typename, eq, items = body.partition("=")
                    typename = check_name(ident(typename.strip()))
                    need(
                        eq
                        and typename not in self.enums
                        and typename not in self.units
                        and typename != BOOL,
                        "枚举类型无效或重复",
                    )
                    labels = tuple(check_name(ident(x.strip())) for x in items.split("|"))
                    need(
                        len(labels) >= 2
                        and len(set(labels)) == len(labels)
                        and not symbols.intersection(labels),
                        "枚举需至少两个互不重名的词",
                    )
                    self.enums[typename] = Domain(typename, 0, len(labels) - 1, labels)
                    symbols.update(labels)
            for module in self.files:
                need(module in self.headings, module + " 缺少专题")
            for row in self.rows:
                loc = row.loc
                if row.kind == "换算":
                    label, refs, body = clause(row.text)
                    check_name(label)
                    src, dst, a, b, rounding = match(
                        r"(\w+)\s*->\s*(\w+)\s*\*\s*(\d+)\s*/\s*(\d+) (ceil|floor|nearest)",
                        body,
                        "来源单位 -> 目标单位 * 分子 / 分母 floor、ceil 或 nearest",
                    )
                    src, dst = type_name(src), type_name(dst)
                    unique(label, row)
                    need(
                        src in self.units
                        and dst in self.units
                        and 0 < int(a) <= 10**9
                        and 0 < int(b) <= 10**9,
                        "换算单位或比例错误",
                    )
                    self.scales[label] = dict(
                        src=src,
                        dst=dst,
                        mul=int(a),
                        div=int(b),
                        round=ROUNDING[rounding],
                        refs=factrefs(refs),
                    )
                    continue
                if row.kind == "候选":
                    key, ty, mode = match(
                        r"candidate (\w+)\s*:\s*(\w+) (any|unique)",
                        row.text,
                        "candidate 名称 : 枚举 any 或 unique",
                    )
                    check_name(key)
                    need(
                        ty in self.enums and not self.choice_name, "一个专题只允许一个枚举候选字段"
                    )
                    need(self.enums[ty].size() <= 32, "候选至多三十二项")
                    self.choice_name = key
                    self.choice_mode = MODES[mode]
                    self.inputs[key] = self.enums[ty]
                    declare(key, self.enums[ty], row)
                    continue
                if row.kind == "待选":
                    key, refs, body = clause(row.text)
                    check_name(key)
                    ty, prompt = match(r':\s*(\w+) (".+")', body, ': 枚举 "待选问题"')
                    need(ty in self.enums, "option 需指向一种枚举")
                    self.choices[key] = dict(
                        labels=self.enums[ty].labels, question=quoted(prompt), refs=factrefs(refs)
                    )
                    self.inputs[key] = self.enums[ty]
                    declare(key, self.enums[ty], row)
                    continue
                if row.kind not in ("输入", "结论", "状态"):
                    continue
                mode = row.kind
                key, ty, lo, hi, init = match(
                    r"(?:input|output|state) (\w+)\s*:\s*(\w+)(?:\[(-?\d+)\.\.(-?\d+)\])?(?: init (-?\w+))?",
                    row.text,
                    "字段名 : 类型" + (" init 初值" if mode == "状态" else ""),
                )
                check_name(key)
                ty = type_name(ty)
                if ty in self.units:
                    need(
                        lo is not None and -(10**12) <= int(lo) <= int(hi) <= 10**12,
                        "数值字段需要有界的整数区间",
                    )
                    dom = Domain(ty, int(lo), int(hi))
                else:
                    need(lo is None and (ty == BOOL or ty in self.enums), "未知类型或单位 " + ty)
                    dom = Domain(BOOL) if ty == BOOL else self.enums[ty]
                need(bool(init) == (mode == "状态"), "仅状态字段必须有初始值")
                declare(key, dom, row)
                if mode == "输入":
                    self.inputs[key] = dom
                if mode == "结论":
                    self.outputs[key] = dom
                if mode == "状态":
                    self.states[key] = dom
                    self.initial[key] = literal(dom, init)
                    declare("后" + key, dom, row, successor=True)
                    self.outputs["后" + key] = dom
            self.sources = {**self.states, **self.inputs}
            self.by_output = {key: [] for key in self.outputs}
            need(
                not self.states or not self.choices,
                "不能把待选解释当作可逐步改变的事件。请为每种解释分别建一个跨步专题。",
            )
            for row in self.rows:
                loc = row.loc
                if row.kind in (
                    "专题",
                    "范围",
                    "意图",
                    "出处",
                    "术语",
                    "依据",
                    "假设",
                    "单位",
                    "引入",
                    "枚举",
                    "状态",
                    "输入",
                    "结论",
                    "换算",
                    "待选",
                    "候选",
                ):
                    continue
                if row.kind == "例子":
                    key, given, expect = match(
                        r"case (\w+) given (.+?) expect (.+)",
                        row.text,
                        "case ID given 输入 = 值 expect 结论 = 值",
                    )
                    unique(key, row)
                    self.cases.append(
                        Case(
                            key,
                            row,
                            parse_pairs(given, self.sources),
                            parse_pairs(expect, self.outputs),
                        )
                    )
                    continue
                mode = row.kind
                key, refs, body = clause(row.text)
                unique(key, row)
                refs = factrefs(refs)
                if mode == "影响":
                    x, action, y = match(
                        r"(\w+) (changes|preserves) (\w+)", body, "输入 changes 或 preserves 结论"
                    )
                    need(x in self.inputs and y in self.outputs, "影响需要一个输入和一个结论")
                    need(
                        not self.states and not self.choice_name,
                        "跨输入的影响比较限于一次判断，不比较跨步或候选集合",
                    )
                    self.effects.append(
                        dict(
                            id=key, refs=refs, origin=x, mode=EFFECT[action], target=y, line=row.loc
                        )
                    )
                    continue
                if mode == "合规":
                    need(self.choice_name, "require 需要同时声明 candidate")
                    self.criteria.append(Check(key, row, refs, expr(body)))
                    continue
                if mode == "适用":
                    dst, cond = match(r"(\w+) when (.+)", body, "结论 when 条件")
                    need(
                        dst in self.outputs
                        and dst not in self.applicability
                        and dst not in {"后" + k for k in self.states},
                        "适用范围必须唯一且只用于普通结论",
                    )
                    self.applicability[dst] = Check(key, row, refs, expr(cond))
                    continue
                if mode == "分档":
                    name, out, cells = match(
                        r"by (\w+) (\w+|next\(\w+\))\s*=\s*(-?\d+(?: *, *-?\d+)*)",
                        body,
                        "by 输入 结论 = 值, 值",
                    )
                    out = field_name(out, self.states)
                    need(
                        name in self.sources and out in self.outputs,
                        "分档必须指定输入表头和已声明结论",
                    )
                    d = self.sources[name]
                    need(d.numeric() and self.outputs[out].numeric(), "分档要求两个数值字段")
                    nums = [int(x.strip()) for x in cells.split(",")]
                    need(
                        len(nums) == d.size() and len(nums) <= 96,
                        "分档数和输入取值数不一致，或超过 96 档",
                    )
                    value = Term("val", self.outputs[out].kind, value=nums[-1])
                    for i in range(len(nums) - 2, -1, -1):
                        cond = expr(name + " == " + str(d.lo + i))
                        value = Term(
                            "if", value.kind, (cond, Term("val", value.kind, value=nums[i]), value)
                        )
                    self.rules[key] = Rule(
                        key, row, refs, expr("true"), out, value, tier_input=name
                    )
                    continue
                if mode == "撤下":
                    need(ident(body) not in self.amendments, "同一条款被撤下两次")
                    self.amendments[body] = row
                    continue
                if mode in ("规则", "例外", "待定"):
                    parent = ""
                    if mode == "例外":
                        parent, body = match(
                            r"overrides (\w+) (.+)", body, "overrides 普通规则编号 条件与结论"
                        )
                    if mode == "待定":
                        cond, dst, question = match(
                            r'when (.+?) ask (\w+|next\(\w+\)) (".+")',
                            body,
                            'when 条件 ask 结论 "问题"',
                        )
                        question = quoted(question)
                        result = None
                    else:
                        cond = "true"
                        if body.startswith("when "):
                            cond, body = match(
                                r"when (.+?) then (.+)", body, "when 条件 then 结论 = 表达式"
                            )
                        dst, value = match(
                            r"(\w+|next\(\w+\))\s*=\s*(?!=)(.+)", body, "结论 = 表达式"
                        )
                        question = ""
                    out = field_name(dst, self.states)
                    need(out in self.outputs, "未声明结论 " + out)
                    if not question:
                        result = expr(value, self.outputs[out].kind)
                    self.rules[key] = Rule(
                        key, row, refs, expr(cond), out, result, parent, question
                    )
                elif mode in ("限定", "保证", "始终", "存在", "可达"):
                    if mode in ("始终", "可达"):
                        need(self.states, "时序性质需要状态")
                    allowed = (
                        self.sources
                        if mode == "限定"
                        else self.states
                        if mode in ("始终", "可达")
                        else None
                    )
                    term = expr(body, BOOL, allowed)
                    (self.where if mode == "限定" else self.checks).append(
                        Check(key, row, refs, term)
                    )
                elif mode == "终须":
                    trigger, goal = match(
                        r"when (.+?) then (.+)", body, "when 触发条件 then 最终条件"
                    )
                    need(self.states, "eventually 要求声明状态")
                    self.checks.append(
                        Check(
                            key,
                            row,
                            refs,
                            expr(goal, BOOL, self.states),
                            expr(trigger, BOOL, self.states),
                        )
                    )
                else:
                    raise Invalid("未知语句 " + mode)
            for key, row in self.amendments.items():
                loc = row.loc
                need(
                    key in self.rules and self.rules[key].row.module != row.module,
                    "只能显式撤下引入的条款 " + key,
                )
                del self.rules[key]
            for rule in self.rules.values():
                loc = rule.row.loc
                self.by_output[rule.out].append(rule)
                if rule.parent:
                    parent = self.rules.get(rule.parent)
                    need(
                        parent
                        and parent.out == rule.out
                        and not parent.question
                        and not parent.parent,
                        "例外须直接引用同一结论的普通规则",
                    )
                    parent.children.append(rule)
            need(self.outputs or self.criteria, "必须说明至少一个待回答的结论")
            if self.choice_name:
                need(
                    not self.states and self.criteria and not self.choices,
                    "候选问题需同时提供合规约束，本版不能与跨步状态或待选解释混用",
                )
                need(
                    all(self.choice_name not in x.expr.names for x in self.where),
                    "不得用限定提前排除候选，请用合规约束",
                )
                need(
                    all(
                        self.choice_name not in r.cond.names
                        and (not r.result or self.choice_name not in r.result.names)
                        for r in self.rules.values()
                    ),
                    "候选只用在合规约束中",
                )
                need(
                    all(
                        self.choice_name not in c.expr.names
                        for c in self.checks + list(self.applicability.values())
                    )
                    and all(self.choice_name not in c.given for c in self.cases),
                    "候选只用在合规约束中",
                )
            need(
                not (set(self.scales) & (set(self.domains) | symbols | set(FUN))),
                "变量名和换算名冲突",
            )
            self.dependencies = {k: set() for k in self.outputs}
            for rule in self.rules.values():
                self.dependencies[rule.out] |= rule.cond.names
                if rule.result:
                    self.dependencies[rule.out] |= rule.result.names
            for k, c in self.applicability.items():
                self.dependencies[k] |= c.expr.names

            def order(k, ancestors):
                if k in self.order or k not in self.outputs:
                    return
                need(k not in ancestors, "同次判定出现循环 " + " → ".join(ancestors + [k]))
                for v in sorted(self.dependencies[k]):
                    order(v, ancestors + [k])
                self.order.append(k)

            for var in self.outputs:
                loc = self.origins[var].loc
                order(var, [])
            self.size = prod(d.size() for d in self.sources.values())
            self.state_size = prod(d.size() for d in self.states.values())
            self.alphabet = prod(d.size() for d in self.inputs.values())
            self.unused = sorted(set(self.facts) - self.used)
        except Invalid as err:
            raise Invalid(loc + " " + str(err)) from err

    def pretty(self, env):
        return {k: self.domains[k].pretty(v) for k, v in env.items() if k in self.domains}

    def inputs_for(self, name):
        if name not in self.outputs:
            return {name}
        return set().union(*(self.inputs_for(x) for x in self.dependencies[name]))

    def expand(self, marker="模块"):
        return (
            "\n\n".join(f"# {marker} {k}.req\n" + txt.rstrip() for k, txt in self.files.items())
            + "\n"
        )
