"""What can an actor commit to, given the information available at that instant?"""

from collections import defaultdict

import z3 as z

from .finite import LIMIT, accepts, assess, assignments
from .reach import Reachable
from .relations import check_choices
from .terms import BOOL, Domain, Invalid, need

PASS, BLOCK, UNKNOWN = "pass", "blocked", "unknown"


def finding(kind, result, reason, **evidence):
    return dict(kind=kind, result=result, reason=reason, **evidence)


def fields(row, names, label):
    need(type(row) is dict, f"{label} 需要 TOML 表")
    extra = row.keys() - set(names.split())
    need(not extra, f"{label} 有未知字段 {sorted(extra)}")


def stated(value):
    return isinstance(value, str) and bool(value.strip())


def names(items):
    return type(items) is list and all(map(stated, items)) and len(set(items)) == len(items)


def number(value, minimum=0):
    return type(value) is int and value >= minimum


def common_choice(s, visible):
    # Pairwise compatibility does not imply one action works for the whole class.
    if s.size > LIMIT:
        return finding("choice", UNKNOWN, f"候选及输入的组合超过 {LIMIT}，请拆小问题")
    field = s.choice_name
    groups = {}
    inputs = {k: d for k, d in s.sources.items() if k != field}
    for env in assignments(inputs):
        if not accepts(s, env):
            continue
        row = check_choices(s, env)
        if row["maybe"] or not row["yes"]:
            return finding("choice", UNKNOWN, "先解决候选本身无解或未定的问题", input=row["input"])
        key = tuple(env[k] for k in visible)
        remaining, witness = groups.setdefault(key, (set(s.inputs[field].labels), []))
        if remaining.difference(row["yes"]):
            witness.append(dict(input=row["input"], allowed=row["yes"]))
            remaining.intersection_update(row["yes"])
        if not remaining:
            # Remove redundant supersets. Keep a deletion-minimal certificate.
            for old in witness.copy():
                common = set(s.inputs[field].labels)
                for entry in witness:
                    if entry is not old:
                        common.intersection_update(entry["allowed"])
                if not common:
                    witness.remove(old)
            return finding(
                "choice",
                BLOCK,
                "所见完全相同，这些情形却没有一个共同合规的选择。补充区分信息或重议允许的动作。",
                observation=s.pretty({k: env[k] for k in visible}),
                worlds=witness,
            )
    return finding("choice", PASS, "每种观测都有共同选择", classes=len(groups))


def distinguish(s, q, field, visible):
    right = {k: z.Const("@copy_" + k, v.sort()) for k, v in q.inputs.items()}
    pairs = [(v, right[k]) for k, v in q.inputs.items()]

    def other(term):
        return z.substitute(term, *pairs) if pairs else term

    # Inapplicability is an observable no-decision, not the zero branch of an ITE.
    different = z.Or(
        z.Xor(q.inactive[field], other(q.inactive[field])),
        z.And(q.valid[field], other(q.valid[field]), q.env[field] != other(q.env[field])),
    )
    conflict = z.And(other(q.legal), different, *(right[k] == q.inputs[k] for k in visible))
    extra = [("@other_" + k, d, right[k]) for k, d in s.sources.items()]
    witness = q.query(conflict, True, extra_variables=extra)
    if witness is None:
        return finding("information", PASS, "在声明的信息下可以区分所有要求不同结果的情形")
    worlds = []
    for prefix in ("", "@other_"):
        env = {k: witness[prefix + k] for k in s.sources}
        point = assess(s, env)
        value = "不适用" if field in point.inactive else s.outputs[field].pretty(point.env[field])
        worlds.append(dict(input=s.pretty(env), answer=value, rules=point.matches.get(field, [])))
    need(worlds[0]["answer"] != worlds[1]["answer"], "决策反例未能重放")
    return finding(
        "information",
        BLOCK,
        "决定时看不出区别，要求的结果却不同。检查能否保留历史、推迟裁决或先给可撤销反馈。",
        worlds=worlds,
    )


