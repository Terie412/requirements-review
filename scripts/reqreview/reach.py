"""Trace the same legal edges used by the model checker, without assuming all states exist."""

from __future__ import annotations

from .finite import assess
from .timecheck import explore


class Reachable:
    def __init__(self, spec, observe=None):
        self.spec = spec
        self.parents = {self.state(spec.initial): None}
        self.edges = {}
        self.seen = 0

        def visit(env, point, nxt):
            self.seen += 1
            src = self.state(env)
            if nxt is not None:
                dst = self.state(nxt)
                step = {k: env[k] for k in spec.inputs}
                self.parents.setdefault(dst, (src, step))
                self.edges.setdefault((src, dst), step)
            if observe:
                observe(env, point, nxt)

        graph = explore(spec, observe=visit)
        self.complete = bool(graph.get("complete"))
        self.reason = graph.get("skipped") or (
            "状态预算用尽或存在未决后继" if not self.complete else ""
        )

    def state(self, env):
        return tuple(env[k] for k in self.spec.states)

    def unpack(self, node):
        return dict(zip(self.spec.states, node, strict=True))

    def path(self, source):
        """Shortest input sequence reaching an observation, including its final action."""
        cursor = self.state(source)
        steps = [self.spec.pretty({k: source[k] for k in self.spec.inputs})]
        while self.parents[cursor] is not None:
            cursor, step = self.parents[cursor]
            steps.append(self.spec.pretty(step))
        return steps[::-1]


def first_difference(before, after):
    # Used for mutations of decisions only. The domains, initial state and legal
    # actions are identical. Before the first differing output both paths coincide.
    first = {}

    def visit(env, point, _):
        if first:
            return
        other = assess(after, env)
        for k, d in before.outputs.items():
            a = "不适用" if k in point.inactive else d.pretty(point.env.get(k))
            b = "不适用" if k in other.inactive else d.pretty(other.env.get(k))
            if a != b:
                first.update(
                    field=k,
                    source=env.copy(),
                    before=a,
                    after=b,
                    unresolved=k in point.unresolved or k in other.unresolved,
                )
                return

    graph = Reachable(before, visit)
    if first:
        source = first.pop("source")
        first.update(input=before.pretty(source), path=graph.path(source))
    return dict(complete=graph.complete, reason=graph.reason, witness=first or None)
