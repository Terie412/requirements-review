"""Read, compare and challenge UTF-8 requirements. No runtime adapters or external services."""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from reqreview.finite import accepts, assess, exhaustive
from reqreview.languages import LANGS, localized_error, report, tr
from reqreview.packet import example_name, load, pack
from reqreview.spec import SPEC, Spec
from reqreview.terms import Invalid, compose, need

ROOT = Path(__file__).resolve().parents[1]
if (ROOT / ".deps").is_dir():
    sys.path.insert(1, str(ROOT / ".deps"))


def render(data):
    return json.dumps(data, ensure_ascii=False, allow_nan=False, indent=2)


def interval(lo, hi):
    def parse(raw):
        n = int(raw)
        if n < lo or n > hi:
            raise argparse.ArgumentTypeError(f"须为 {lo} 到 {hi} 的整数。")
        return n

    return parse


def arguments(argv=None):
    # Allow --lang before or after the command, including localized help.
    pre = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    pre.add_argument("--lang", choices=LANGS, default="zh")
    selected, rest = pre.parse_known_args(argv)
    lang = selected.lang
    parser = argparse.ArgumentParser(
        description="只读评审领域需求。例子、输入、规则与分析结果均使用 UTF-8。"
        if lang == "zh"
        else tr(lang, "main")
    )
    parser.add_argument(
        "--lang",
        choices=LANGS,
        default=lang,
        help="报告和审查包语言" if lang == "zh" else tr(lang, "lang"),
    )
    commands = parser.add_subparsers(dest="mode", required=True)
    for name, help_text in {
        "list": "查看内置示例",
        "validate": "检查语法、类型、单位、引用和循环依赖",
        "ask": "分析一组指定输入",
        "batch": "批量计算单步结果，可选比对 JSON 观测",
        "audit": "核对数值声明、适用范围、原话和条款的双向复核记录",
        "mutate": "在内存试改规则，并检查引用方和未受保护的变化",
        "coverage": "检查字段、判断、条件、边界与状态迁移的覆盖",
        "feasible": "结合决策时机、时钟、终端能力和资源证据检查需求可实现性",
        "change": "替换共享规格后，对引用入口逐一检查、对比并回归",
        "finite": "穷举单步小题",
        "pack": "导出供独立 AI 复核的文本",
        "check": "检查冲突、遗漏、承诺、可达性和性质",
        "diff": "比较两版规格在相同输入下的行为",
        "impact": "从现行目录反查提案影响",
        "regress": "用旧版承诺复查新版，包括已被删除的验收例",
    }.items():
        if lang != "zh":
            help_text = tr(lang, name)
        p = commands.add_parser(name, help=help_text, description=help_text)
        if name == "list":
            continue
        p.add_argument("file", help="完整 .req 路径、.txt 审查包路径，或内置示例的短名")
        if name in ("mutate", "coverage"):
            p.add_argument("--imports", action="store_true", help="同时统计引入的规则或字段")
        if name == "batch":
            p.add_argument(
                "records", type=Path, help="UTF-8 JSON 数组，每项含 given，可含 topic、measured"
            )
        if name == "feasible":
            p.add_argument(
                "--profile", type=Path, required=True, help="本专题的技术可行性绑定 TOML"
            )
            p.add_argument(
                "--catalog", type=Path, action="append", default=[], help="共享能力 TOML，可重复"
            )
        if name == "coverage":
            p.add_argument(
                "--grid",
                action="append",
                default=[],
                help="额外统计采样网格，字段=步长或字段=步长@余数，可重复",
            )
            p.add_argument("--observations", type=Path, help="JSON 观测数组。省略时只统计规格例子")
        if name == "audit":
            p.add_argument("--source", type=Path, help="核对的 UTF-8 原文")
            p.add_argument("--review", type=Path, help="复核者交回的 JSON，不代表已独立核对")
        if name == "mutate":
            p.add_argument("--kind", choices=("all", "boundary", "number", "logic"), default="all")
            p.add_argument(
                "--step", type=interval(1, 10**12), default=1, help="数值试改步长，按原单位"
            )
            p.add_argument("--rule", action="append", default=[], help="可重复，编号或 模块.编号")
            p.add_argument("--limit", type=interval(1, 10000), default=40, help="本批最多试改几处")
            p.add_argument(
                "--offset", type=interval(0, 10**9), default=0, help="跳过此前的试改位置数"
            )
        if name in ("diff", "regress", "change"):
            p.add_argument("other", help="候选版本")
        if name == "ask":
            p.add_argument("givens", nargs="*", metavar="字段=值")
        if name in ("impact", "change", "mutate"):
            p.add_argument("--index", type=Path, help="当前库入口清单，与现行规格在同一目录")
        if name == "pack":
            p.add_argument(
                "--source", type=Path, help="原始自然语言需求的 UTF-8 文本，仅供审阅者阅读"
            )
            p.add_argument("--out", type=Path, help="新 .txt 文件，已有文件不会覆盖")
        if name in (
            "ask",
            "finite",
            "check",
            "impact",
            "regress",
            "diff",
            "change",
            "mutate",
            "audit",
            "coverage",
            "feasible",
        ):
            p.add_argument("--json", action="store_true")
        if name in (
            "check",
            "impact",
            "regress",
            "change",
            "mutate",
            "audit",
            "coverage",
            "feasible",
        ):
            p.add_argument(
                "--strict", action="store_true", help="有反例、未决、未完成或无已声明关联时返回 2"
            )
        if name == "check":
            p.add_argument("--fast", action="store_true", help="跳过定向边界抽样与性质生成")
            p.add_argument(
                "--depth", type=interval(0, 100), default=6, help="Z3 有界路径深度，默认 6"
            )
            p.add_argument("--seed", type=int, default=27, help="抽样种子，默认 27")
            p.add_argument(
                "--samples", type=interval(1, 10000), default=80, help="每类抽样预算，默认 80"
            )
    if lang != "zh":
        for cmd in (parser, *commands.choices.values()):
            for option in cmd._actions:
                if option.dest == "givens":
                    option.metavar = "FIELD=VALUE"
                elif option.help or option.dest == "json":
                    option.help = tr(lang, option.dest)
    return parser.parse_args(rest)


