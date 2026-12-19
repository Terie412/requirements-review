"""Exact finite-state exploration of allowed observations, plus independent bounded SMT paths."""

from collections import defaultdict, deque

from .finite import Summary, accepts, assess, assignments
from .logic import Logic, sat, z
from .terms import BOOL


def invariant_errors(s, state):
    return [c.key for c in s.checks if c.row.kind == "始终" and not c.expr.calc(state)]


def successor(s, p):
    if any("后" + v not in p.env for v in s.states):
        return None
    return {v: p.env["后" + v] for v in s.states}


def explore(s, limit=30000, *, observe=None):
    if not s.states:
        return {"skipped": "没有跨步状态"}
    if s.alphabet > limit:
        return {"skipped": "一次外部选择的组合数超过预算"}
    fields = list(s.states)

    def sig(state):
        return tuple(state[k] for k in fields)

    def unpack(node):
        return dict(zip(fields, node, strict=True))

    def describe(node):
        return s.pretty(unpack(node))

    initial = sig(s.initial)
    # Store one incoming edge per visited state. Copying each full prefix here
    # can exhaust memory on a single long chain well before the event budget.
    parents = {initial: None}
    depths = {initial: 0}

    def path_to(node):
        trail = []
        while parents[node] is not None:
            node, move = parents[node]
            trail.append(move)
        return trail[::-1]

    queue = deque([initial])
    edges = defaultdict(list)
    admitted = 0
    examined = 0
    failures = {}
    stalled = set()
    summary = Summary(s)
    truncated = False

    def add(kind, idx, path, **kw):
        unique = kind + "/" + idx
        if unique in failures and len(failures[unique]["path"]) <= len(path):
            return
        failures[unique] = dict(code=kind, id=idx, path=path, **kw)

    def step(src, inp, dst=None):
        t = dict(before=describe(src), event=s.pretty(inp))
        if dst is not None:
            t["after"] = describe(dst)
        return t

    while queue:
        src = queue.popleft()
        state = unpack(src)
        for k in invariant_errors(s, state):
            if "违反不变条件/" + k not in failures:
                add("违反不变条件", k, path_to(src), state=describe(src))
        if examined + s.alphabet > limit:
            truncated = True
            break
        legal = 0
        for inp in assignments(s.inputs):
            examined += 1
            current = {**state, **inp}
            if not accepts(s, current):
                continue
            p = assess(s, current)
            legal += 1
            admitted += 1
            summary.collect(p)
            nxt = successor(s, p)
            if observe is not None:
                observe(current, p, nxt)
            for err in p.issues:
                if err["code"] in ("同值重叠", "违反不变条件", "例子未决", "已注明待定"):
                    continue
                issue_id = "/".join(err["ids"])
                if err["code"] + "/" + issue_id not in failures:
                    add(err["code"], issue_id, path_to(src) + [step(src, inp)], detail=err)
            if nxt is None:
                stalled.add(src)
                continue
            dst = sig(nxt)
            move = step(src, inp, dst)
            edges[src].append((dst, move))
            if dst not in parents:
                parents[dst] = (src, move)
                depths[dst] = depths[src] + 1
                queue.append(dst)
        if legal == 0 and "无后继/终点" not in failures:
            add("无后继", "终点", path_to(src), state=describe(src))
    complete = not truncated and not stalled
    observations = []
    for c in s.checks:
        name = c.row.kind
        if name not in ("可达", "终须", "始终"):
            continue
        valid = {v for v in parents if c.expr.calc(unpack(v))}
        info = {"id": c.key, "kind": name}
        if name == "始终":
            info["result"] = (
                "违反" if len(valid) != len(parents) else ("成立" if complete else "未定")
            )
        elif name == "可达":
            if valid:
                stop = next(v for v in parents if v in valid)
                info.update(result="可达", path=path_to(stop))
            elif complete:
                info["result"] = "不可达"
                add("目标不可达", c.key, [])
            else:
                info["result"] = "未定"
        elif name == "终须":
            starts = [v for v in parents if c.trigger.calc(unpack(v))]
            info["triggers"] = len(starts)
            trace = nonresponse(starts, valid, edges, path_to, stalled) if not truncated else None
            if trace:
                prefix, cycle = trace
                info["result"] = "可能永不兑现"
                add("承诺未兑现", c.key, prefix, cycle=cycle)
            elif not complete:
                info["result"] = "未定"
            elif not starts:
                info["result"] = "从未触发"
                add("承诺从未触发", c.key, [])
            else:
                info["result"] = "成立"
        observations.append(info)
    counts = summary.done() if not truncated else {"issues": {}}
    return dict(
        initial=describe(initial),
        reachable=len(parents),
        potential=s.state_size,
        checked=examined,
        allowed=admitted,
        edges=sum(map(len, edges.values())),
        complete=complete,
        truncated=truncated,
        obligations=observations,
        failures=failures,
        local=counts["issues"],
        states=[dict(state=describe(v), depth=depths[v]) for v in list(parents)[:60]],
    )


