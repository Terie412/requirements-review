"""Distinguish observed answers, exercised decisions, legal boundaries and real state edges."""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass

import z3 as z

from .finite import accepts, assess
from .logic import Logic, Unknown
from .observations import read_records
from .packet import topics
from .questions import set_expr
from .reach import Reachable
from .review import textmap
from .terms import BOOL, Invalid, Term, need

YES = Term("val", BOOL, value=True)
COUNTS = ("fields", "successors", "boolean", "conditions", "boundaries", "tiers", "transitions")


def both(x, y):
    return y if x == YES else Term("and", BOOL, (x, y))


def neg(x):
    return Term("not", BOOL, (x,))


def literal(value, kind):
    return Term("val", kind, value=value)


@dataclass
class Goal:
    category: str
    field: str
    name: str
    test: Term = YES
    rule: str = ""
    inactive: bool = False
    # For an integer threshold, use the closest feasible value on either side.
    boundary: tuple = ()


def objectives(s, include):
    for k, d in s.outputs.items():
        if not include and s.origins[k].module != s.name:
            continue
        yield Goal("successors" if s.origins[k].kind == "状态" else "fields", k, k)
        if d.kind == BOOL and s.origins[k].kind != "状态":
            var = Term("var", BOOL, value=k)
            for v in (True, False):
                yield Goal("boolean", k, d.pretty(v), var if v else neg(var))

    for k, clause in s.applicability.items():
        if include or clause.row.module == s.name:
            yield Goal("conditions", k, "适用", clause.expr, clause.key)
            yield Goal("conditions", k, "不适用", neg(clause.expr), clause.key, True)

    for rule in s.rules.values():
        if rule.question or (not include and rule.row.module != s.name):
            continue
        k, code = rule.out, rule.key
        active = rule.cond
        for child in rule.children:
            active = both(active, neg(child.cond))
        if rule.row.kind == "分档":
            key = rule.row.text.split(" 以 ")[1].split()[0]
            domain = s.sources[key]
            for level in domain.values():
                cond = Term(
                    "eq", BOOL, (Term("var", domain.kind, value=key), literal(level, domain.kind))
                )
                yield Goal("tiers", k, f"{key}={level}", both(active, cond), code)
            continue

        def walk(t, guard, path, take=False, k=k, code=code):
            op = t.op
            if take and t.kind == BOOL and op != "val":
                for v, txt in ((t, "是"), (neg(t), "否")):
                    yield Goal("conditions", k, path + "=" + txt, both(guard, v), code)
            if op in ("lt", "le", "gt", "ge", "eq", "ne"):
                for x, y in (t.args, t.args[::-1]):
                    if (
                        x.op != "var"
                        or x.value not in s.sources
                        or not s.sources[x.value].numeric()
                    ):
                        continue
                    if y.op == "val":
                        n = y.value
                    elif y.op == "neg" and y.args[0].op == "val":
                        n = -y.args[0].value
                    else:
                        continue
                    for side, symbol in ((0, "="), (-1, "<"), (1, ">")):
                        yield Goal(
                            "boundaries",
                            k,
                            f"{path} · {x.value}{symbol}{n}",
                            guard,
                            code,
                            boundary=(x.value, n, side),
                        )
            if op == "if":
                cond, a, b = t.args
                yield from walk(cond, guard, path + "/如果", True)
                yield from walk(a, both(guard, cond), path + "/成立")
                yield from walk(b, both(guard, neg(cond)), path + "/否则")
            elif op in ("and", "or"):
                # Term.calc short-circuits. An unevaluated operand is not evidence.
                for i, arg in enumerate(t.args, 1):
                    yield from walk(arg, guard, path + f"/第{i}项", True)
                    guard = both(guard, arg if op == "and" else neg(arg))
            elif op == "implies":
                a, b = t.args
                yield from walk(a, guard, path + "/前提", True)
                yield from walk(b, both(guard, a), path + "/结果", True)
            else:
                for i, arg in enumerate(t.args, 1):
                    yield from walk(arg, guard, path + f"/{i}")

        yield from walk(rule.cond, YES, "当", True)
        yield from walk(rule.result, active, "则", rule.result.op not in ("if", "var", "val"))


def matches(expr, field, inactive, env, na):
    return (
        (field in na if inactive else field in env) and expr.names <= env.keys() and expr.calc(env)
    )