def single(s, pairs):
    env = {}
    for pair in pairs:
        k, sep, value = compose(pair).partition("=")
        need(sep and k in s.sources and k not in env, "输入不存在、重复或格式错误 " + k)
        if s.sources[k].kind == "判断":
            value = {"true": "是", "false": "否"}.get(value, value)
        env[k] = s.sources[k].encode(value)
    need(
        env.keys() == s.sources.keys(),
        "请补全输入 " + ", ".join(sorted(s.sources.keys() - env.keys())),
    )
    need(accepts(s, env), "指定输入不符合限定。")
    p = assess(s, env)
    row = {
        "输入": s.pretty(env),
        "结论": {
            k: "不适用" if k in p.inactive else s.outputs[k].pretty(p.env.get(k)) for k in s.order
        },
        "适用条款": p.matches,
        "问题": p.issues,
    }
    if s.choice_name:
        row["合规"] = {
            c.key: c.expr.calc(p.env) if c.expr.names <= p.env.keys() else None for c in s.criteria
        }
    if s.states:
        row["说明"] = "这里只检查指定的一步。是否从初始状态可达，请用 check。"
    return row


def export(s, a):
    if a.source:
        need(a.source.is_file(), "找不到原始草稿文件。")
    text = pack(s, a.source.read_text(encoding="utf-8-sig") if a.source else None, a.lang)
    if not a.out:
        print(text, end="")
        return
    need(a.out.suffix == ".txt", "审查包使用 .txt 扩展名。")
    with a.out.open("x", encoding="utf8", newline="\n") as file:
        file.write(text)
    print(a.out)


def diff_text(d):
    from reqreview.review import textmap

    lines = [
        f"{d['old']} → {d['new']}",
        "变动条款　" + ("、".join(d["changes"]) or "无"),
        "变化的限定、性质或验收　" + ("、".join(d["obligations"]) or "无"),
    ]
    if d.get("states"):
        lines.append("仅比较一步结果。请另查从初态可达的历史和跨步承诺。")
    for k, title in [("excluded", "原有独有输入"), ("extra", "新版独有输入")]:
        if d[k] is not None:
            lines.append(title + "　" + textmap(d[k]) + "。下列结论限于共同输入。")
    for f in d["results"]:
        label = f["field"] + "　" + f["status"]
        if len(f.get("path", [])) > 1:
            label += "　" + " → ".join(f["path"])
        lines.append(label)
        if "input" in f:
            lines.append(f"  {textmap(f['input'])}　{f['before']} → {f['after']}")
        if f.get("gap") is not None:
            lines.append("  一版不能确定　" + textmap(f["gap"]))
        elif f.get("undecided") is not None:
            lines.append("  存在未定情形　" + textmap(f["undecided"]))
    return "\n".join(lines)


