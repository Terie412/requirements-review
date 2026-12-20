"""Guard against surface changes that would alter decisions, acceptance or tool evidence."""

import itertools
import json
import tempfile
import unittest
from pathlib import Path

from reqreview.finite import assess
from reqreview.logic import compare
from reqreview.mutation import decisions
from reqreview.packet import load, pack
from reqreview.regression import regress
from reqreview.review import inspect, summary
from reqreview.spec import Spec
from reqreview.terms import Invalid
from reqreview.upgrade import checked_files, meaning, migrate

from .test_cli import command


def parse(body):
    return Spec("d", sources={"d": 'spec "示例"\nfact F "可核对"\n' + body})


LEGACY = """专题 条件与反例
依据 F 业务规则。
单位 生命点
输入 真实 : 判断
输入 受伤 : 生命点[0..100]
结论 存活 : 判断
规则 R 据 F 当 总是 则 存活 = 非 受伤 >= 50 或 非 真实
保证 P 据 F 要求 蕴含(真实 且 受伤 >= 50, 非 存活)
例子 E 给 真实=是, 受伤=50 应 存活=否
"""


class Syntax(unittest.TestCase):
    def test_original_comment_and_report(self):
        s = parse("""intent "true # 中文 \\"引号\\" &&" # not business
input 一次 : bool
output 结果 : bool
rule R [F] # do not mutate >= 77
    when 一次 != false
    then 结果 = true
rule N [F] when !一次 then 结果 = false
case E given 一次=true expect 结果=true""")
        self.assertIn('true # 中文 "引号" &&', s.docs[0].text)
        self.assertEqual(assess(s, dict(一次=True)).env["结果"], True)
        self.assertIn("then 结果 = true", inspect(s, False)["references"]["R"]["text"])
        entries = list(decisions(s, "d", "all", 1, set()))
        self.assertEqual(
            [(x.old, x.line) for x in entries], [("!=", 7), ("false", 7), ("true", 8), ("false", 9)]
        )
        self.assertEqual(
            entries[2].apply(s).expand(),
            s.expand().replace("then 结果 = true", "then 结果 = false"),
        )
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "packet.txt"
            path.write_text(pack(s), encoding="utf8")
            self.assertEqual(load(path).expand(), s.expand())

    def test_precedence_and_names(self):
        s = parse("""input a : bool
input b : bool
input c : bool
input true值 : bool
output 甲 : bool
output 乙 : bool
output 丙 : bool
rule A [F] 甲 = !a && b || c => true值
rule B [F] 乙 = a => b => c
rule C [F] 丙 = if(a != b, !!c, !(b || true值))""")
        for a, b, c, d in itertools.product([False, True], repeat=4):
            r = assess(s, dict(a=a, b=b, c=c, true值=d)).env
            self.assertEqual(r["甲"], not ((not a and b) or c) or d)
            self.assertEqual(r["乙"], not a or not b or c)
            self.assertEqual(r["丙"], c if a != b else not (b or d))

    def test_upgrade_does_not_weaken_legacy_negation(self):
        a = Spec("d", sources={"d": LEGACY})
        converted = checked_files({"d": a})
        b = Spec("d", sources=converted)
        self.assertIn("!(受伤 >= 50)", converted["d"])
        self.assertEqual(meaning(a), meaning(b))
        delta = compare(a, b)
        self.assertEqual([delta["changes"], delta["obligations"]], [[], []])
        self.assertEqual([r["change"] for r in regress(a, b)["contracts"]], ["保留", "保留"])
        wrong = Spec("d", sources={"d": converted["d"].replace(">= 50", "> 50", 1)})
        self.assertEqual(compare(a, wrong)["changes"], ["R"])
        self.assertEqual(regress(a, wrong)["status"], "有反例")

    def test_next_state_and_unreachable_example_diagnostic(self):
        s = parse("""state 能量 : int[0..2] init 2
input 释放 : bool
rule A [F] next(能量) = if(释放,0,能量)
always I [F] 能量 != 1
reachable U [F] 能量 == 0
eventually T [F] when 能量 == 0 then 能量 == 0
case E given 能量=1, 释放=true expect next(能量)=0""")
        report = inspect(s, False)
        self.assertEqual(report["temporal"]["reachable"], 2)
        self.assertIn("例子超出范围/E", report["issues"])
        self.assertIn("从初态走不到", summary(report))
        self.assertIn("后能量", s.outputs)

    def test_template_state_successors(self):
        s = parse("""enum 队 = 甲 | 乙
each 队 state @激活 : bool init false
each 队 rule R_@ [F] next(@激活) = !@激活
reachable Goal [F] 甲激活 && 乙激活""")
        self.assertEqual(inspect(s, False)["temporal"]["reachable"], 2)

    def test_invalid_cases_fail_closed(self):
        base = "input x : bool\noutput y : bool\n"
        for row in [
            "rule R [F] y = x &&",
            "rule R [F] y = x ||",
            "rule R [F] y = !",
            "rule R [F] y = x =>",
            "rule R [F] y = x and true",
            "rule R [F] y = x & true",
            "rule R [F] y = (x",
            "rule R [F] y = if(x,,true)",
            "rule R [F] y = next(x)",
            "rule R [F] y = x \n    rule Q [F] y = false",
            "rule R [F] y = x.__class__",
            "rule R [F] y = eval(x)",
            "rule R [F] y = ()",
            "规则 R 据 F 当 总是 则 y = 是",
            "rule R [F] y = x\ncase E given x=false expect y=true, y=false",
            "input true : bool",
            "fact Q noquotes",
            "rule R [,F] y = x",
            "rule R [F] when x y = false",
            "rule R [F] y == true",
        ]:
            with self.subTest(row=row), self.assertRaises(Invalid):
                parse(base + row)

    def test_each_and_conversion_mutate_only_code(self):
        s = parse("""enum 组 = 甲 | 乙
unit 秒
each 组 input @值 : 秒[0..2]
each 组 output @可用 : bool
output 总量 : int[0..4]
convert 数 [F] 秒 -> int * 2 / 1 floor
rule R [F] 总量 = 数(甲值)
each 组 rule E_@ [F]
    @可用 = @值>=1 && true # => >= 99
assert P [F] any(组, $可用) => count(组, $可用) > 0""")
        edits = list(decisions(s, "d", "all", 1, []))
        self.assertEqual([v.old for v in edits], ["2", "2", "1", "1", ">=", "1", "1", "&&", "true"])
        self.assertEqual(set(edits[4].ids), {"E_甲", "E_乙"})
        self.assertEqual(edits[4].apply(s).expand(), s.expand().replace(">=1", ">1"))
        self.assertEqual(inspect(s, False)["status"], "范围内未见违反")

    def test_mixed_dependencies_and_protected_destination(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            raw = root / "legacy.req"
            raw.write_text(LEGACY, encoding="utf8")
            (root / "new.req").write_text(
                'spec "新入口"\nimport legacy\nexists X [F] 存活\n', encoding="utf8"
            )
            index = root / "roots.list"
            index.write_text("new\nlegacy\n", encoding="utf8")
            dest = root / "转换后"
            record = json.loads(command("migrate", index, "--out", dest).stdout)
            self.assertEqual(record["modules"], 2)
            self.assertEqual((dest / index.name).read_bytes(), index.read_bytes())
            self.assertEqual(meaning(load(root / "new.req")), meaning(load(dest / "new.req")))
            self.assertEqual(raw.read_text("utf8"), LEGACY)
            self.assertIn("已有文件", command("migrate", index, "--out", dest, code=1).stderr)
            raw.write_text(LEGACY.replace("真实", "true"), encoding="utf8")
            with self.assertRaises(Invalid):
                migrate(raw, root / "failed")
            self.assertFalse((root / "failed").exists())

    def test_english_cli_and_old_identifiers(self):
        self.assertEqual(
            command("ask", "welcome", "发放成功=false").stdout,
            command("ask", "welcome", "发放成功=否").stdout,
        )
        legacy = Spec("d", sources={"d": LEGACY.replace("真实", "true")})
        self.assertIn("true", legacy.inputs)