def nearest(q, field, guard, n, side):
    if side == 0:
        return n
    d = q.spec.sources[field]
    var = q.inputs[field]
    lo, hi = (max(d.lo, n + 1), d.hi) if side == 1 else (-min(d.hi, n - 1), -d.lo)
    if lo > hi or not q.query(z.And(guard, side * var >= lo)):
        return None
    while lo < hi:
        mid = (lo + hi) // 2
        if q.query(z.And(guard, side * var >= lo, side * var <= mid)):
            hi = mid
        else:
            lo = mid + 1
    return side * lo


class Evidence:
    def __init__(self, s, records, grids=None):
        self.s = s
        self.q = None
        self.events = []
        self.graph = None
        self.samples = []
        self.invalid = []
        self.partial = []
        self.observed_edges = set()
        self.excluded = []
        if s.states:

            def observe(env, p, nxt):
                self.events.append((p.env, p.inactive))

            self.graph = Reachable(s, observe)
        else:
            self.q = Logic(s)
            for field, (step, offset) in (grids or {}).items():
                self.q.solver.add(self.q.inputs[field] % step == offset)
            need(self.q.query(True), "限定或指定采样网格无解，请核对范围")
        if records is not None:
            for r in records:
                self.add(r.label, r.given, r.matched, r.point)
        else:
            for c in s.cases:
                if c.given.keys() != s.sources.keys():
                    self.partial_case(c)
                elif not accepts(s, c.given):
                    self.invalid.append(c.key)
                else:
                    p = assess(s, c.given)
                    ok = {
                        k: v
                        for k, v in c.expect.items()
                        if k not in p.unresolved and p.env.get(k) == v
                    }
                    if len(ok) != len(c.expect):
                        self.invalid.append(c.key)
                    self.add(c.key, c.given, ok, p)

    def add(self, label, env, values, point):
        if self.graph:
            src = self.graph.state(env)
            if src not in self.graph.parents:
                self.excluded.append(label)
                return
            posts = ["后" + k for k in self.s.states]
            if all(k in values for k in posts):
                self.observed_edges.add((src, tuple(values[k] for k in posts)))
        self.samples.append((label, set(values), point.env, point.inactive))

    def partial_case(self, c):
        # An omitted field is not a sample at every possible value. Count only
        # goals forced by every legal completion of the case, with a correct answer.
        if self.graph:
            possible = [
                (e, na) for e, na in self.events if all(e[k] == v for k, v in c.given.items())
            ]
            if not self.graph.complete:
                self.excluded.append(c.key)
                return
            if not possible:
                self.excluded.append(c.key)
                return
            valid = {
                k
                for k, v in c.expect.items()
                if all((k in na if v is None else e.get(k) == v) for e, na in possible)
            }
            self.partial.append((c.key, valid, possible))
        else:
            q = self.q
            fixture = set_expr(q, c.given)
            if not q.query(fixture):
                self.invalid.append(c.key)
                return
            valid = set()
            for k, v in c.expect.items():
                answer = q.inactive[k] if v is None else z.And(q.valid[k], q.env[k] == v)
                if not q.query(z.And(fixture, z.Not(answer))):
                    valid.add(k)
            self.partial.append((c.key, valid, fixture))
        if len(valid) != len(c.expect):
            self.invalid.append(c.key)

    def evaluate(self, goal):
        k = goal.field
        test = goal.test
        row = dict(
            category=goal.category,
            field=k,
            name=goal.name,
            rule=goal.rule,
            location=(self.s.named[goal.rule] if goal.rule else self.s.origins[k]).loc,
        )

        def outcome(state, **extra):
            return dict(**row, status=state, **extra)

        q = self.q

        def where():
            return z.And(
                q.inactive[k] if goal.inactive else q.valid[k], q.known(test), test.encode(q.env, z)
            )

        def hit(env, na):
            return matches(test, k, goal.inactive, env, na)

        if goal.boundary:
            key, n, side = goal.boundary
            if q:
                value = nearest(q, key, where(), n, side)
            else:
                if side and not self.graph.complete:
                    return outcome("unknown", reason=self.graph.reason)
                if side:
                    choices = (
                        env[key] * side
                        for env, na in self.events
                        if env[key] * side > n * side and hit(env, na)
                    )
                    closest = min(choices, default=None)
                    value = closest * side if closest is not None else None
                else:
                    value = n
            if value is None:
                return outcome("infeasible")
            d = self.s.sources[key]
            test = both(
                test, Term("eq", BOOL, (Term("var", d.kind, value=key), literal(value, d.kind)))
            )
            row.update(inputField=key, threshold=n, side=side, value=value)
        for label, keys, env, na in self.samples:
            if k in keys and hit(env, na):
                return outcome("covered", sample=label)
        for label, keys, fixture in self.partial:
            if k in keys and (
                not q.query(z.And(fixture, z.Not(where())))
                if q
                else all(hit(e, na) for e, na in fixture)
            ):
                return outcome("covered", sample=label)
        if q:
            raw = q.query(where(), True)
            if raw is None:
                return outcome("infeasible")
            point = assess(self.s, raw)
            env, na = point.env, point.inactive
            need(hit(env, na), "覆盖反例不能重放 " + k)
            extra = {}
        else:
            possible = next(((e, na) for e, na in self.events if hit(e, na)), None)
            if possible is None:
                return (
                    outcome("infeasible")
                    if self.graph.complete
                    else outcome("unknown", reason=self.graph.reason)
                )
            env, na = possible
            raw = {key: env[key] for key in self.s.sources}
            extra = dict(path=self.graph.path(raw))
        return outcome(
            "missing",
            input=self.s.pretty(raw),
            result="不适用" if k in na else self.s.outputs[k].pretty(env[k]),
            **extra,
        )

    def transitions(self):
        if not self.graph:
            return None
        g = self.graph
        missing = g.edges.keys() - self.observed_edges
        examples = []
        for src, dst in sorted(missing)[:5]:
            env = {**g.unpack(src), **g.edges[(src, dst)]}
            examples.append(
                dict(input=self.s.pretty(env), path=g.path(env), after=self.s.pretty(g.unpack(dst)))
            )
        return dict(
            covered=len(g.edges.keys() & self.observed_edges),
            feasible=len(g.edges),
            complete=g.complete,
            reason=g.reason,
            reachable=len(g.parents),
            missing=examples,
        )