def impact(s, a):
    from reqreview.packet import DEFAULT
    from reqreview.portfolio import index_review

    if a.index is not None:
        index = a.index.resolve()
    elif example_name(a.file):
        index = DEFAULT
    else:
        index = Path(a.file).resolve().parent / "current.list"
    need(index.is_file(), "请用 --index 指定现行目录清单。不会把项目提案与内置示例混合。")
    return index_review(s, index, index.parent)


def analyze(s, a):
    try:
        from reqreview.logic import Unknown, compare
        from reqreview.portfolio import digest_review
        from reqreview.regression import describe_regression, regress
        from reqreview.review import inspect, summary
    except ImportError as exc:
        raise Invalid(f"完整分析需要 scripts/requirements.txt 中的依赖。缺少 {exc.name}。") from exc
    try:
        if a.mode == "mutate":
            from reqreview.mutation import mutate, mutation_text

            data = mutate(
                a.file,
                index=a.index,
                kind=a.kind,
                step=a.step,
                rules=a.rule,
                limit=a.limit,
                offset=a.offset,
                imports=a.imports,
            )
            show = mutation_text
        elif a.mode == "feasible":
            from reqreview.feasibility import feasibility, feasibility_text

            data = feasibility(s, a.profile, a.catalog)
            show = feasibility_text
        elif a.mode == "coverage":
            from reqreview.coverage import coverage, coverage_text

            data = coverage(a.file, observations=a.observations, imports=a.imports, grids=a.grid)
            show = coverage_text
        elif a.mode == "audit":
            from reqreview.audit import audit, audit_text

            data = audit(s, a.source, a.review)
            show = audit_text
        elif a.mode == "change":
            from reqreview.changes import change_text, replace_review

            data = replace_review(a.file, a.other, a.index)
            show = change_text
        elif a.mode == "diff":
            data = compare(s, load(a.other))
            data["states"] = bool(s.states)
            show = diff_text
        elif a.mode == "regress":
            data, show = regress(s, load(a.other)), describe_regression
        elif a.mode == "impact":
            data, show = impact(s, a), digest_review
        else:
            data = inspect(s, not a.fast, depth=a.depth, budget=a.samples, seed=a.seed)
            show = summary
        print(
            render(data)
            if a.json
            else show(data)
            if a.lang == "zh"
            else report(a.lang, a.mode, data, s)
        )
        if getattr(a, "strict", False) and data["status"] != "范围内未见违反":
            return 2
    except Unknown as exc:
        raise Invalid("求解未完成 " + str(exc)) from exc
    return 0


def main(argv=None):
    a = arguments(argv)
    if a.mode == "list":
        folder = ROOT / "assets" / "languages" / a.lang
        for f in sorted(folder.glob("*.req")):
            print(f.relative_to(ROOT).as_posix(), load(f).title)
        for f in sorted(SPEC.glob("*.req")):
            print(f.stem, Spec(f.stem).title)
        return 0
    if a.mode == "batch":
        from reqreview.observations import batch
        from reqreview.packet import topics

        print(render(batch(topics(a.file), a.records)))
        return 0
    if a.mode in ("mutate", "coverage", "change"):
        return analyze(None, a)
    s = load(a.file)
    if a.mode == "pack":
        export(s, a)
    elif a.mode == "ask":
        data = single(s, a.givens)
        print(render(data) if a.json or a.lang == "zh" else report(a.lang, a.mode, data, s))
    elif a.mode == "finite":
        result = exhaustive(s)
        result["scope"] = "仅检查合法单步输入。未验证候选集合、影响关系、统一口径或历史可达性。"
        print(render(result) if a.json or a.lang == "zh" else report(a.lang, a.mode, result, s))
        if "skipped" in result:
            return 2
    elif a.mode == "validate":
        if a.lang != "zh":
            print(report(a.lang, a.mode, {}, s))
            return 0
        print(s.title + "　结构检查通过。未检查业务语义。")
        print("模块　" + "、".join(s.files))
        print("输入和状态　" + ("、".join(s.sources) or "无"))
        print("结论　" + ("、".join(s.order) or s.choice_name or "无"))
    else:
        return analyze(s, a)
    return 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf8")
    try:
        # Keep dependency caches out of a caller's project.
        with tempfile.TemporaryDirectory(prefix="reqreview-") as scratch:
            os.environ.setdefault("HYPOTHESIS_STORAGE_DIRECTORY", scratch)
            raise SystemExit(main())
    except (Invalid, OSError, UnicodeError, RecursionError) as exc:
        print(localized_error(arguments().lang, str(exc)), file=sys.stderr)
        raise SystemExit(1) from exc