def decision(s, q, row):
    fields(row, "actor commit output visible source clock precision", "decision")
    k = row.get("output")
    view = row.get("visible")
    if not all(stated(row.get(v)) for v in ("actor", "commit", "output", "source")):
        return [finding("information", UNKNOWN, "补充执行者、不可撤销时点、结论和信息来源")]
    if s.states or s.choices:
        return [
            finding(
                "information",
                UNKNOWN,
                "单步审查需要固定口径。跨步决策请建模可见历史或使用完全信息策略检查",
            )
        ]
    if k not in s.outputs and k != s.choice_name:
        raise Invalid(f"规格中没有这个结论或候选 {k}")
    checks = []
    if view is None:
        checks.append(
            finding(
                "information",
                UNKNOWN,
                "没有可见信息清单。确认当时能读取的输入、可信摘要和已保留的历史",
            )
        )
    else:
        need(
            names(view) and set(view) <= s.sources.keys() - {s.choice_name},
            "visible 只能列出不重复的已声明输入，不能提前知道候选答案",
        )
        if k == s.choice_name:
            checks.append(common_choice(s, view))
        elif q.query(z.Not(q.known_or_na(k))) or not q.query(q.valid[k]):
            return [finding("information", UNKNOWN, "结论未定义或从不适用")]
        else:
            checks.append(distinguish(s, q, k, view))
    if "precision" in row:
        p = row["precision"]
        fields(p, "unit step origin", "precision")
        need(
            k in s.outputs and s.outputs[k].numeric() and s.outputs[k].kind == p.get("unit"),
            "精度单位需与数值结论一致",
        )
        step, origin = p.get("step"), p.get("origin")
        if not number(step, 1) or type(origin) is not int:
            checks.append(finding("precision", UNKNOWN, "需要正整数精度和可表示的起点"))
        else:
            raw = q.query(z.And(q.valid[k], (q.env[k] - origin) % step != 0), True)
            if raw is not None:
                checks.append(
                    finding(
                        "precision",
                        BLOCK,
                        "要求的值无法精确表示。改用更细单位或提交取整与误差方案。",
                        input=s.pretty(raw),
                        value=assess(s, raw).env[k],
                        step=step,
                        origin=origin,
                    )
                )
            else:
                checks.append(finding("precision", PASS, "数值在指定的等距刻度上"))
    return checks


def phase_rule(step, phase):
    return number(step, 1) and (phase == "any" or (number(phase) and phase < step))


def clock_check(s, q, k, clock):
    """Times are delays from the trigger. phase is time since the last tick at the trigger."""
    fields(clock, "step phase unit source", "clock")
    step, phase = clock.get("step"), clock.get("phase")
    if (
        not stated(clock.get("source"))
        or not phase_rule(step, phase)
        or not stated(clock.get("unit"))
    ):
        return finding("execution", UNKNOWN, "核实步长、起始相位、计量单位和时钟依据")
    if not stated(k):
        return finding("execution", UNKNOWN, "未绑定相对时长结论")
    if k not in s.outputs or not s.outputs[k].numeric() or s.outputs[k].kind != clock["unit"]:
        raise Invalid("时钟必须绑定同单位的相对时长结论 " + str(k))
    if s.states or s.choices or not q.query(q.valid[k]) or q.query(z.Not(q.known_or_na(k))):
        return finding("execution", UNKNOWN, "没有可单步检查的确定时长")
    return None


