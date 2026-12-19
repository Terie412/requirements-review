"""Finite alternatives under a shared release policy. No device probing or vendor inference."""

from collections import defaultdict

from .decisions import BLOCK, PASS, UNKNOWN, fields, finding, names, number, stated, timing
from .terms import need


def conjunction(results):
    values = set(results)
    return BLOCK if BLOCK in values else PASS if values == {PASS} else UNKNOWN


def maximums(row, where):
    need(
        type(row) is dict and all(stated(k) and number(v) for k, v in row.items()),
        f"{where} 应给出非负整数上限或用量",
    )
    return row


def capability(key, layers):
    scope, sep, name = key.partition(".")
    need(sep and name and scope in layers, "能力须指定 project、platform 或 device 层级 " + key)
    layer = layers[scope]
    value = layer.get("features", {}).get(name)
    if (
        type(value) is not bool
        or not stated(layer.get("source"))
        or not stated(layer.get("revision" if scope != "project" else "build"))
    ):
        return finding(
            "feature", UNKNOWN, "缺少当前环境下的能力证据，需补配置或探测记录", feature=key
        )
    return finding(
        "feature",
        PASS if value else BLOCK,
        "支持" if value else "该层明确不支持，需换用已获准的路径或补齐能力",
        feature=key,
        source=layer["source"],
    )


