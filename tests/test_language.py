import tempfile
import unittest
from pathlib import Path

from reqreview.finite import accepts, assess
from reqreview.logic import compare
from reqreview.packet import load, pack
from reqreview.portfolio import index_review
from reqreview.review import inspect
from reqreview.spec import Spec
from reqreview.terms import Invalid


def model(text):
    return Spec(
        "t",
        sources={
            "t": """spec "临时测试"
fact A "人工输入。"
"""
            + text.strip()
            + "\n"
        },
    )


def result(s, **kw):
    return inspect(s, False, **kw)


def physical(s, **kwargs):
    assert set(kwargs) == set(s.sources)
    d = {k: s.sources[k].encode(str(v)) for k, v in kwargs.items()}
    assert accepts(s, d)
    p = assess(s, d)
    return {
        k: ("不适用" if k in p.inactive else s.outputs[k].pretty(p.env.get(k))) for k in s.outputs
    }


SIMPLE = """input x : bool
output y : bool
rule R [A]
    y = x"""


class Grammar(unittest.TestCase):
    def test_illegal_inputs(self):
        bad = [
            "input x : int",
            "input x : int[3..1]",
            "state z : bool",
            "input z : bool init true",
            "input x : bool",
            "output y : bool",
            """case E
    given x=1
    expect y=true""",
            """case E
    given x=true, x=true
    expect y=true""",
            """case E
    given x=true
    expect y=4""",
            """rule B [Z]
    y = true""",
            """rule B [A]
    z = true""",
            """rule R [A]
    y = true""",
            """rule B [A]
    y = 不存在""",
            """rule B [A]
    y = 1""",
            """rule B [A]
    y = y""",
            """rule B [A]
    y = x.名字""",
            """rule B [A]
    y = bool(x)""",
            """rule B [A]
    y = x[0]""",
            "constraint K [A] y",
            "reachable Q [A] y",
            """exception Ex [A] overrides 不存在
    y = false""",
            "remove W [A] R",
            "import ../shield",
            """each 错误 rule x [A]
    y = true""",
            "input 是 : bool",
            "# 模块 t.req",
            'option x [A] : 判断 "可以吗"',
            "require Q [A] x",
            "effect E [A] y changes x",
            'assume R "不能重名"',
            "任意动作 启动",
            "input x : 体力[0..1]",
            "constraint Q [A] 1 <= 2 <= 3",
        ]
        for t in bad:
            with self.subTest(t=t), self.assertRaises(Invalid):
                model(SIMPLE + "\n" + t)

    def test_units(self):
        t = """unit 生命 秒
input x : 生命[1..9]
input t : 秒[0..5]
output y : 生命[0..20]
rule R [A]
    y = """
        for f in [
            "t",
            "x+t",
            "t*x",
            "x//0",
            "x//t",
            "x/2",
            "x**2",
            "if(true, x, t)",
            "abs(t)",
            "x % -1",
            "max(x, t)",
        ]:
            with self.subTest(f=f), self.assertRaises(Invalid):
                model(t + f)
        self.assertFalse(result(model(t + "min(10, x * 2)"))["issues"])

    def test_rounding(self):
        for mode, expected in [
            ("ceil", [-1, 0, 0, 1, 1, 2]),
            ("floor", [-1, -1, 0, 0, 1, 1]),
            ("nearest", [-1, 0, 0, 1, 1, 2]),
        ]:
            s = model(f"""unit 甲 乙
input x : 甲[-2..3]
output y : 乙[-10..10]
convert 折算 [A] 甲 -> 乙 * 1 / 2 {mode}
rule R [A]
    y = 折算(x)
assert P [A] y <= 2""")
            self.assertEqual([physical(s, x=v)["y"] for v in range(-2, 4)], expected)
            self.assertFalse(result(s)["issues"])

    def test_no_recursive_definitions(self):
        with self.assertRaises(Invalid):
            Spec(
                "a",
                sources={
                    "a": """spec "甲"
import b""",
                    "b": """spec "乙"
import a""",
                },
            )
        with self.assertRaises(Invalid):
            model(
                """output x : bool
output y : bool
rule R [A]
    x = y
rule S [A]
    y = x"""
            )

    def test_packet(self):
        with tempfile.TemporaryDirectory() as root:
            p = Path(root) / "sample.txt"
            s = model(SIMPLE)
            p.write_text(pack(s), encoding="utf8")
            self.assertEqual(load(p).expand(), s.expand())
            p.write_text(
                pack(Spec("conflict")).replace("# 模块 shield.req", "# 模块 absent.req"),
                encoding="utf8",
            )
            (Path(root) / "shield.req").write_text(Spec("shield").files["shield"], encoding="utf8")
            with self.assertRaisesRegex(Invalid, "缺少"):
                load(p)
            p.write_text(pack(s) + s.expand(), encoding="utf8")
            with self.assertRaisesRegex(Invalid, "重复"):
                load(p)

    def test_table(self):
        t = """input x : int[-2..0]
output y : int[-5..7]
tier R [A] by x y = """
        for f in ("1,2", "1,2,3,4"):
            with self.assertRaises(Invalid):
                model(t + f)
        s = model(t + "-5,2,7")
        self.assertFalse(result(s)["issues"])
        self.assertEqual([physical(s, x=i)["y"] for i in (-2, -1, 0)], [-5, 2, 7])

    def test_examples_are_universal(self):
        got = result(
            model(
                SIMPLE
                + """
input z : bool
case E
    given z=true
    expect y=true"""
            )
        )
        self.assertEqual(got["smt"]["issues"]["验收不符/E/y"]["input"], {"x": "否", "z": "是"})

    def test_deferred_is_not_false(self):
        s = model("""input x : bool
output a : bool
output b : bool
pending Q [A] when true ask a "你选什么？"
rule R [A]
    b = !a
case E
    given x=true
    expect b=false""")
        self.assertEqual(result(s)["status"], "有待确认项")
        self.assertEqual(physical(s, x="否"), {"a": "未确定", "b": "未确定"})

    def test_partial_does_not_hide_conflict(self):
        s = model("""output a : bool
output b : bool
pending Q [A] when true ask a "你选什么？"
rule R [A]
    b = true
rule S [A]
    b = false
rule T [A]
    when a
    then b = true""")
        self.assertIn("冲突/R/S", result(s)["issues"])

    def test_scope(self):
        s = model(
            SIMPLE
            + """
applies X [A] y when x
output z : bool
rule Z [A]
    z = y"""
        )
        self.assertIn("引用不适用项/Z", result(s)["issues"])
        self.assertEqual(physical(s, x="否"), {"y": "不适用", "z": "未确定"})

    def test_empty_and_vacuous(self):
        self.assertEqual(
            result(Spec("empty"))["smt"]["issues"]["空域/"]["more"]["core"], ["X4", "X5"]
        )
        self.assertIn("保证前提不成立/C3", result(Spec("vacuous"))["smt"]["issues"])
        self.assertIn(
            "无满足例子/Q",
            result(
                model(
                    SIMPLE
                    + """
exists Q [A] x != y"""
                )
            )["issues"],
        )

    def test_overrides(self):
        self.assertEqual(result(Spec("override"))["status"], "范围内未见违反")
        s = model(
            SIMPLE.replace("y = x", "when x then y = x")
            + """
exception B [A] overrides R
    when !x
    then y = true"""
        )
        self.assertIn("例外越界/B/R", result(s)["issues"])
        s = model(
            SIMPLE
            + """
exception B [A] overrides R
    y = false"""
        )
        self.assertIn("完全被覆盖/R", result(s)["smt"]["issues"])

    def test_same_value_vs_different(self):
        q = result(Spec("conflict"))["smt"]["issues"]
        self.assertEqual(q["冲突/S2/S3"]["input"], {"伤害类型": "真实", "护盾类型": "实盾"})
        self.assertEqual(q["同值重叠/S2/S3"]["input"]["护盾类型"], "普通盾")
        self.assertEqual(q["冲突/S2/S3"]["count"], 1)
        self.assertEqual(result(Spec("unknown"))["smt"]["issues"]["遗漏/允许吸收"]["count"], 2)

    def test_choice_modes(self):
        for name, count in [
            ("select_any", 0),
            ("select_only", 1),
            ("deny_all", 1),
            ("may", 0),
            ("must", 1),
        ]:
            self.assertEqual(len(result(Spec(name))["relation"]["problems"]), count)
        self.assertEqual(
            result(Spec("must"))["relation"]["results"]["无合法候选"]["core"], ["E2", "E3"]
        )

    def test_unknown_versus_inapplicable(self):
        s = Spec("deadline")
        r = physical(s, 截止口径="不含截止点", 死亡毫秒=3000)
        self.assertEqual((r["复活毫秒"], r["最终退款比例"]), ("不适用", 30))
        r = physical(s, 截止口径="含截止点", 死亡毫秒=3000)
        self.assertEqual((r["复活毫秒"], r["最终退款比例"]), (5000, 0))

    def test_impossible_or_hidden_impact(self):
        for suffix, expect in [
            ("", "有区分例"),
            ("constraint L [A] x", "无法只改这一项"),
            ("applies L [A] y when x", "有区分例"),
        ]:
            q = result(
                model(
                    SIMPLE
                    + """
effect E [A] x changes y
"""
                    + suffix
                )
            )
            self.assertEqual(q["effects"][0]["status"], expect)
        q = result(
            model(
                SIMPLE
                + """
effect E [A] x preserves y"""
            )
        )
        self.assertEqual(q["effects"][0]["status"], "要求不变却有差异")
        self.assertIn("要求不变却有差异/E", q["issues"])

    def test_bank_and_index(self):
        c = index_review(Spec("pierce"))
        self.assertEqual({r["root"] for r in c["linked"]}, {"lesson", "after_hit"})
        self.assertIn("无满足例子/L4", next(t for t in c["linked"] if t["root"] == "lesson")["new"])
        d = compare(Spec("after_hit"), Spec("change"))
        self.assertEqual(
            [r["field"] for r in d["results"] if r["status"] == "同域等价"], ["统计伤害"]
        )
        self.assertEqual(sum(1 for r in d["results"] if r["status"] == "有差异"), 8)
        self.assertTrue(all(r.get("path") for r in d["results"]))
        self.assertFalse(index_review(Spec("group"))["linked"])

    def test_scope_comparison(self):
        orig = model(SIMPLE)
        narrowed = model(
            SIMPLE
            + """
constraint L [A] x"""
        )
        self.assertEqual(compare(orig, narrowed)["excluded"], {"x": "否"})
        field = compare(
            orig,
            model(
                SIMPLE
                + """
applies L [A] y when x"""
            ),
        )["results"][0]
        self.assertEqual((field["status"], field["path"]), ("有差异", ["y"]))
        with self.assertRaises(Invalid):
            compare(
                narrowed,
                model(
                    SIMPLE
                    + """
constraint L [A] !x"""
                ),
            )
        with self.assertRaises(Invalid):
            compare(
                orig,
                model(
                    SIMPLE
                    + """
input z : bool"""
                ),
            )

    def test_single_reading_for_all_examples(self):
        self.assertEqual(len(result(Spec("range_base"))["readings"]["notRuledOut"]), 2)
        ok = result(Spec("range_hint"))
        self.assertEqual(ok["readings"]["notRuledOut"], [{"距离口径": "含八百"}])
        self.assertEqual(ok["status"], "有待确认项")
        self.assertEqual(ok["conditionalIssues"], ["验收不符/E1/受益"])
        conflict = result(Spec("range_trade"))
        self.assertEqual(conflict["status"], "有反例")
        self.assertFalse(conflict["readings"]["notRuledOut"])
        self.assertEqual(conflict["readings"]["core"], ["验收不符/E1/受益", "验收不符/E2/受益"])

    def test_scoped_examples(self):
        a = result(Spec("range_scoped"))
        self.assertEqual(len(a["readings"]["notRuledOut"]), 2)
        self.assertFalse(a["issues"])

    def test_formula_change(self):
        rule = """unit 秒 步
input x : 秒[0..5]
output y : 步[0..20]
convert f [A] 秒 -> 步 * 2 / 1 nearest
rule R [A]
    y = f(x)"""
        d = compare(model(rule), model(rule.replace("* 2", "* 3")))
        self.assertEqual(d["changes"], ["f"])
        self.assertEqual((d["results"][0]["path"], d["results"][0]["input"]), (["y"], {"x": 1}))
