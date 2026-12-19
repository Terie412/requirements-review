"""Read-only review of a replacement module against the roots that import it."""

from __future__ import annotations

from pathlib import Path

from .logic import Unknown, compare
from .packet import DEFAULT, catalogue, example_name, load, topics
from .portfolio import joins
from .regression import regress
from .review import inspect, textmap
from .spec import Spec
from .terms import Invalid, need


def find_index(file, override=None):
    if override is not None:
        return Path(override)
    if example_name(file):
        return DEFAULT
    path = Path(file)
    if path.suffix == ".req":
        local = path.resolve().parent / "current.list"
        if local.is_file():
            return local
    return None


def same_baseline(base, sources):
    for key in base.files.keys() & sources.keys():
        need(
            base.files[key].strip() == sources[key].strip(),
            f"{base.name} 引用的 {key}.req 与待查基准不同，请对齐版本。",
        )


def context(file, index=None):
    """A .list selects all its roots. A single file selects a target, not its neighbors."""
    focus = topics(file)
    if Path(file).suffix == ".list":
        need(index is None, "已经提供入口清单，不要再指定 --index。")
        return focus, focus, True
    chosen = find_index(file, index)
    users = catalogue(chosen) if chosen else {}
    target = next(iter(focus.values()))
    for s in users.values():
        if target.name in s.files:
            same_baseline(s, target.files)
    return focus, {**users, **focus}, chosen is not None


def brief(report):
    return {k: report[k] for k in ("status", "issues", "assumptions", "questions", "digest")}


def check_pair(old, new):
    pre = inspect(old, False)
    post = inspect(new, False)
    entry = dict(
        before=brief(pre),
        after=brief(post),
        addedIssues=sorted(set(post["issues"]) - set(pre["issues"])),
        resolvedIssues=sorted(set(pre["issues"]) - set(post["issues"])),
    )
    errors = []
    for key, action in (("delta", compare), ("regression", regress)):
        try:
            entry[key] = action(old, new)
        except (Invalid, Unknown) as exc:
            errors.append(key + " · " + str(exc))
    if errors:
        entry["unresolved"] = errors
    if old.states or new.states:
        entry["temporal"] = dict(
            before=pre["temporal"],
            after=post["temporal"],
            scope="差异表只比较一步。跨步结果按各版从初态分别验证。",
        )
    return entry


def replace_review(before, after, index=None):
    need(Path(before).suffix != ".list", "请给出单份旧规格，再用 --index 指定引用它的入口。")
    target, users, indexed = context(before, index)
    old = next(iter(target.values()))
    new = load(after)
    # Do not silently alias a new module with its own dependency on the old version.
    if new.name != old.name:
        need(old.name not in new.files, "新版还引入旧版。增量提案请用 impact。")
        need(new.name not in old.files, "新版名称与基准依赖冲突，无法对应。")
    sources = dict(new.files)
    sources[old.name] = sources.pop(new.name)
    updates = {k: v for k, v in sources.items() if old.files.get(k) != v}
    # Even if only an imported definition changed, all its other users matter.
    goals = set(updates) or {old.name}
    rows, unrelated = [], []
    for name, base in users.items():
        if name != old.name and not goals.intersection(base.files):
            unrelated.append(name)
            continue
        entry = dict(
            root=name, paths=joins(base, goals) or [[name]], title=base.title, unresolved=[]
        )
        rows.append(entry)
        try:
            same_baseline(base, old.files)
            for k in (set(base.files) & updates.keys()) - old.files.keys():
                need(
                    base.files[k].strip() == updates[k].strip(),
                    f"新增依赖 {k} 与入口的同名模块不一致",
                )
            updated = Spec(name, sources={**base.files, **updates})
            entry.update(check_pair(base, updated))
        except (Invalid, Unknown) as exc:
            entry["unresolved"] = [str(exc)]
    incomplete = [
        r["root"]
        for r in rows
        if r.get("unresolved")
        or any(r.get(k, {}).get("status") == "检查未完成" for k in ("before", "after"))
    ]
    failures = [
        r["root"]
        for r in rows
        if any(r.get(k, {}).get("status") == "有反例" for k in ("after", "regression"))
    ]
    pending = any(
        any(
            r.get(k, {}).get("status") != "范围内未见违反"
            for k in ("before", "after", "regression")
        )
        or any(v["status"] != "同域等价" for v in r.get("delta", {}).get("results", []))
        for r in rows
    )
    status = (
        "有反例"
        if failures
        else "检查未完成"
        if incomplete
        else "有待确认项"
        if pending or not indexed
        else "范围内未见违反"
    )
    return dict(
        status=status,
        target=old.name,
        candidate=new.name,
        changedModules=sorted(updates),
        indexed=indexed,
        linked=rows,
        noDeclaredLink=unrelated,
        incomplete=incomplete,
        failures=failures,
    )


def change_text(data):
    lines = [f"{data['target']} → {data['candidate']}　{data['status']}"]
    if not data["indexed"]:
        lines.append("没有入口清单，仅检查此文件。无法排除关联影响。")
    for row in data["linked"]:
        lines.extend(" ← ".join(p) for p in row["paths"])
        lines.extend("  未完成　" + reason for reason in row.get("unresolved", []))
        if "after" not in row:
            continue
        lines.append(f"  自洽性　{row['before']['status']} → {row['after']['status']}")
        for field, label in (("addedIssues", "新增"), ("resolvedIssues", "已消除")):
            if row[field]:
                lines.append(f"  {label}　" + "、".join(row[field]))
        if row.get("temporal"):
            lines.append("  " + row["temporal"]["scope"])
        for x in row.get("delta", {}).get("results", []):
            if x["status"] != "同域等价":
                lines.append(f"  {x['field']}　{x['status']}")
            if "input" in x:
                lines.append(f"    {textmap(x['input'])}　{x['before']} → {x['after']}")
        if "regression" in row:
            reg = row["regression"]
            lines.append("  旧承诺　" + reg["status"])
            for c in reg["contracts"]:
                if c["change"] != "保留" or c["outcome"] != "仍满足":
                    lines.append(f"    {c['source']} {c['id']}　{c['change']}　{c['outcome']}")
            if reg["removedInput"] is not None or reg["addedInput"] is not None:
                lines.append("  合法输入范围发生变化，请检查新增或排除的输入。")
    if data["noDeclaredLink"]:
        lines.append(f"还有 {len(data['noDeclaredLink'])} 个入口没有声明关联。")
    return "\n".join(lines)
