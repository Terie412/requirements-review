"""Black-box generation on finite input types, with no access to reference code or expected defect sites."""

from __future__ import annotations

import random
from itertools import product
from math import prod

from hypothesis import HealthCheck, Phase, find, settings
from hypothesis import strategies as st
from hypothesis.errors import NoSuchExample, Unsatisfiable

from .finite import accepts, assess, event, insert
from .terms import BOOL, need
from .timecheck import invariant_errors, successor


def candidates(s):
    # A deterministic source-independent partition: endpoints, equality neighborhoods, and a midpoint.
    near = {k: {d.lo, d.hi, (d.lo + d.hi) // 2} for k, d in s.sources.items()}
    for k, d in s.sources.items():
        if d.labels or d.kind == BOOL:
            near[k] = set(d.values())
        else:
            near[k].update(x for x in [0, 1, d.lo + 1, d.hi - 1] if d.lo <= x <= d.hi)

    def walk(expr):
        if expr.op in ("le", "lt", "ge", "gt", "eq", "ne"):
            for x, y in (expr.args, expr.args[::-1]):
                if (
                    y.op == "val"
                    and x.op == "var"
                    and x.value in s.sources
                    and s.sources[x.value].numeric()
                ):
                    d = s.sources[x.value]
                    near[x.value].update(
                        v for v in (y.value - 1, y.value, y.value + 1) if d.lo <= v <= d.hi
                    )
        for child in expr.args:
            walk(child)

    for r in s.rules.values():
        walk(r.cond)
        if r.result:
            walk(r.result)
    for c in s.where + s.checks:
        walk(c.expr)
    return {k: sorted(d) for k, d in near.items()}


def detected(p):
    return [
        item
        for item in p.issues
        if item["code"]
        not in ("条件不可达", "完全被覆盖", "同值重叠", "已注明待定", "例子未决", "验收不符")
    ]


def branch_samples(s, budget=80, seed=27):
    if s.states:
        return dict(skipped="静态边界检查不替代路径可达性")
    near = candidates(s)
    total = prod(map(len, near.values()))
    rng = random.Random(seed)
    points = []
    seen = set()

    def add(pt):
        k = tuple(pt.values())
        if k not in seen:
            points.append(pt)
            seen.add(k)

    if total <= budget:
        for x in product(*near.values()):
            add(dict(zip(near, x, strict=True)))
    else:
        # At least one independent boundary per field, then combine values without lexicographic bias.
        start = {k: values[0] for k, values in near.items()}
        add(start)
        for k, values in near.items():
            for v in values:
                add({**start, k: v})
        for _ in range(budget * 6):
            if len(points) >= budget:
                break
            add({k: rng.choice(pool) for k, pool in near.items()})
    issues = {}
    legal = 0
    for pt in points[:budget]:
        if accepts(s, pt):
            legal += 1
            for d in detected(assess(s, pt)):
                insert(issues, d)
    return dict(
        proposed=min(len(points), budget), accepted=legal, budget=budget, pool=total, issues=issues
    )


def arbitrary(s):
    def domain(d):
        if d.kind == BOOL:
            return st.booleans()
        return st.integers(d.lo, d.hi)

    return st.fixed_dictionaries({k: domain(d) for k, d in s.inputs.items()})


def attempt(s, seq):
    state = s.initial.copy()
    seq = seq if s.states else [seq]
    path = []
    for act in seq:
        env = {**state, **act}
        if not accepts(s, env):
            return None
        point = assess(s, env)
        err = detected(point)
        if s.states:
            path.append(s.pretty(act))
        if err:
            return dict(issue=err[0], path=path)
        if s.states:
            nxt = successor(s, point)
            if nxt is None:
                return None
            state = nxt
            errors = invariant_errors(s, state)
            if errors:
                return dict(issue=event(s, "违反不变条件", [errors[0]], state), path=path)
    return None


def properties(s, budget=80, seed=27, length=8):
    atoms = arbitrary(s)
    strategy = st.lists(atoms, min_size=1, max_size=length) if s.states else atoms
    attempts = 0
    legal = 0

    def test(data):
        nonlocal attempts, legal
        attempts += 1
        if (s.states and accepts(s, {**s.initial, **data[0]})) or (not s.states and accepts(s, data)):
            legal += 1
        return bool(attempt(s, data))

    cfg = settings(
        max_examples=budget,
        deadline=None,
        database=None,
        phases=(Phase.generate, Phase.shrink),
        suppress_health_check=(HealthCheck.too_slow,),
    )
    try:
        small = find(strategy, test, random=random.Random(seed), settings=cfg)
        evidence = attempt(s, small)
        need(evidence is not None, "缩减后无法复现")
    except (NoSuchExample, Unsatisfiable):
        evidence = None
    return dict(
        maxExamples=budget,
        seed=seed,
        attempts=attempts,
        eligibleStarts=legal,
        witness=evidence,
        length=length if s.states else 1,
    )