def counts(rows, transitions=None):
    result = {}
    for k in COUNTS:
        c = Counter(r["status"] for r in rows if r["category"] == k)
        result[k] = dict(
            covered=c["covered"],
            feasible=c["covered"] + c["missing"],
            infeasible=c["infeasible"],
            unknown=c["unknown"],
        )
    if transitions:
        result["transitions"].update(
            covered=transitions["covered"],
            feasible=transitions["feasible"],
            unknown=int(not transitions["complete"]),
        )
    return result


def boolean_fields(rows):
    pairs = {}
    for row in rows:
        if row["category"] == "boolean":
            pairs.setdefault(row["field"], {})[row["name"]] = row["status"]
    result = {name: [] for name in ("both", "oneSided", "neither", "limited", "unknown")}
    for field, values in pairs.items():
        if "unknown" in values.values():
            result["unknown"].append(field)
        elif "infeasible" in values.values():
            result["limited"].append(field)
        else:
            missing = [k for k, v in values.items() if v == "missing"]
            if len(missing) == 1:
                result["oneSided"].append(dict(field=field, missing=missing[0]))
            else:
                result["neither" if missing else "both"].append(field)
    return result


def cover_topic(s, records, include, grids=None):
    need(not s.choice_name and not s.choices, "先固定待选解释或单独检查合规候选集合")
    evidence = Evidence(s, records, grids)
    rows = []
    for goal in objectives(s, include):
        try:
            rows.append(evidence.evaluate(goal))
        except Unknown as exc:
            rows.append(
                dict(
                    category=goal.category,
                    field=goal.field,
                    rule=goal.rule,
                    name=goal.name,
                    status="unknown",
                    reason=str(exc),
                )
            )
    edges = evidence.transitions()
    unresolved = []
    fields = {g["field"] for g in rows if g["category"] in ("fields", "successors")}
    for k in sorted(fields):
        if evidence.q:
            if evidence.q.query(z.Not(evidence.q.known_or_na(k))):
                unresolved.append(k)
        elif any(k not in env and k not in na for env, na in evidence.events):
            unresolved.append(k)
    return dict(
        id=s.name,
        title=s.title,
        summary=counts(rows, edges),
        booleanFields=boolean_fields(rows),
        goals=rows,
        transitions=edges,
        unresolved=unresolved,
        invalidExamples=evidence.invalid,
        excluded=evidence.excluded,
        assumptions=[k for k, v in s.facts.items() if v.kind == "假设"],
    )