def nonresponse(starts, goal, edges, path_to, stalled):
    """Find one finite dead end or a lasso avoiding goal after a reachable trigger. No fairness assumed."""
    done = set()
    for src in starts:
        if src in goal or src in done:
            continue
        trail = []
        on = {src: 0}
        stack = [(src, 0)]
        while stack:
            u, i = stack[-1]
            if not edges[u] and u not in stalled:
                return (path_to(src) + trail, [])
            if i >= len(edges[u]):
                done.add(u)
                on.pop(u, None)
                stack.pop()
                if trail:
                    trail.pop()
                continue
            stack[-1] = (u, i + 1)
            v, action = edges[u][i]
            if v in goal or v in done:
                continue
            if v in on:
                k = on[v]
                return (path_to(src) + trail[:k], trail[k:] + [action])
            trail.append(action)
            on[v] = len(trail)
            stack.append((v, 0))
    return None


def bounded(s, depth=6):
    """Fresh symbolic formula per time index; no successor list shared with the explicit checker."""
    if not s.states:
        return dict(skipped="没有跨步状态")
    logic = Logic(s)
    result = {}

    def at(k, i):
        return z.Bool(f"{k}@{i}") if s.sources[k].kind == BOOL else z.Int(f"{k}@{i}")

    def lift(expr, i):
        return z.substitute(expr, *[(x, at(k, i)) for k, x in logic.inputs.items()])

    for c in s.checks:
        if c.row.kind not in ("始终", "可达"):
            continue
        solver = z.Solver()
        solver.set(timeout=6000)
        solver.add([at(k, 0) == v for k, v in s.initial.items()])
        question = c.expr.encode(logic.inputs, z)
        if c.row.kind == "始终":
            question = z.Not(question)
        found = None
        values = []
        for t in range(depth + 1):
            solver.push()
            solver.add(lift(question, t))
            if sat(solver):
                found = t
                model = solver.model()
                for j in range(t + 1):

                    def decode(dom, k, model=model, j=j):
                        raw = model.eval(at(k, j), model_completion=True)
                        return z.is_true(raw) if dom.kind == BOOL else raw.as_long()

                    decoded = {k: decode(dom, k) for k, dom in s.states.items()}
                    step = {"state": s.pretty(decoded)}
                    if j < t:
                        step["input"] = s.pretty({k: decode(dom, k) for k, dom in s.inputs.items()})
                    values.append(step)
                solver.pop()
                break
            solver.pop()
            if t == depth:
                break
            solver.add(lift(logic.legal, t))
            for k in s.states:
                solver.add(
                    lift(logic.valid["后" + k], t), at(k, t + 1) == lift(logic.env["后" + k], t)
                )
        result[c.key] = dict(kind=c.row.kind, witness=found, trace=values)
    return dict(bound=depth, checks=result)
