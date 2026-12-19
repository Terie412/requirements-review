"""Finite domains, universal checks, and diagnostics. No game-specific predicates."""

from dataclasses import dataclass
from itertools import combinations, product

LIMIT = 60000


def assignments(ds):
    keys = list(ds)
    for v in product(*(d.values() for d in ds.values())):
        yield dict(zip(keys, v, strict=True))


def key(code, ids):
    return code + "/" + "/".join(ids)


def event(s, code, ids, env=None, more=None):
    return dict(
        code=code,
        ids=list(ids),
        input=s.pretty({k: v for k, v in (env or {}).items() if k in s.sources}),
        more=more if more is not None else {},
        location=[
            s.named[k].loc if k in s.named else s.origins[k].loc
            for k in ids
            if k in s.named or k in s.origins
        ],
    )


def insert(bag, issue):
    ident = key(issue["code"], issue["ids"])
    if ident not in bag:
        bag[ident] = dict(issue, count=0)
    bag[ident]["count"] += 1


def accepts(s, env):
    return all(c.expr.calc(env) for c in s.where)


def covers(case, env):
    return all(env[k] == v for k, v in case.given.items())


def available(t, env):
    return t.names <= env.keys()


@dataclass
class Point:
    env: dict
    matches: dict
    issues: list
    known: set
    seen: set
    raw: set
    unresolved: set
    inactive: set


def assess(s, source):
    env = dict(source)
    hits = {}
    issues = []
    known = set()
    seen = set()
    raw = set()
    unresolved = set()
    inactive = set()

    def add(reason, ids, more=None):
        issues.append(event(s, reason, ids, env, more))

    for out in s.order:
        dom = s.outputs[out]
        rules = s.by_output[out]
        if out in s.applicability:
            scope = s.applicability[out]
            if not available(scope.expr, env):
                unresolved.add(out)
                if scope.expr.names & inactive:
                    add("引用不适用项", [scope.key])
                continue
            if not scope.expr.calc(env):
                inactive.add(out)
                known.update(r.key for r in rules)
                continue
        unknown = [r.key for r in rules if not available(r.cond, env)]
        for r in rules:
            if r.cond.names & inactive:
                add("引用不适用项", [r.key])
        valid = [r for r in rules if r.key not in unknown]
        known.update(r.key for r in valid)
        yes = {r.key for r in valid if r.cond.calc(env)}
        raw.update(yes)
        for r in valid:
            if r.parent and r.key in yes and r.parent not in yes and r.parent in known:
                add("例外越界", [r.key, r.parent])
        blocked_parents = {r.key for r in rules if any(ch.key in unknown for ch in r.children)}
        known.difference_update(blocked_parents)
        active = [
            r
            for r in rules
            if r.key in yes
            and r.key not in blocked_parents
            and not any(ch.key in yes for ch in r.children)
        ]
        pending = [r for r in active if r.question]
        active = [r for r in active if not r.question]
        seen.update(r.key for r in active + pending)
        hits[out] = [r.key for r in active]
        for r in pending:
            add("待定与裁定并存" if active else "已注明待定", [r.key], {"ask": r.question})
        if not active:
            if not pending and not unknown:
                add("遗漏", [out])
            unresolved.add(out)
            continue
        results = {}
        for r in active:
            if r.result.names & inactive:
                add("引用不适用项", [r.key])
            if available(r.result, env):
                value = r.result.calc(env)
                results[r.key] = value
                if not dom.lo <= value <= dom.hi:
                    add("数值越界", [r.key], {"field": out, "value": value, "range": [dom.lo, dom.hi]})
        for one, two in combinations(sorted(results), 2):
            a, b = results[one], results[two]
            add(
                "冲突" if a != b else "同值重叠",
                [one, two],
                {"field": out, "values": [dom.pretty(a), dom.pretty(b)]},
            )
        vals = set(results.values())
        if (
            not unknown
            and not pending
            and len(results) == len(active)
            and len(vals) == 1
            and dom.lo <= next(iter(vals)) <= dom.hi
        ):
            env[out] = next(iter(vals))
        else:
            unresolved.add(out)
    for c in s.checks:
        if c.row.kind in ("保证", "始终") and available(c.expr, env) and not c.expr.calc(env):
            add(
                "违反保证" if c.row.kind == "保证" else "违反不变条件",
                [c.key],
                {"values": s.pretty({n: env[n] for n in sorted(c.expr.names)})},
            )
    for c in s.cases:
        if not covers(c, env):
            continue
        for n, v in c.expect.items():
            if n in unresolved:
                add("例子未决", [c.key, n])
            elif env.get(n) != v:
                add(
                    "验收不符",
                    [c.key, n],
                    {
                        "expected": "不适用" if v is None else s.outputs[n].pretty(v),
                        "actual": "不适用" if n in inactive else s.outputs[n].pretty(env[n]),
                    },
                )
    return Point(env, hits, issues, known, seen, raw, unresolved, inactive)


