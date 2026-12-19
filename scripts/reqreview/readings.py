"""Check a single interpretation across every scenario, rather than choosing afresh per input."""

import copy
from math import prod

from .effects import check_effects
from .finite import assignments, exhaustive
from .logic import Logic
from .terms import Domain, need


def project(s, assignment):
    p = copy.copy(s)
    p.inputs = dict(s.inputs)
    p.sources = dict(s.sources)
    p.domains = dict(s.domains)
    p.choices = {}
    for k, v in assignment.items():
        d = s.sources[k]
        assert d.labels and d.lo <= v <= d.hi
        p.sources[k] = p.domains[k] = p.inputs[k] = Domain(d.kind, v, v, d.labels)
    p.size = prod(d.size() for d in p.sources.values())
    # Examples scoped to a different reading do not constrain the selected reading.
    p.cases = [
        c for c in s.cases if all(k not in c.given or c.given[k] == v for k, v in assignment.items())
    ]
    p.effects = [e for e in s.effects if e["origin"] not in assignment]
    return p


def readings(s, hard, budget=64):
    if not s.choices:
        return None
    params = {k: s.sources[k] for k in s.choices}
    need(prod(d.size() for d in params.values()) <= budget, "待选组合过多，请先缩小讨论范围")
    options = []
    for pick in assignments(params):
        p = project(s, pick)
        result = Logic(p).inspect()
        enum = exhaustive(p)
        if "skipped" not in enum:
            assert enum["issues"].keys() == result["issues"].keys(), s.name
            assert all(v["input"] == enum["issues"][k]["input"] for k, v in result["issues"].items())
        blockers = {k: row for k, row in result["issues"].items() if row["code"] in hard}
        for e in check_effects(p):
            if e["status"] in ("要求有影响但恒等", "要求不变却有差异"):
                blockers[e["status"] + "/" + e["id"]] = e
        options.append(
            dict(
                reading=s.pretty(pick),
                blocked=blockers,
                open=[
                    k
                    for k, v in result["issues"].items()
                    if v["code"] in ("已注明待定", "存在性未决", "例子未决", "保证未覆盖")
                ],
            )
        )
    survivors = [o["reading"] for o in options if not o["blocked"]]
    # A subset-minimal set of diagnostics whose union rules out all listed readings.
    core = []
    if not survivors:
        core = sorted({k for o in options for k in o["blocked"]})
        for k in core.copy():
            if all((set(core) - {k}) & o["blocked"].keys() for o in options):
                core.remove(k)
    if not survivors:
        status = "列出的口径都不满足"
    elif len(survivors) < len(options):
        status = "部分口径被排除"
    else:
        status = "列出的口径仍有可能"
    return dict(status=status, total=len(options), notRuledOut=survivors, options=options, core=core)