def timing(s, q, k, rule, clocks, route_clock=None):
    fields(rule, "execution late observer observe_late publish_first", "decision.clock")
    name = rule.get("execution")
    if name == "per_path":
        name = route_clock
    if not stated(name) or name not in clocks or not number(rule.get("late")):
        return [finding("execution", UNKNOWN, "请提供执行时钟和获准的最大迟延，精确执行填 0")]
    clock = clocks[name]
    gap = clock_check(s, q, k, clock)
    if gap:
        return [gap]
    if q.query(z.And(q.valid[k], q.env[k] < 0)):
        return [finding("execution", UNKNOWN, "负时长不能作为从触发起算的截止时间")]
    # The next tick is optimal under a no-early and upper-latency contract.
    # Observers can only see publication at or after that tick.
    target = q.env[k]
    variables = []
    conditions = [q.valid[k]]

    def at_tick(value, c, ident, strict=False):
        step = c["step"]
        offset = c["phase"]
        if offset == "any":
            offset = z.Int(ident)
            conditions.extend([offset >= 0, offset < step])
            variables.append((ident, Domain("整数", 0, step - 1), offset))
        start = value + int(strict)
        return start + ((-start - offset) % step)

    def test(kind, value, maximum, info):
        raw = q.query(z.And(*conditions, value - target > maximum), True, extra_variables=variables)
        if raw is None:
            return finding(kind, PASS, "最早可用时刻在允许的窗口内", **info)
        env = {key: raw[key] for key in s.sources}
        ideal = assess(s, env).env[k]
        off = raw.get("@execution", clock["phase"])
        done = ideal + (-ideal - off) % clock["step"]
        evidence = dict(
            input=s.pretty(env), target=ideal, phase=off, earliest=done, late=done - ideal
        )
        if kind == "observation":
            obs_phase = off if observer == name else raw.get("@observer", other["phase"])
            first = done + int(not rule["publish_first"])
            seen = first + (-first - obs_phase) % other["step"]
            evidence.update(observerPhase=obs_phase, firstSeen=seen, observedLate=seen - ideal)
        return finding(
            kind,
            BLOCK,
            "执行时刻超出承诺。可换时钟或提议明确容差。"
            if kind == "execution"
            else "观察者最早看到结果时已经超时。检查发布顺序、采样频率或另议显示时限。",
            **info,
            **evidence,
        )

    done = at_tick(target, clock, "@execution")
    results = [
        test(
            "execution",
            done,
            rule["late"],
            dict(clock=name, unit=clock["unit"], allowed=rule["late"]),
        )
    ]
    if "observer" not in rule and "observe_late" not in rule and "publish_first" not in rule:
        return results
    observer = rule.get("observer")
    if (
        not stated(observer)
        or observer not in clocks
        or not number(rule.get("observe_late"))
        or type(rule.get("publish_first")) is not bool
    ):
        return results + [
            finding("observation", UNKNOWN, "核实观察时钟、相对设计时刻的容差和同刻发布顺序")
        ]
    other = clocks[observer]
    gap = clock_check(s, q, k, other)
    if gap:
        return results + [dict(gap, kind="observation")]
    if observer == name:
        seen = done if rule["publish_first"] else done + clock["step"]
    else:
        seen = at_tick(done, other, "@observer", not rule["publish_first"])
    results.append(
        test(
            "observation",
            seen,
            rule["observe_late"],
            dict(clock=observer, unit=other["unit"], allowed=rule["observe_late"]),
        )
    )
    return results


def signal(row, clocks):
    fields(row, "source clock latest deadline receive_first delivery unit", "signal")
    if not stated(row.get("source")):
        return finding("signal", UNKNOWN, "核实必须依赖该消息且没有等价信息的依据")
    if row.get("delivery") == "may_never_arrive":
        return finding(
            "signal",
            BLOCK,
            "消息可以永远不到，无法保证在有限时限内区分有无消息。需可靠替代信息或改变承诺。",
        )
    clock = row.get("clock")
    c = clocks.get(clock, {}) if stated(clock) else {}
    deadline, last = row.get("deadline"), row.get("latest")
    if (
        row.get("delivery") != "bounded"
        or not number(deadline)
        or not number(last)
        or type(row.get("receive_first")) is not bool
        or not number(c.get("step"), 1)
        or not stated(c.get("source"))
        or not stated(row.get("unit"))
        or c.get("unit") != row["unit"]
        or not phase_rule(c["step"], c.get("phase"))
    ):
        return finding(
            "signal",
            UNKNOWN,
            "补充必达保证、可达的最晚到达时间、同刻顺序、截止与同单位时钟。未提供上界不能当作永远收不到。",
        )
    step = c["step"]
    bound = last + int(not row["receive_first"])
    # 'any' includes the phase just past an admissible tick.
    phase = (1 - bound) % step if c["phase"] == "any" else c["phase"]
    earliest = bound + (-bound - phase) % step
    ok = earliest <= deadline
    return finding(
        "signal",
        PASS if ok else BLOCK,
        "最晚消息可在截止前处理"
        if ok
        else "消息可能赶不上不可撤销的裁决。延后截止或更改同刻顺序后复查。",
        earliestGuaranteed=earliest,
        latest=last,
        deadline=deadline,
        phase=phase,
        unit=c["unit"],
    )