def sampling_view(specs, logs, imports, grids):
    need(logs is not None and len(specs) == 1, "--grid 需要单专题观测；规格例子不代表实测")
    s = next(iter(specs.values()))
    need(not s.states and not s.choices and not s.choice_name, "网格视图限确定的单步规格")
    constraints = {}
    for raw in grids:
        match = re.fullmatch(r"(\w+)=([0-9]{1,18})(?:@([0-9]{1,18}))?", raw)
        need(match, "--grid 应为 输入名=步长 或 输入名=步长@余数")
        field, step, offset = match[1], int(match[2]), int(match[3] or 0)
        need(
            field in s.inputs and s.inputs[field].numeric() and field not in constraints,
            "网格需绑定不重复的数值输入",
        )
        need(0 <= offset < step, "网格需满足 0 ≤ 余数 < 步长")
        constraints[field] = (step, offset)
    kept, excluded = [], []
    for row in logs.get(s.name, []):
        if all(row.given[k] % d == n for k, (d, n) in constraints.items()):
            kept.append(row)
        else:
            excluded.append(row.label)
    try:
        topic = cover_topic(s, kept, imports, constraints)
    except (Invalid, Unknown) as err:
        return dict(error=str(err), grids=grids, complete=False, excluded=excluded)
    return dict(
        grids=grids,
        records=len(kept),
        excluded=excluded,
        summary=topic["summary"],
        topic=topic,
        complete=not any(row["unknown"] for row in topic["summary"].values()),
        scope="另按所给网格计算最近可测边界。网格外的记录只在原始视图保留。",
    )


def coverage(file, *, observations=None, imports=False, grids=()):
    specs = topics(file)
    logs, errors = (
        read_records(specs, observations, require_measured=True)
        if observations is not None
        else (None, [])
    )
    results = []
    totals = {k: Counter(covered=0, feasible=0, infeasible=0, unknown=0) for k in COUNTS}
    incomplete = False
    mismatch = any(not d["unknown"] for d in errors)
    attention = False
    for name, s in specs.items():
        records = logs.get(name, []) if logs is not None else None
        try:
            x = cover_topic(s, records, imports)
        except (Invalid, Unknown) as exc:
            incomplete = True
            results.append(dict(id=name, error=str(exc)))
            continue
        if records is not None:
            x["records"] = len(records)
            x["distinctInputs"] = len({tuple(r.given.items()) for r in records})
        results.append(x)
        attention |= bool(x["unresolved"] or x["excluded"] or x["invalidExamples"])
        for k, n in x["summary"].items():
            totals[k].update(n)
            attention |= n["feasible"] > n["covered"]
            incomplete |= bool(n["unknown"])
    status = (
        "有反例"
        if mismatch
        else "检查未完成"
        if incomplete
        else "有待确认项"
        if attention or errors
        else "范围内未见违反"
    )
    result = dict(
        status=status,
        complete=not incomplete,
        source="observations" if logs is not None else "examples",
        includeImports=imports,
        summary=totals,
        booleanFields={
            k: sum(len(x["booleanFields"][k]) for x in results if "booleanFields" in x)
            for k in ("both", "oneSided", "neither", "limited", "unknown")
        },
        topics=results,
        differences=errors,
        scope="只统计答案匹配的证据。判断与条件按两面分别计数，迁移按前态和后态去重。未证明事件在真实系统发生或多条观测连续。",
    )
    if logs is not None:
        samples = [(t, tuple(r.given.items()), r) for t, records in logs.items() for r in records]
        result["observations"] = dict(
            records=len(samples),
            distinctInputs=len({(t, v) for t, v, _ in samples}),
            comparisons=sum(len(r.measured) for _, _, r in samples),
            uniqueComparisons=len({(t, v, k) for t, v, r in samples for k in r.measured}),
            mismatches=sum(not x["unknown"] for x in errors),
            unresolved=sum(x["unknown"] for x in errors),
        )
    if grids:
        view = sampling_view(specs, logs, imports, grids)
        result["sampling"] = view
        if not view["complete"]:
            result["complete"] = False
            if result["status"] != "有反例":
                result["status"] = "检查未完成"
        elif result["status"] == "范围内未见违反" and (
            view["excluded"] or any(c["covered"] < c["feasible"] for c in view["summary"].values())
        ):
            result["status"] = "有待确认项"
    return result


