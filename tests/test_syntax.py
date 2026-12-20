"""Guard against surface changes that would alter decisions, acceptance or tool evidence."""

import itertools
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
        self.assertIn(r"true # 中文 \"引号\" &&", s.docs[0].text)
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

    def test_negation_and_regression(self):
        src = """input 真实 : bool
unit 生命点
input 受伤 : 生命点[0..100]
output 存活 : bool
rule R [F] 存活 = !(受伤 >= 50) || !真实
assert P [F] 真实 && 受伤 >= 50 => !存活
case E given 真实=true,受伤=50 expect 存活=false"""
        original = parse(src)
        self.assertEqual(inspect(original, False)["status"], "范围内未见违反")
        wrong = parse(src.replace(">= 50", "> 50", 1))
        self.assertEqual(compare(original, wrong)["changes"], ["R"])
        self.assertEqual(regress(original, wrong)["status"], "有反例")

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

    def test_one_syntax_for_modules_imports_and_packets(self):
        with self.assertRaisesRegex(Invalid, "DSL 关键字"):
            Spec("d", sources={"d": LEGACY})
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            path = root / "old.req"
            path.write_text(LEGACY, encoding="utf8")
            current = root / "entry.req"
            current.write_text('spec "组合"\nimport old\n', encoding="utf8")
            packet = root / "packet.txt"
            packet.write_text("# 模块 old.req\n" + LEGACY, encoding="utf8")
            for file in (path, current, packet):
                with self.subTest(file=file), self.assertRaisesRegex(Invalid, "old.req:1"):
                    load(file)
            self.assertNotIn("migrate", command("--help").stdout)

    def test_no_localized_syntax_aliases(self):
        for src in [
            "output x : 判断\nrule R [F] x = true",
            "output x : 整数[1..3]\nrule R [F] x = 1",
            "output x : int[1..3]\nrule R [F] x = 最大(1,2)",
            "output x : bool\nrule R [F] x = 是",
            "input x : bool\noutput y : bool\nrule R [F] y = x 且 true",
            "state x : bool init 否\nrule R [F] next(x) = true",
            "state x : bool init false\nrule R [F] 后x = true",
            "state x : bool init false\nrule R [F] next(x) = true\nassert P [F] 后x",
            "input x : bool\noutput y : bool\nrule R [F] y = x\ncase E given x=是 expect y=true",
            "input x : bool\noutput y : bool\nrule R [F] y = x\ncase E given x=true expect y=否",
        ]:
            with self.subTest(src=src), self.assertRaises(Invalid):
                parse(src)

    def test_cli_observations_remain_readable(self):
        self.assertEqual(
            command("ask", "welcome", "发放成功=false").stdout,
            command("ask", "welcome", "发放成功=否").stdout,
        )
