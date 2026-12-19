"""Paired comparisons between two admissible inputs of one specification.
Only one fact changes. No rule text is consulted to decide whether that fact matters.
"""

from collections import defaultdict

import z3 as z

from .finite import LIMIT, accepts, assess, assignments
from .logic import Logic, integer
from .terms import BOOL, need


def verdict(mode, comparable, changed, open_pair):
    if not comparable:
        return "无法只改这一项"
    if mode == "应能改变":
        if changed:
            return "有区分例"
        if open_pair:
            return "仍有未决"
        return "要求有影响但恒等"
    if changed:
        return "要求不变却有差异"
    if open_pair:
        return "仍有未决"
    return "已确认不变"


def check_effects(s, *, crosscheck=True):
    if not s.effects:
        return []
    q = Logic(s)
    result = []
    for law in s.effects:
        name = law["origin"]
        out = law["target"]
        d = s.inputs[name]
        var = q.inputs[name]
        other = z.Bool("@B") if d.kind == BOOL else z.Int("@B")

        def right(expr, var=var, other=other):
            return z.substitute(expr, (var, other))

        pair = z.And(right(q.legal), integer(var) < integer(other))
        ready = z.And(q.known_or_na(out), right(q.known_or_na(out)))
        test = z.Or(
            z.Xor(q.inactive[out], right(q.inactive[out])),
            z.And(q.valid[out], right(q.valid[out]), q.env[out] != right(q.env[out])),
        )
        comparable = q.query(pair)
        unknown = q.query(z.And(pair, z.Not(ready)))
        witness = q.query(z.And(pair, ready, test), True, [("@B", d, other)])
        status = verdict(law["mode"], comparable, witness is not None, unknown)
        item = {**law, "status": status, "unresolved": unknown, "example": None}
        if witness is not None:
            v = witness.pop("@B")
            a = assess(s, witness)
            b = assess(s, {**witness, name: v})
            need(
                a.env.get(out) != b.env.get(out)
                and accepts(s, witness)
                and accepts(s, {**witness, name: v}),
                "影响例无法复核",
            )
            item["example"] = dict(
                fixed=s.pretty({k: v for k, v in witness.items() if k != name}),
                values=[d.pretty(witness[name]), d.pretty(v)],
                results=[
                    "不适用" if out in p.inactive else s.outputs[out].pretty(p.env[out])
                    for p in (a, b)
                ],
            )
        # Cross-check without the solver on small domains. Grouping by every other input
        # turns "there exists a pair" into a finite set cardinality check.
        if crosscheck and s.size <= LIMIT:
            rows = defaultdict(list)
            for env in assignments(s.sources):
                if not accepts(s, env):
                    continue
                p = assess(s, env)
                rows[tuple(v for k, v in env.items() if k != name)].append(
                    "?" if out in p.unresolved else p.env.get(out)
                )
            possible = [vals for vals in rows.values() if len(vals) > 1]
            different = any(len(set(vals) - {"?"}) > 1 for vals in possible)
            pending = any("?" in vals for vals in possible)
            need(
                status == verdict(law["mode"], bool(possible), different, pending)
                and unknown == pending
                and bool(comparable) == bool(possible),
                "两种影响检查不一致",
            )
            item["groups"] = len(possible)
        result.append(item)
    return result