def performance(data, identity, target, path, name, limit, minimum):
    # Keep a single operating condition together. Never borrow a richer device's observations.
    relevant = []
    ignored = 0
    for b in data.get("bench", []):
        if (b.get("target"), b.get("path"), b.get("metric")) != (target, path, name):
            continue
        raw = b.get("samples")
        if not (
            all(stated(v) and b.get(k) == v for k, v in identity.items())
            and stated(b.get("source"))
            and number(minimum, 1)
            and type(raw) is list
            and len(raw) >= minimum
            and all(number(v) for v in raw)
        ):
            ignored += 1
            continue
        p95 = sorted(raw)[(95 * len(raw) - 1) // 100]
        relevant.append(dict(source=b["source"], n=len(raw), p95=p95))
    meta = dict(metric=name, limit=limit, measurements=relevant, ignored=ignored, minimum=minimum)
    verdicts = {x["p95"] <= limit for x in relevant}
    if not verdicts:
        return finding(
            "performance",
            UNKNOWN,
            "没有匹配版本、设备、场景和样本数的实测。请在目标条件下补测。",
            **meta,
        )
    if len(verdicts) > 1:
        return finding(
            "performance", UNKNOWN, "同条件的实测结论冲突，保留各批结果并复查条件", **meta
        )
    ok = True in verdicts
    return finding(
        "performance",
        PASS if ok else BLOCK,
        "该批样本的 P95 达标"
        if ok
        else "该条件下实测 P95 超出预算。检查负载分布或另测获准的替代方案。",
        **meta,
    )


def costs(data, path, clocks):
    values = maximums(path.get("costs", {}), "path.costs").copy()
    need(all(not k.endswith("_p95") for k in values), "P95 不能用静态估算代替原始样本")
    if "history" not in data:
        return values
    cfg = data["history"]
    fields(cfg, "actors duration unit source", "history")
    need("history_bytes" not in values, "帧快照占用由历史参数计算，不能手填同名用量")
    step = clocks.get(path.get("clock"), {}) if stated(path.get("clock")) else {}
    tick = step.get("step")
    size = path.get("record_bytes")
    if (
        number(tick, 1)
        and number(size, 1)
        and number(cfg.get("actors"), 1)
        and number(cfg.get("duration"))
        and stated(step.get("source"))
        and stated(cfg.get("source"))
        and stated(cfg.get("unit"))
        and cfg["unit"] == step.get("unit")
    ):
        slots = 1 + (cfg["duration"] + tick - 1) // tick
        values["history_bytes"] = slots * cfg["actors"] * size
    return values


def evaluate_path(s, q, data, tid, t, path_id, identity, layers, limits):
    path = data.get("path", {}).get(path_id, {})
    checks = []
    features = path.get("needs")
    if not stated(path.get("source")) or not names(features):
        checks.append(finding("path", UNKNOWN, "补充该版本的实现依据和所需能力清单"))
    else:
        checks.extend(capability(feature, layers) for feature in features)
    protected = data["fleet"].get("preserve")
    covered = path.get("preserves")
    if not names(covered) or not names(protected) or not stated(path.get("source")):
        checks.append(finding("contract", UNKNOWN, "核对这条路径仍然保证哪些条款"))
    else:
        lost = sorted(set(protected) - set(covered))
        checks.append(
            finding(
                "contract",
                BLOCK if lost else PASS,
                "替代方案会丢失必须保留的承诺" if lost else "声明保留全部指定条款",
                missing=lost,
            )
        )
    for key, row in data.get("decision", {}).items():
        rule = row.get("clock", {})
        if rule.get("execution") == "per_path":
            checks.extend(
                dict(r, decision=key)
                for r in timing(
                    s, q, row.get("output"), rule, data.get("clock", {}), path.get("clock")
                )
            )
    usage = costs(data, path, data.get("clock", {}))
    if "history" in data and "history_bytes" not in limits:
        checks.append(finding("budget", UNKNOWN, "指定快照模型后还需给出 history_bytes 预算"))
    for key, limit in limits.items():
        if key.endswith("_p95"):
            checks.append(
                performance(data, identity, tid, path_id, key, limit, t.get("min_samples"))
            )
        elif key not in usage or not stated(path.get("source")):
            checks.append(
                finding("budget", UNKNOWN, "缺同一路径的用量依据", metric=key, limit=limit)
            )
        else:
            ok = usage[key] <= limit
            checks.append(
                finding(
                    "budget",
                    PASS if ok else BLOCK,
                    "在上限内"
                    if ok
                    else "超预算。检查布局、容量或保留时长，修改后需重查其他硬要求。",
                    metric=key,
                    limit=limit,
                    used=usage[key],
                )
            )
    return dict(
        path=path_id,
        source=path.get("source"),
        result=conjunction(c["result"] for c in checks),
        checks=checks,
    )


def environment(data, t):
    layers = {"project": data.get("project", {})}
    for key in ("device", "platform"):
        name = t.get(key)
        layers[key] = data.get(key, {}).get(name, {}) if stated(name) else {}
    identity = dict(
        build=layers["project"].get("build"),
        device_rev=layers["device"].get("revision"),
        platform_rev=layers["platform"].get("revision"),
        condition=t.get("condition"),
    )
    return layers, identity


def matrix(s, q, data):
    fleet = data["fleet"]
    fields(fleet, "required optional source preserve selector", "fleet")
    required, optional = fleet.get("required"), fleet.get("optional", [])
    need(
        names(required)
        and required
        and names(optional)
        and not set(required).intersection(optional),
        "fleet 需要明确且互不重复的必选和可选目标，至少一个必选",
    )
    if "preserve" in fleet:
        need(
            names(fleet["preserve"]) and set(fleet["preserve"]) <= s.named.keys(),
            "preserve 需引用当前专题或依赖中已登记的条款",
        )
    targets = data.get("target", {})
    need(targets.keys() <= set(required + optional), "每个目标都要在 fleet 中明确列为必选或可选")
    for b in data.get("bench", []):
        fields(
            b, "target path metric source build device_rev platform_rev condition samples", "bench"
        )
    for path in data.get("path", {}).values():
        fields(path, "needs source preserves clock costs record_bytes", "path")
    for k, rows in (
        ("platform", data.get("platform", {})),
        ("device", data.get("device", {})),
        ("project", {"project": data.get("project", {})}),
    ):
        for layer in rows.values():
            fields(layer, ("build" if k == "project" else "revision") + " features source", k)
            flags = layer.get("features", {})
            need(
                type(flags) is dict and all(type(v) is bool for v in flags.values()),
                "能力取 true 或 false。未知能力请省略。",
            )
    rows = []
    groups = defaultdict(list)
    for tid in required + optional:
        t = targets.get(tid, {})
        fields(t, "device platform condition allow source limits min_samples group", "target")
        paths = t.get("allow")
        group = t.get("group", "default")
        need(stated(group), "group 应是非空的方案选择组名")
        layers, identity = environment(data, t)
        row = dict(
            target=tid,
            required=tid in required,
            group=group,
            identity=identity,
            source=t.get("source"),
            paths=[],
            result=UNKNOWN,
        )
        rows.append(row)
        if row["required"]:
            groups[group].append(row)
        if (
            not names(paths)
            or not paths
            or "limits" not in t
            or not all(map(stated, identity.values()))
            or not all(stated(v.get("source")) for v in layers.values())
            or not stated(t.get("source"))
        ):
            row["reason"] = "目标、已批准路径、预算、版本、条件或证据缺失。先补资料，不擅自降级。"
            continue
        limits = maximums(t["limits"], "target.limits")
        for p in paths:
            row["paths"].append(evaluate_path(s, q, data, tid, t, p, identity, layers, limits))
        results = {x["result"] for x in row["paths"]}
        row["result"] = PASS if PASS in results else UNKNOWN if UNKNOWN in results else BLOCK
    policies = []
    for name, members in groups.items():
        choices = [set(p["path"] for p in row["paths"] if p["result"] == PASS) for row in members]
        possible = [
            set(p["path"] for p in row["paths"] if p["result"] != BLOCK)
            for row in members
            if row["paths"]
        ]
        certain = sorted(set.intersection(*choices))
        maybe = sorted(set.intersection(*possible)) if possible else []
        result = PASS if certain else BLOCK if possible and not maybe else UNKNOWN
        policies.append(
            dict(
                group=name,
                targets=[r["target"] for r in members],
                result=result,
                valid=certain,
                notRuledOut=maybe,
            )
        )
    outcome = conjunction(p["result"] for p in policies)
    reason = {
        PASS: "每个必选组至少有一条共同获准、同时满足全部检查项的路径",
        BLOCK: "至少一组必选目标没有共同合格路径。核对失败前提、技术备选和获准的替代范围。",
        UNKNOWN: "必选目标缺少足够证据，不能确认存在合格方案",
    }[outcome]
    if not stated(fleet.get("source")):
        outcome, reason = UNKNOWN, "确认支持范围的出处，不能根据现有测试机推断目标清单"
    elif len(groups) > 1 and not stated(fleet.get("selector")) and outcome != BLOCK:
        outcome, reason = UNKNOWN, "不同组分别选方案需要说明选择时已掌握哪些信息"
    return finding("fleet", outcome, reason, targets=rows, groups=policies)