def strategy(s, row):
    """Environment moves first. Eliminate states that admit no sustainable response."""
    fields(row, "actor source controls safe full_information", "strategy")
    if (
        not s.states
        or row.get("full_information") is not True
        or not all(stated(row.get(k)) for k in ("actor", "source"))
    ):
        return finding(
            "strategy", UNKNOWN, "只检查执行者能看到完整状态和本步外部输入的有限安全策略"
        )
    controls = row.get("controls")
    safe = row.get("safe")
    need(
        names(controls) and controls and set(controls) <= s.inputs.keys(),
        "controls 需要列出受控的输入",
    )
    need(
        stated(safe) and safe in s.outputs and s.outputs[safe].kind == BOOL,
        "safe 应为每步是否合规的判断结论",
    )
    need(
        all(not c.expr.names.intersection(controls) for c in s.where),
        "限定不能删掉可选动作。将动作是否合法写入 safe 结论。",
    )
    external = [k for k in s.inputs if k not in controls]
    moves = defaultdict(lambda: defaultdict(list))
    incomplete = False

    def visit(env, point, nxt):
        nonlocal incomplete
        src = tuple(env[k] for k in s.states)
        event = tuple(env[k] for k in external)
        answers = moves[src][event]
        if safe not in point.env or nxt is None:
            incomplete = True
        elif point.env[safe]:
            answers.append((s.pretty({k: env[k] for k in controls}), tuple(nxt.values())))

    graph = Reachable(s, visit)
    if incomplete or not graph.complete or moves.keys() != graph.parents.keys():
        return finding("strategy", UNKNOWN, graph.reason or "有未决答案、终止状态或不完整后继")
    if len(moves) > 1000:
        return finding("strategy", UNKNOWN, "安全策略的可达状态超过 1000，请拆小问题")
    initial = graph.state(s.initial)
    win = set(moves)
    losing = {}
    rank = 0
    while win:
        rank += 1
        removed = {}
        for state in sorted(win):
            for event, answers in moves[state].items():
                if not any(target in win for _, target in answers):
                    removed[state] = (rank, event, answers)
                    break
        if not removed:
            break
        losing.update(removed)
        win.difference_update(removed)
        if initial in losing:
            break

    def label(node):
        return s.pretty(graph.unpack(node))

    def request(event):
        return s.pretty(dict(zip(external, event, strict=True)))

    if initial in losing:
        # A branch illustrates a play. The decreasing ranks certify every permitted reply loses.
        branch = []
        cursor = initial
        while True:
            _, event, actions = losing[cursor]
            line = dict(before=label(cursor), request=request(event))
            branch.append(line)
            if not actions:
                break
            action, cursor = max(actions, key=lambda pair: losing[pair[1]][0])
            line.update(action=action, after=label(cursor))
        certificate = [
            dict(
                state=label(st),
                rank=n,
                request=request(ev),
                replies=[dict(action=a, after=label(dst)) for a, dst in ans],
            )
            for st, (n, ev, ans) in losing.items()
        ]
        return finding(
            "strategy",
            BLOCK,
            "存在外部选择能迫使所有策略失败。核对资源恢复、请求速率和允许拒绝的条件。",
            steps=losing[initial][0],
            branch=branch,
            losing=certificate,
        )
    policy = []
    for st in sorted(win):
        for event, answers in moves[st].items():
            action, target = next(pair for pair in answers if pair[1] in win)
            policy.append(
                dict(before=label(st), request=request(event), action=action, after=label(target))
            )
    return finding(
        "strategy",
        PASS,
        "找到能持续保持本步合规的应对策略，仅限完全信息安全性质",
        winningStates=len(win),
        policy=policy,
    )