def coverage_text(result):
    lines = [
        ("观测记录" if result["source"] == "observations" else "规格中的验收例")
        + "　"
        + result["status"],
        result["scope"],
    ]
    if "observations" in result:
        o = result["observations"]
        lines.append(
            f"{o['records']} 条，去重 {o['distinctInputs']} 组输入。{o['comparisons']} 次比较，"
            f"不同输入与字段组合 {o['uniqueComparisons']}，不符 {o['mismatches']}，未决 {o['unresolved']}。"
        )
    for k, label in zip(
        COUNTS,
        ("结论字段", "后继字段", "判断两面", "条件两面", "比较边界", "分档", "状态迁移"),
        strict=True,
    ):
        x = result["summary"][k]
        if sum(x.values()):
            lines.append(
                f"{label}　{x['covered']} / {x['feasible']}　无可用结果 {x['infeasible']}，未完成 {x['unknown']}"
            )
    b = result["booleanFields"]
    if sum(b.values()):
        lines.append(
            f"按判断字段统计　两面都查过 {b['both']}，只查过一面 {b['oneSided']}，"
            f"两面都缺 {b['neither']}，不具备两种可行结果 {b['limited']}，未完成 {b['unknown']}。"
        )
    for d in result["differences"][:10]:
        lines.append(
            f"第{d['row']}条 {d['topic']} {d['field']}　规格 {d['expected']}　观测 {d['measured']}"
        )
    for x in result["topics"]:
        if "error" in x:
            lines.append(f"{x['id']}　未完成　{x['error']}")
            continue
        missing = [r for r in x["goals"] if r["status"] in ("missing", "unknown")]
        transitions = x["transitions"]
        if x["unresolved"] or x["invalidExamples"] or x["excluded"]:
            lines.append(
                f"{x['id']}　未决字段 {x['unresolved']}　有问题的例子 {x['invalidExamples']}　"
                f"前态不可达或未验证的样本 {x['excluded']}"
            )
        if missing:
            lines.append(f"{x['id']}　缺少或未查完 {len(missing)} 项")
        # Lead with a boundary witness, but keep one of each missing kind visible.
        groups = {
            kind: [m for m in missing if m["category"] == kind]
            for kind in ("boundaries", "tiers", "boolean", "conditions", "fields", "successors")
        }
        examples = [group[0] for group in groups.values() if group]
        for gap in missing:
            if len(examples) >= 5:
                break
            if gap not in examples:
                examples.append(gap)
        if len(missing) > len(examples):
            lines.append(
                f"  先列 {len(examples)} 项，其余 {len(missing) - len(examples)} 项见 --json。"
            )
        for m in examples:
            title = m["field"] if m["name"] == m["field"] else m["field"] + " " + m["name"]
            lines.append(
                f"  {m['rule']} {title}　"
                + (textmap(m["input"]) + " → " + str(m["result"]) if "input" in m else m["reason"])
            )
            if m.get("path"):
                lines.append("    从初态　" + " → ".join(map(textmap, m["path"])))
        if transitions:
            if transitions["reason"]:
                lines.append(x["id"] + "　" + transitions["reason"])
            for m in transitions["missing"][:1]:
                lines.append(
                    x["id"]
                    + "　未覆盖迁移　"
                    + " → ".join(map(textmap, m["path"]))
                    + " → "
                    + textmap(m["after"])
                )
    if "sampling" in result:
        view = result["sampling"]
        if "error" in view:
            lines.append("采样视图未完成　" + view["error"])
        else:
            b = view["summary"]["boundaries"]
            lines.append(
                f"另按采样网格 {view['grids']}　比较边界 {b['covered']} / {b['feasible']}，网格外记录 {len(view['excluded'])}。原始覆盖保留。"
            )
    lines.append("使用 --json 查看每个目标、覆盖证据或可复核的输入。")
    return "\n".join(lines)
