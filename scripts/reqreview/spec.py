"""Read UTF-8 requirements. Imports are local, acyclic, explicit and order independent."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from math import prod
from pathlib import Path

from .groups import expand_rows
from .terms import BOOL, FUN, SCALAR, Domain, Invalid, Term, ident, need, parse_expr

ROOT = Path(__file__).resolve().parents[2]
SPEC = ROOT / "assets" / "examples"


@dataclass
class Row:
    text: str
    module: str
    line: int
    kind: str
    source: str = ""
    end: int = 0

    @property
    def display(self):
        return self.source or self.text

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

    def read(self, key):
        if key not in self.files:
            file = self.folder / (key + ".req")
            need(file.is_file() and file.resolve().parent == self.folder, "缺少本地规格 " + key)
            self.files[key] = file.read_text(encoding="utf-8-sig")
        return self.files[key]


def read_tree(name, folder=SPEC, sources=None):
    loaded = {}
    rows = []
    if sources is None and not isinstance(folder, LocalFiles):
        folder = LocalFiles(folder)

    def visit(n, path):
        need(re.fullmatch(r"[a-z][a-z0-9_]*", n), "模块名只能使用小写字母、数字和下划线")
        need(n not in path, "模块循环引用 " + " → ".join(path + [n]))
        if n in loaded:
            return
        if sources is not None:
            need(n in sources, "审查包缺少本地模块 " + n)
            raw = sources[n]
        else:
            raw = folder.read(n)
        local = []
        body = raw.splitlines()
        first = next((t.strip() for t in body if t.strip() and not t.lstrip().startswith("#")), "")
        if "# 模块 " in raw:
            for i, full in enumerate(body, 1):
                need(
                    not full.startswith("# 模块 "),
                    f"{n}.req:{i} “# 模块 ”只用于独立审查包的文件边界",
                )
        if re.match("[a-zA-Z]", first):
            from .syntax import statements

            for start, end, text, source in statements(body, n):
                local.append(Row(text, n, start, text.partition(" ")[0], source, end))
        else:
            for i, full in enumerate(body, 1):
                line = full.split("#", 1)[0].strip()
                if not line:
                    continue
                kind, space, tail = line.partition(" ")
                need(space and tail.strip(), f"{n}.req:{i} 语句缺少内容")
                local.append(Row(line, n, i, kind))
        for row in local:
            if row.kind == "引入":
                visit(row.text.split(" ", 1)[1].strip(), path + [n])
        loaded[n] = raw
        rows.extend(local)

    visit(name, [])
    return loaded, rows


class Spec:
    def __init__(self, name, folder=SPEC, sources=None):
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

        def factrefs(text):
            refs = tuple(text.split(","))
            for k in refs:
                need(k in self.facts, "未声明依据 " + k)
            self.used.update(refs)
            return refs

        def declare(key, d, where):
            ident(key)
            need(
                key not in self.named and key not in self.domains and key not in symbols,
                "变量重复或与枚举选项重名 " + key,
            )
            self.domains[key] = d
            self.origins[key] = where

        def expr(raw, kind=BOOL, allowed=None):
            term = parse_expr(raw, self.domains, self.enums, kind, self.scales)
            self.scales_used.update(k for k in self.scales if re.search(r"\b" + k + r" *\(", raw))
            if allowed is not None:
                need(
                    term.names <= set(allowed),
                    "引用了不允许的变量 " + ", ".join(sorted(term.names - set(allowed))),
                )
            return term

        def parse_pairs(text, domain):
            values = {}
            for part in text.split(","):
                k, e, v = part.strip().partition("=")
                k = k.strip()
                need(e and k in domain and k not in values, "例子引用了不存在或重复的字段 " + k)
                if v.strip() == "不适用" and domain is self.outputs:
                    need(k in self.outputs, "未声明结论")
                    values[k] = None
                else:
                    values[k] = domain[k].encode(v.strip())
            return values

        symbols = set()
        try:
            for row in self.rows:
                loc = row.loc
                k, body = row.text.split(" ", 1)
                body = body.strip()
                if k == "专题":
                    need(row.module not in self.headings, "每份文件只能有一个专题")
                    self.headings[row.module] = body
                    if row.module == name:
                        self.title = body
                elif k in ("范围", "意图", "出处", "术语", "引入"):
                    self.docs.append(row)
                elif k in ("依据", "假设"):
                    code, sp, why = body.partition(" ")
                    need(sp and why.strip(), "需要解释具体的依据或假设")
                    unique(code, row)
                    self.facts[code] = row
                elif k == "单位":
                    for u in body.split():
                        ident(u)
                        need(
                            u not in self.units and u not in self.enums and u != BOOL,
                            "重复单位或类型 " + u,
                        )
                        self.units.add(u)
                elif k == "枚举":
                    typename, eq, items = body.partition("=")
                    typename = ident(typename.strip())
                    need(
                        eq
                        and typename not in self.enums
                        and typename not in self.units
                        and typename != BOOL,
                        "枚举类型无效或重复",
                    )
                    labels = tuple(ident(x.strip()) for x in items.split("|"))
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
                    m = re.fullmatch(
                        r"换算 (\w+) 据 ([\w,]+) 从 (\w+) 到 (\w+) 乘 (\d+) 除 (\d+) (向上|向下|就近)",
                        row.text,
                    )
                    need(m, "换算需要给出依据、两种单位、整数比例和取整方式")
                    label, refs, src, dst, a, b, rounding = m.groups()
                    unique(label, row)
                    need(
                        src in self.units
                        and dst in self.units
                        and int(b) > 0
                        and 0 < int(a) <= 10**9
                        and int(b) <= 10**9,
                        "换算单位或比例错误",
                    )
                    self.scales[label] = dict(
                        src=src,
                        dst=dst,
                        mul=int(a),
                        div=int(b),
                        round=rounding,
                        refs=factrefs(refs),
                    )
                    continue
                if row.kind == "候选":
                    m = re.fullmatch(r"候选 (\w+) *: *(\w+) (允许多解|必须唯一)", row.text)
                    need(
                        m and m[2] in self.enums and not self.choice_name,
                        "一个专题只允许一个枚举候选字段",
                    )
                    key, ty, mode = m.groups()
                    need(self.enums[ty].size() <= 32, "候选至多三十二项")
                    self.choice_name = key
                    self.choice_mode = mode
                    self.inputs[key] = self.enums[ty]
                    declare(key, self.enums[ty], row)
                    continue
                if row.kind == "待选":
                    m = re.fullmatch(r"待选 (\w+) 据 ([\w,]+) *: *(\w+) *\| *(.+)", row.text)
                    need(m and m[3] in self.enums, "待选需指向一种枚举并说明尚待回答的问题")
                    name, refs, ty, prompt = m.groups()
                    self.choices[name] = dict(
                        labels=self.enums[ty].labels, question=prompt, refs=factrefs(refs)
                    )
                    self.inputs[name] = self.enums[ty]
                    declare(name, self.enums[ty], row)
                    continue
                if row.kind not in ("输入", "结论", "状态"):
                    continue
                m = re.fullmatch(
                    r"(输入|结论|状态) (\w+) *: *(\w+)(?:\[(-?\d+)\.\.(-?\d+)\])?(?: 初始 (\S+))?",
                    row.text,
                )
                need(m, "字段格式错误，期望 输入 名称 : 类型")
                mode, key, ty, lo, hi, init = m.groups()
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
                    self.initial[key] = dom.encode(init)
                    declare("后" + key, dom, row)
                    self.outputs["后" + key] = dom
            self.sources = {**self.states, **self.inputs}
            for row in self.rows:
                if "next" in row.source and row.kind not in (
                    "专题",
                    "范围",
                    "意图",
                    "术语",
                    "出处",
                    "依据",
                    "假设",
                ):
                    loc = row.loc
                    from .syntax import uncomment

                    code = " ".join(uncomment(part) for part in row.source.splitlines()).split(
                        '"', 1
                    )[0]
                    for state in re.findall(r"\bnext\s*\(\s*([\w@]+)\s*\)", code):
                        if "@" in state:
                            where = re.match(r"each\s+(\w+)", code)
                            need(where and where[1] in self.enums, "next 中未绑定的成员 " + state)
                            names = [state.replace("@", v) for v in self.enums[where[1]].labels]
                        else:
                            names = [state]
                        need(all(v in self.states for v in names), "next 需要声明过的状态 " + state)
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
                    m = re.fullmatch(r"例子 (\w+) 给 (.+?) 应 (.+)", row.text)
                    need(m, "例子语法错误")
                    key, given, expect = m.groups()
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
                m = re.fullmatch(r"(\w+) (\w+) 据 ([\w,]+) (.+)", row.text)
                need(m, "语句需要编号和依据，或出现未知关键字 " + row.kind)
                mode, key, refs, body = m.groups()
                unique(key, row)
                refs = factrefs(refs)
                if mode == "影响":
                    m = re.fullmatch(r"只改 (\w+) (应能改变|不应改变) (\w+)", body)
                    need(
                        m and m[1] in self.inputs and m[3] in self.outputs,
                        "影响需要一个输入和一个结论",
                    )
                    need(
                        not self.states and not self.choice_name,
                        "跨输入的影响比较限于一次判断，不比较跨步或候选集合",
                    )
                    self.effects.append(
                        dict(id=key, refs=refs, origin=m[1], mode=m[2], target=m[3], line=row.loc)
                    )
                    continue
                if mode == "合规":
                    need(self.choice_name and body.startswith("要求 "), "合规约束必须同时声明候选")
                    self.criteria.append(Check(key, row, refs, expr(body[3:])))
                    continue
                if mode == "适用":
                    m = re.fullmatch(r"仅当 (.+?) 才问 (\w+)", body)
                    need(
                        m
                        and m[2] in self.outputs
                        and m[2] not in self.applicability
                        and m[2] not in {"后" + k for k in self.states},
                        "适用范围必须唯一且只用于普通结论",
                    )
                    self.applicability[m[2]] = Check(key, row, refs, expr(m[1]))
                    continue
                if mode == "分档":
                    m = re.fullmatch(r"以 (\w+) 取 (\w+) *= *(-?\d+(?: *, *-?\d+)*)", body)
                    need(
                        m and m[1] in self.sources and m[2] in self.outputs,
                        "分档必须指定输入表头和已声明结论",
                    )
                    name, out, cells = m.groups()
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
                    self.rules[key] = Rule(key, row, refs, expr("总是"), out, value)
                    continue
                if mode == "撤下":
                    need(ident(body) not in self.amendments, "同一条款被撤下两次")
                    self.amendments[body] = row
                    continue
                if mode in ("规则", "例外", "待定"):
                    parent = ""
                    if mode == "例外":
                        m = re.fullmatch(r"覆盖 (\w+) (.+)", body)
                        need(m, "例外需要明确覆盖哪一条规则")
                        parent, body = m.groups()
                    if mode == "待定":
                        m = re.fullmatch(r"当 (.+?) 问 (\w+) *\| *(.+)", body)
                        need(m, "待定语法错误")
                        cond, out, question = m.groups()
                        result = None
                    else:
                        m = re.fullmatch(r"当 (.+?) 则 (\w+) *= *(?![=])(.+)", body)
                        need(m, "规则需要条件和一个结论")
                        cond, out, value = m.groups()
                        need(out in self.outputs, "未声明结论 " + out)
                        result = expr(value, self.outputs[out].kind)
                        question = ""
                    need(out in self.outputs, "未声明结论 " + out)
                    rule = Rule(key, row, refs, expr(cond), out, result, parent, question)
                    self.rules[key] = rule
                elif mode in ("限定", "保证", "始终", "存在", "可达"):
                    need(body.startswith("要求 "), "缺少“要求”")
                    if mode in ("始终", "可达"):
                        need(self.states, "时序性质需要状态")
                    term = expr(
                        body[3:],
                        BOOL,
                        self.sources
                        if mode == "限定"
                        else self.states
                        if mode in ("始终", "可达")
                        else None,
                    )
                    (self.where if mode == "限定" else self.checks).append(
                        Check(key, row, refs, term)
                    )
                elif mode == "终须":
                    m = re.fullmatch(r"若 (.+?) 最终 (.+)", body)
                    need(self.states and m, "终须要求声明状态、触发条件和最终条件")
                    self.checks.append(
                        Check(
                            key,
                            row,
                            refs,
                            expr(m[2], BOOL, self.states),
                            expr(m[1], BOOL, self.states),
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

    def clause_keys(self):
        """Typed contents for comparing different spellings of the same contract."""
        keys = {k: ("换算", v) for k, v in self.scales.items()}
        for k, r in self.rules.items():
            keys[k] = (r.row.kind, r.refs, r.out, r.cond, r.result, r.question, r.parent)
        for output_name, c in self.applicability.items():
            keys[c.key] = (c.row.kind, c.refs, output_name, c.expr)
        for c in self.where + self.checks + self.criteria:
            keys[c.key] = (c.row.kind, c.refs, c.expr, c.trigger)
        for c in self.cases:
            keys[c.key] = (c.row.kind, c.given, c.expect)
        for e in self.effects:
            keys[e["id"]] = ("影响", e["refs"], e["origin"], e["mode"], e["target"])
        return keys

    def pretty(self, env):
        return {k: self.domains[k].pretty(v) for k, v in env.items() if k in self.domains}

    def inputs_for(self, name):
        if name not in self.outputs:
            return {name}
        return set().union(*(self.inputs_for(x) for x in self.dependencies[name]))

    def expand(self):
        return (
            "\n\n".join(f"# 模块 {k}.req\n" + txt.rstrip() for k, txt in self.files.items()) + "\n"
        )
