"""SMT encoding of partial, typed decisions. An unspecified output is never a hidden zero."""

import re
from itertools import combinations

import z3 as z

from .finite import accepts, assess, event, key
from .terms import BOOL, need


class Unknown(RuntimeError):
    pass


def AND(xs):
    return z.And(*list(xs))


def OR(xs):
    return z.Or(*list(xs))


def bound(d, v):
    return z.BoolVal(True) if d.kind == BOOL else z.And(v >= d.lo, v <= d.hi)


def integer(v):
    return z.If(v, 1, 0) if z.is_bool(v) else v


def sat(sol):
    result = sol.check()
    if result == z.unknown:
        raise Unknown("求解未决定 " + sol.reason_unknown())
    return result == z.sat


class Logic:
    def __init__(self, s):
        self.spec = s
        self.queries = 0
        self.defs = {}
        self.clauses = []
        self.valid = {}
        self.inactive = {}
        self.inputs = {k: z.Bool(k) if d.kind == BOOL else z.Int(k) for k, d in s.sources.items()}
        self.env = dict(self.inputs)
        self.bounds = AND(bound(dom, self.inputs[k]) for k, dom in s.sources.items())
        self.restrict = {c.key: c.expr.encode(self.inputs, z) for c in s.where}
        self.legal = z.And(self.bounds, AND(self.restrict.values()))
        self.solver = z.Solver()
        self.solver.set(timeout=6000)
        self.solver.add(self.legal)
        self.watch = {}
        for out in s.order:
            self.output(out)

    def known(self, term):
        return AND(self.valid[k] for k in sorted(term.names) if k in self.spec.outputs)

    def absent(self, t):
        return OR(self.inactive[k] for k in sorted(t.names) if k in self.inactive)

    def known_or_na(self, k):
        return z.Or(self.valid[k], self.inactive[k])

    def output(self, out):
        domain = self.spec.outputs[out]
        rows = self.spec.by_output[out]
        applicable = z.BoolVal(True)
        self.inactive[out] = z.BoolVal(False)
        if out in self.spec.applicability:
            scope = self.spec.applicability[out]
            cond = scope.expr.encode(self.env, z)
            self.check("引用不适用项", [scope.key], self.absent(scope.expr))
            applicable = z.And(self.known(scope.expr), cond)
            self.inactive[out] = z.And(self.known(scope.expr), z.Not(cond))
        possible = {r.key: z.And(applicable, r.cond.encode(self.env, z)) for r in rows}
        available = {
            r.key: z.Or(self.inactive[out], z.And(applicable, self.known(r.cond))) for r in rows
        }
        ready = z.And(applicable, AND(available.values()))
        selected = {
            r.key: z.And(possible[r.key], z.Not(OR(possible[child.key] for child in r.children)))
            for r in rows
        }
        closed = [r for r in rows if not r.question]
        pending = [r for r in rows if r.question]
        observable = {
            r.key: z.And(available[r.key], AND(available[child.key] for child in r.children))
            for r in rows
        }
        certain = {r.key: z.And(observable[r.key], selected[r.key]) for r in rows}
        anyrule = OR(certain[r.key] for r in closed)
        asked = OR(certain[r.key] for r in pending)
        self.check("遗漏", [out], z.And(ready, z.Not(anyrule), z.Not(asked)))
        values = {}
        active = {}
        order = []
        for r in rows:
            if r.parent:
                self.check(
                    "例外越界",
                    [r.key, r.parent],
                    z.And(
                        available[r.key],
                        available[r.parent],
                        possible[r.key],
                        z.Not(possible[r.parent]),
                    ),
                )
            mask = certain[r.key]
            self.watch[r.key] = (observable[r.key], possible[r.key], mask)
            self.check(
                "引用不适用项",
                [r.key],
                z.Or(
                    z.And(applicable, self.absent(r.cond)),
                    z.And(mask, self.absent(r.result)) if r.result else False,
                ),
            )
            if r.question:
                self.check("待定与裁定并存", [r.key], z.And(mask, anyrule))
                self.check("已注明待定", [r.key], z.And(mask, z.Not(anyrule)))
                continue
            v = r.result.encode(self.env, z)
            values[r.key] = v
            active[r.key] = z.And(mask, self.known(r.result))
            invalid = z.And(active[r.key], z.Not(bound(domain, v)))
            self.check("数值越界", [r.key], invalid)
            order.append(z.Implies(selected[r.key], z.And(self.known(r.result), bound(domain, v))))
        for a, b in combinations(sorted(values), 2):
            overlap = z.And(active[a], active[b])
            same = values[a] == values[b]
            self.check("冲突", [a, b], z.And(overlap, z.Not(same)))
            self.check("同值重叠", [a, b], z.And(overlap, same))
            order.append(z.Implies(overlap, same))
        # The ITE is only usable if all selected rules agree. Ordering cannot resolve a conflict.
        value = z.BoolVal(False) if domain.kind == BOOL else z.IntVal(0)
        for r in closed:
            value = z.If(selected[r.key], values[r.key], value)
        self.env[out] = value
        self.valid[out] = z.And(ready, anyrule, z.Not(asked), AND(order))

    def check(self, kind, ids, expr):
        self.clauses.append((kind, ids, expr))

    def query(self, expr, need_point=False, extra_variables=None):
        solver = self.solver
        solver.push()
        self.queries += 1
        try:
            solver.add(expr)
            if not sat(solver):
                return None if need_point else False
            if not need_point:
                return True
            chosen = {}
            variables = [(k, d, self.inputs[k]) for k, d in self.spec.sources.items()]
            if extra_variables:
                variables.extend(extra_variables)
            for k, d, var in variables:
                x = integer(var)
                lo = d.lo
                hi = d.hi
                while lo < hi:
                    middle = (lo + hi) // 2
                    solver.push()
                    solver.add(x <= middle)
                    self.queries += 1
                    try:
                        possible = sat(solver)
                    finally:
                        solver.pop()
                    if possible:
                        hi = middle
                    else:
                        lo = middle + 1
                solver.add(x == lo)
                chosen[k] = bool(lo) if d.kind == BOOL else lo
            return chosen
        finally:
            solver.pop()

    def core(self):
        # Deletion-minimal set of conflicting premises (not necessarily smallest cardinality).
        kept = list(self.restrict)
        for ident in kept.copy():
            sol = z.Solver()
            sol.set(timeout=6000)
            sol.add(self.bounds)
            sol.add([self.restrict[k] for k in kept if k != ident])
            self.queries += 1
            if not sat(sol):
                kept.remove(ident)
        return kept

    def inspect(self):
        s = self.spec
        bag = {}

        def note(code, ids, extra=None):
            bag[key(code, ids)] = event(s, code, ids, more=extra)

        if not self.query(z.BoolVal(True)):
            note("空域", [], dict(core=self.core()))
            return dict(queries=self.queries, issues=bag)
        tests = self.clauses[:]
        for k, (avail, possible, selected) in self.watch.items():
            if self.query(z.Not(avail)):
                continue
            if not self.query(possible):
                note("条件不可达", [k])
            elif not self.query(selected):
                note("完全被覆盖", [k])
        for c in s.checks:
            code = c.row.kind
            if code not in ("存在", "保证", "始终"):
                continue
            t = c.expr.encode(self.env, z)
            defined = self.known(c.expr)
            if code == "存在":
                if not self.query(z.And(defined, t)):
                    note("存在性未决" if self.query(z.Not(defined)) else "无满足例子", [c.key])
            else:
                if code == "保证" and self.query(z.Not(defined)):
                    note("保证未覆盖", [c.key])
                elif (
                    code == "保证"
                    and c.expr.op == "implies"
                    and not self.query(c.expr.args[0].encode(self.env, z))
                ):
                    note("保证前提不成立", [c.key])
                tests.append(
                    (
                        "违反保证" if code == "保证" else "违反不变条件",
                        [c.key],
                        z.And(defined, z.Not(t)),
                    )
                )
        for c in s.cases:
            fixture = AND(self.inputs[k] == v for k, v in c.given.items())
            if not self.query(fixture):
                note("例子超出范围", [c.key])
                continue
            for k, v in c.expect.items():
                tests.append(("例子未决", [c.key, k], z.And(fixture, z.Not(self.known_or_na(k)))))
                failure = (
                    self.valid[k]
                    if v is None
                    else z.Or(self.inactive[k], z.And(self.valid[k], self.env[k] != v))
                )
                tests.append(("验收不符", [c.key, k], z.And(fixture, failure)))
        for reason, ids, w in tests:
            point = self.query(w, True)
            if point is None:
                continue
            need(accepts(s, point), "求解器给出非法输入")
            witness = next(
                (x for x in assess(s, point).issues if x["code"] == reason and x["ids"] == ids),
                None,
            )
            if witness is None:
                raise AssertionError(f"反例无法用独立整数计算复现 {s.name} {reason} {ids} {point}")
            bag[key(reason, ids)] = witness
        return dict(queries=self.queries, issues=bag)


