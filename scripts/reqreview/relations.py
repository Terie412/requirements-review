"""Admissible alternatives. 'One chosen' does not imply 'only one possible answer'."""

import z3 as z

from .finite import LIMIT, accepts, assess, assignments, available
from .logic import AND, OR, Logic
from .terms import need


def check_choices(s, env):
    k = s.choice_name
    domain = s.inputs[k]
    records = {}
    for i, label in enumerate(domain.labels):
        p = assess(s, {**env, k: i})
        denials = []
        unknown = []
        for clause in s.criteria:
            if not available(clause.expr, p.env):
                unknown.append(clause.key)
            elif not clause.expr.calc(p.env):
                denials.append(clause.key)
        records[label] = dict(denied=denials, unknown=unknown)
    yes = [n for n, v in records.items() if not v["denied"] and not v["unknown"]]
    maybe = [n for n, v in records.items() if not v["denied"] and v["unknown"]]
    core = []
    if not yes and not maybe:
        core = [x.key for x in s.criteria]
        for c in core.copy():
            kept = set(core) - {c}
            if all(kept.intersection(r["denied"]) for r in records.values()):
                core.remove(c)
    return dict(input=s.pretty(env), yes=yes, maybe=maybe, core=core, details=records)


def classification(row):
    n = len(row["yes"])
    return {
        "无合法候选": n == 0 and not row["maybe"],
        "多个合法候选": n > 1,
        "候选仍未决": bool(row["maybe"]),
    }


def analyze_choices(s):
    if not s.choice_name:
        return None
    k = s.choice_name
    dom = s.inputs[k]
    q = Logic(s)
    clauses = [(q.known(c.expr), c.expr.encode(q.env, z)) for c in s.criteria]
    good = []
    maybe = []
    for i in range(dom.size()):

        def sub(term, i=i):
            return z.substitute(term, (q.inputs[k], z.IntVal(i)))

        yes = AND(z.And(sub(ready), sub(cond)) for ready, cond in clauses)
        plausible = AND(z.Implies(sub(ready), sub(cond)) for ready, cond in clauses)
        good.append(yes)
        maybe.append(z.And(plausible, z.Not(yes)))
    questions = {
        "无合法候选": z.Not(OR(good + maybe)),
        "多个合法候选": z.Sum([z.If(x, 1, 0) for x in good]) > 1,
        "候选仍未决": OR(maybe),
    }
    results = {}
    for name, test in questions.items():
        answer = q.query(test, True)
        if answer is not None:
            del answer[k]
            row = check_choices(s, answer)
            need(classification(row)[name], "候选反例无法复现")
            results[name] = row
    checked = 0
    if s.size <= LIMIT:
        allrows = {}
        for env in assignments({n: v for n, v in s.sources.items() if n != k}):
            if not accepts(s, env):
                continue
            checked += 1
            row = check_choices(s, env)
            for name, yes in classification(row).items():
                if yes:
                    allrows.setdefault(name, row)
        need(allrows == results, "关系枚举与求解结果不同")
    defects = [
        x for x in results if x == "无合法候选" or (x == "多个合法候选" and s.choice_mode == "必须唯一")
    ]
    example = q.query(True, True)
    if example is not None:
        del example[k]
        example = check_choices(s, example)
    return dict(
        field=k,
        mode=s.choice_mode,
        results=results,
        problems=defects,
        queries=q.queries,
        exhaustive=checked,
        example=example,
    )