class Summary:
    def __init__(self, s):
        self.s = s
        self.bag = {}
        self.n = 0
        self.ok = 0
        self.raw = set()
        self.seen = set()
        self.unknown = set()
        self.ex = set()
        self.unsure = set()
        self.trigger = set()
        self.examples = set()
        self.used = set()
        self.blocked = set()

    def collect(self, point):
        s = self.s
        self.n += 1
        v = point.env
        if not point.unresolved:
            self.ok += 1
        for item in point.issues:
            insert(self.bag, item)
        self.raw.update(point.raw)
        self.seen.update(point.seen)
        self.unknown.update(s.rules.keys() - point.known)
        self.blocked.update(point.unresolved)
        self.examples.update(c.key for c in s.cases if covers(c, v))
        for c in s.checks:
            if c.row.kind in ("存在", "保证"):
                if not available(c.expr, v):
                    self.unsure.add(c.key)
                else:
                    if c.expr.calc(v):
                        self.ex.add(c.key)
                    if c.expr.op == "implies" and c.expr.args[0].calc(v):
                        self.trigger.add(c.key)

    def done(self):
        s = self.s
        if not self.n:
            insert(self.bag, event(s, "空域", []))
        else:
            for k in s.rules:
                if k in self.unknown or k in self.seen:
                    continue
                insert(self.bag, event(s, "完全被覆盖" if k in self.raw else "条件不可达", [k]))
            for c in s.checks:
                if c.row.kind == "存在" and c.key not in self.ex:
                    insert(
                        self.bag,
                        event(s, "存在性未决" if c.key in self.unsure else "无满足例子", [c.key]),
                    )
                if c.row.kind == "保证":
                    if c.key in self.unsure:
                        insert(self.bag, event(s, "保证未覆盖", [c.key]))
                    elif c.expr.op == "implies" and c.key not in self.trigger:
                        insert(self.bag, event(s, "保证前提不成立", [c.key]))
            for c in s.cases:
                if c.key not in self.examples:
                    insert(self.bag, event(s, "例子超出范围", [c.key]))
        return dict(
            domain=s.size, legal=self.n, resolved=self.ok, issues=self.bag, blocked=sorted(self.blocked)
        )


def exhaustive(s, limit=LIMIT):
    if s.size > limit:
        return dict(domain=s.size, skipped="组合数超过 " + str(limit))
    result = Summary(s)
    for source in assignments(s.sources):
        if accepts(s, source):
            result.collect(assess(s, source))
    return result.done()


def example_tests(s):
    results = []
    for c in s.cases:
        if set(c.given) != set(s.sources):
            results.append(dict(id=c.key, skip="输入只写了部分字段，需要求解器或穷举"))
            continue
        if not accepts(s, c.given):
            results.append(dict(id=c.key, ok=False, codes=["例子超出范围"]))
            continue
        p = assess(s, c.given)
        results.append(
            dict(
                id=c.key,
                ok=all(k not in p.unresolved and p.env.get(k) == v for k, v in c.expect.items()),
                input=s.pretty(c.given),
                expected={
                    k: ("不适用" if v is None else s.outputs[k].pretty(v)) for k, v in c.expect.items()
                },
                got={
                    k: ("不适用" if k in p.inactive else s.outputs[k].pretty(p.env.get(k)))
                    for k in c.expect
                },
                codes=[x["code"] for x in p.issues if x["ids"] and x["ids"][0] == c.key],
            )
        )
    return results