def compare(before, after):
    need(
        not before.choice_name and not after.choice_name,
        "候选契约需要比较允许的整个集合，请使用关系核对",
    )
    need(
        before.states == after.states and before.sources == after.sources,
        "比较需要同名同域的外部输入和状态。结构改变需先给出映射。",
    )
    need(not before.states or before.initial == after.initial, "初始状态不同，请分别检查可达性")
    a = Logic(before)
    b = Logic(after)
    need(a.query(True) and b.query(True), "空域上不能比较")

    def delta(predicate):
        point = a.query(z.And(b.legal, predicate), True)
        if point is None:
            return None
        return before.pretty(point)

    def lines(spec):
        return {
            **{k: r.row.text for k, r in spec.rules.items()},
            **{r.key: r.row.text for r in spec.applicability.values()},
            **{k: spec.named[k].text for k in spec.scales},
        }

    oldrows = lines(before)
    newrows = lines(after)
    old_keys, new_keys = before.clause_keys(), after.clause_keys()

    def revised(old, new, k):
        if k not in old or k not in new:
            return True
        if old[k] == new[k]:
            return False
        if bool(before.named[k].source) == bool(after.named[k].source):
            return True
        return old_keys[k] != new_keys[k]

    changed = sorted(k for k in set(oldrows) | set(newrows) if revised(oldrows, newrows, k))
    fields = {s.rules[k].out for s in (before, after) for k in changed if k in s.rules}
    for s in (before, after):
        fields.update(k for k, c in s.applicability.items() if c.key in changed)
        for k in set(changed).intersection(s.scales):
            fields.update(
                r.out for r in s.rules.values() if re.search(r"\b" + k + r" *\(", r.row.text)
            )
            fields.update(
                f for f, c in s.applicability.items() if re.search(r"\b" + k + r" *\(", c.row.text)
            )
    graph = {k: [k] for k in fields}
    while True:
        size = len(graph)
        for s in (before, after):
            for out in s.order:
                for field in sorted(s.dependencies[out]):
                    if field in graph and out not in graph:
                        graph[out] = graph[field] + [out]
        if size == len(graph):
            break
    report = []
    for f in sorted(set(before.outputs) | set(after.outputs)):
        if (
            f not in before.outputs
            or f not in after.outputs
            or before.outputs[f] != after.outputs[f]
        ):
            report.append(dict(field=f, status="结构变更"))
            continue
        left = a.valid[f]
        right = b.valid[f]
        test = z.Or(
            z.And(left, right, a.env[f] != b.env[f]),
            z.And(left, b.inactive[f]),
            z.And(right, a.inactive[f]),
        )
        x = a.query(z.And(b.legal, test), True)
        gap = delta(z.Xor(a.known_or_na(f), b.known_or_na(f)))
        undecided = delta(z.Not(z.And(a.known_or_na(f), b.known_or_na(f))))
        row = dict(
            field=f,
            path=graph.get(f, []),
            gap=gap,
            undecided=undecided,
            status="有差异"
            if x is not None
            else "仍有未决"
            if undecided is not None
            else "同域等价",
        )
        if x is not None:
            prev = assess(before, x)
            post = assess(after, x)
            need(prev.env.get(f) != post.env.get(f), "差异无法重放")
            row.update(
                input=before.pretty(x),
                before="不适用" if f in prev.inactive else before.outputs[f].pretty(prev.env[f]),
                after="不适用" if f in post.inactive else after.outputs[f].pretty(post.env[f]),
                oldRules=prev.matches.get(f, []),
                newRules=post.matches.get(f, []),
            )
        report.append(row)
    less = a.query(z.Not(b.legal), True)
    more = b.query(z.Not(a.legal), True)
    need(a.query(b.legal), "两版限定没有共同输入，不能判定等价")

    def contracts(s):
        return {
            **{c.key: c.row.text for c in s.where + s.checks + s.cases},
            **{c["id"]: s.named[c["id"]].text for c in s.effects},
        }

    ac = contracts(before)
    bc = contracts(after)
    return dict(
        old=before.name,
        new=after.name,
        changes=changed,
        results=report,
        queries=a.queries + b.queries,
        obligations=sorted(k for k in set(ac) | set(bc) if revised(ac, bc, k)),
        excluded=before.pretty(less) if less is not None else None,
        extra=after.pretty(more) if more is not None else None,
    )
