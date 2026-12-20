"""Contrast readings in a shared domain. Never use an open question as a default."""

from __future__ import annotations

from itertools import combinations
from math import prod

import z3 as z

from .finite import assess, assignments
from .logic import AND, Logic
from .syntax import clause, quoted
from .terms import Invalid, need


def set_expr(logic, given):
    return AND(logic.inputs[k] == v for k, v in given.items())


def contrast(s, budget=64):
    """One witness per pair of readings and observable field, keeping ordinary facts fixed."""
    if not s.choices:
        return []
    q = Logic(s)
    ds = {k: s.inputs[k] for k in s.choices}
    if prod(d.size() for d in ds.values()) > budget:
        raise Invalid("候选解释过多，需先缩小讨论范围")
    versions = list(assignments(ds))
    out = []
    for left, right in combinations(versions, 2):

        def fix(v, case):
            return z.substitute(v, *[(q.inputs[k], z.IntVal(n)) for k, n in case.items()])

        law = z.And(set_expr(q, left), fix(q.legal, right))
        if not q.query(law):
            out.append(
                dict(
                    left=s.pretty(left),
                    right=s.pretty(right),
                    status="没有共同输入",
                    differences=[],
                )
            )
            continue
        diffs = []
        incomplete = []
        for k, d in s.outputs.items():
            if not s.inputs_for(k).intersection(ds):
                continue
            both = z.And(q.valid[k], fix(q.valid[k], right))
            known = z.And(q.known_or_na(k), fix(q.known_or_na(k), right))
            if q.query(z.And(law, z.Not(known))):
                incomplete.append(k)
            test = z.Or(
                z.And(both, q.env[k] != fix(q.env[k], right)),
                z.And(known, z.Xor(q.inactive[k], fix(q.inactive[k], right))),
            )
            witness = q.query(z.And(law, test), True)
            if witness is not None:
                one = assess(s, witness).env.get(k)
                two = assess(s, {**witness, **right}).env.get(k)
                need(one != two, "候选差异未复现")
                diffs.append(
                    dict(
                        field=k,
                        input=s.pretty({x: y for x, y in witness.items() if x not in ds}),
                        left="不适用" if one is None else d.pretty(one),
                        right="不适用" if two is None else d.pretty(two),
                    )
                )
        out.append(
            dict(
                left=s.pretty(left),
                right=s.pretty(right),
                status="可区分" if diffs else ("存在未决" if incomplete else "当前观察项等价"),
                differences=diffs,
                incomplete=incomplete,
            )
        )
    return out


def rules_cover(s):
    """Trace identified facts to decisions and distinguish narrative-only statements."""
    use = {k: [] for k in s.facts}
    for x in (
        list(s.rules.values()) + s.where + s.checks + s.criteria + list(s.applicability.values())
    ):
        for r in x.refs:
            use[r].append(x.key)
    for row in s.amendments.values():
        code, refs, _ = clause(row.text)
        for ref in refs:
            use[ref].append(code)
    for effect in s.effects:
        for r in effect["refs"]:
            use[r].append(effect["id"])
    for k, info in s.choices.items():
        for ref in info["refs"]:
            use[ref].append(k)
    for k, info in s.scales.items():
        if k in s.scales_used:
            for ref in info["refs"]:
                use[ref].append(k)
    return [
        dict(id=k, kind=v.kind, text=quoted(v.text.split(" ", 2)[2]), where=v.loc, linked=use[k])
        for k, v in s.facts.items()
    ]
