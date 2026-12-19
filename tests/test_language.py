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
    return Spec("t", sources={"t": "专题 临时测试\n依据 A 人工输入。\n" + text.strip() + "\n"})


def result(s, **kw):
    return inspect(s, False, **kw)


def physical(s, **kwargs):
    assert set(kwargs) == set(s.sources)
    d = {k: s.sources[k].encode(str(v)) for k, v in kwargs.items()}
    assert accepts(s, d)
    p = assess(s, d)
    return {k: ("不适用" if k in p.inactive else s.outputs[k].pretty(p.env.get(k))) for k in s.outputs}


SIMPLE = """输入 x : 判断
结论 y : 判断
规则 R 据 A 当 总是 则 y = x"""


class Grammar(unittest.TestCase):
    def test_illegal_inputs(self):
        bad = [
            "输入 x : 整数",
            "输入 x : 整数[3..1]",
            "状态 z : 判断",
            "输入 z : 判断 初始 是",
            "输入 x : 判断",
            "结论 y : 判断",
            "例子 E 给 x=1 应 y=是",
            "例子 E 给 x=是, x=是 应 y=是",
            "例子 E 给 x=是 应 y=4",
            "规则 B 据 Z 当 总是 则 y = 是",
            "规则 B 据 A 当 总是 则 z = 是",
            "规则 R 据 A 当 总是 则 y = 是",
            "规则 B 据 A 当 总是 则 y = 不存在",
            "规则 B 据 A 当 总是 则 y = 1",
            "规则 B 据 A 当 总是 则 y = y",
            "规则 B 据 A 当 总是 则 y = x.名字",
            "规则 B 据 A 当 总是 则 y = bool(x)",
            "规则 B 据 A 当 总是 则 y = x[0]",
            "限定 K 据 A 要求 y",
            "可达 Q 据 A 要求 y",
            "例外 Ex 据 A 覆盖 不存在 当 总是 则 y = 否",
            "撤下 W 据 A R",
            "引入 ../shield",
            "逐个 错误 规则 x 据 A 当 总是 则 y = 是",
            "输入 是 : 判断",
            "# 模块 t.req",
            "待选 x 据 A : 判断 | 可以吗",
            "合规 Q 据 A 要求 x",
            "影响 E 据 A 只改 y 应能改变 x",
            "假设 R 不能重名",
            "任意动作 启动",
            "输入 x : 体力[0..1]",
            "限定 Q 据 A 要求 1 <= 2 <= 3",
        ]
        for t in bad:
            with self.subTest(t=t), self.assertRaises(Invalid):
                model(SIMPLE + "\n" + t)

    def test_units(self):
        t = "单位 生命 秒\n输入 x : 生命[1..9]\n输入 t : 秒[0..5]\n结论 y : 生命[0..20]\n规则 R 据 A 当 总是 则 y = "
        for f in [
            "t",
            "x+t",
            "t*x",
            "x//0",
            "x//t",
            "x/2",
            "x**2",
            "如果(是, x, t)",
            "绝对值(t)",
            "x % -1",
            "最大(x, t)",
        ]:
            with self.subTest(f=f), self.assertRaises(Invalid):
                model(t + f)
        self.assertFalse(result(model(t + "最小(10, x * 2)"))["issues"])

    def test_rounding(self):
        for mode, expected in [
            ("向上", [-1, 0, 0, 1, 1, 2]),
            ("向下", [-1, -1, 0, 0, 1, 1]),
            ("就近", [-1, 0, 0, 1, 1, 2]),
        ]:
            s = model(f"""单位 甲 乙
输入 x : 甲[-2..3]
结论 y : 乙[-10..10]
换算 折算 据 A 从 甲 到 乙 乘 1 除 2 {mode}
规则 R 据 A 当 总是 则 y = 折算(x)
保证 P 据 A 要求 y <= 2""")
            self.assertEqual([physical(s, x=v)["y"] for v in range(-2, 4)], expected)
            self.assertFalse(result(s)["issues"])

    def test_no_recursive_definitions(self):
        with self.assertRaises(Invalid):
            Spec("a", sources={"a": "专题 甲\n引入 b", "b": "专题 乙\n引入 a"})
        with self.assertRaises(Invalid):
            model(
                "结论 x : 判断\n结论 y : 判断\n规则 R 据 A 当 总是 则 x = y\n规则 S 据 A 当 总是 则 y = x"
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
        t = "输入 x : 整数[-2..0]\n结论 y : 整数[-5..7]\n分档 R 据 A 以 x 取 y = "
        for f in ("1,2", "1,2,3,4"):
            with self.assertRaises(Invalid):
                model(t + f)
        s = model(t + "-5,2,7")
        self.assertFalse(result(s)["issues"])
        self.assertEqual([physical(s, x=i)["y"] for i in (-2, -1, 0)], [-5, 2, 7])

    def test_examples_are_universal(self):
        got = result(model(SIMPLE + "\n输入 z : 判断\n例子 E 给 z=是 应 y=是"))
        self.assertEqual(got["smt"]["issues"]["验收不符/E/y"]["input"], {"x": "否", "z": "是"})

    def test_deferred_is_not_false(self):
        s = model("""输入 x : 判断
结论 a : 判断
结论 b : 判断
待定 Q 据 A 当 总是 问 a | 你选什么？
规则 R 据 A 当 总是 则 b = 非 a
例子 E 给 x=是 应 b=否""")
        self.assertEqual(result(s)["status"], "有待确认项")
        self.assertEqual(physical(s, x="否"), {"a": "未确定", "b": "未确定"})

    def test_partial_does_not_hide_conflict(self):
        s = model("""结论 a : 判断
结论 b : 判断
待定 Q 据 A 当 总是 问 a | 你选什么？
规则 R 据 A 当 总是 则 b = 是
规则 S 据 A 当 总是 则 b = 否
规则 T 据 A 当 a 则 b = 是""")
        self.assertIn("冲突/R/S", result(s)["issues"])

    def test_scope(self):
        s = model(SIMPLE + "\n适用 X 据 A 仅当 x 才问 y\n结论 z : 判断\n规则 Z 据 A 当 总是 则 z = y")
        self.assertIn("引用不适用项/Z", result(s)["issues"])
        self.assertEqual(physical(s, x="否"), {"y": "不适用", "z": "未确定"})

    def test_empty_and_vacuous(self):
        self.assertEqual(result(Spec("empty"))["smt"]["issues"]["空域/"]["more"]["core"], ["X4", "X5"])
        self.assertIn("保证前提不成立/C3", result(Spec("vacuous"))["smt"]["issues"])
        self.assertIn("无满足例子/Q", result(model(SIMPLE + "\n存在 Q 据 A 要求 x != y"))["issues"])

    def test_overrides(self):
        self.assertEqual(result(Spec("override"))["status"], "范围内未见违反")
        s = model(SIMPLE.replace("当 总是", "当 x") + "\n例外 B 据 A 覆盖 R 当 非 x 则 y = 是")
        self.assertIn("例外越界/B/R", result(s)["issues"])
        s = model(SIMPLE + "\n例外 B 据 A 覆盖 R 当 总是 则 y = 否")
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
            ("限定 L 据 A 要求 x", "无法只改这一项"),
            ("适用 L 据 A 仅当 x 才问 y", "有区分例"),
        ]:
            q = result(model(SIMPLE + "\n影响 E 据 A 只改 x 应能改变 y\n" + suffix))
            self.assertEqual(q["effects"][0]["status"], expect)
        q = result(model(SIMPLE + "\n影响 E 据 A 只改 x 不应改变 y"))
        self.assertEqual(q["effects"][0]["status"], "要求不变却有差异")
        self.assertIn("要求不变却有差异/E", q["issues"])

    def test_bank_and_index(self):
        c = index_review(Spec("pierce"))
        self.assertEqual({r["root"] for r in c["linked"]}, {"lesson", "after_hit"})
        self.assertIn("无满足例子/L4", next(t for t in c["linked"] if t["root"] == "lesson")["new"])
        d = compare(Spec("after_hit"), Spec("change"))
        self.assertEqual([r["field"] for r in d["results"] if r["status"] == "同域等价"], ["统计伤害"])
        self.assertEqual(sum(1 for r in d["results"] if r["status"] == "有差异"), 8)
        self.assertTrue(all(r.get("path") for r in d["results"]))
        self.assertFalse(index_review(Spec("group"))["linked"])

    def test_scope_comparison(self):
        orig = model(SIMPLE)
        narrowed = model(SIMPLE + "\n限定 L 据 A 要求 x")
        self.assertEqual(compare(orig, narrowed)["excluded"], {"x": "否"})
        field = compare(orig, model(SIMPLE + "\n适用 L 据 A 仅当 x 才问 y"))["results"][0]
        self.assertEqual((field["status"], field["path"]), ("有差异", ["y"]))
        with self.assertRaises(Invalid):
            compare(narrowed, model(SIMPLE + "\n限定 L 据 A 要求 非 x"))
        with self.assertRaises(Invalid):
            compare(orig, model(SIMPLE + "\n输入 z : 判断"))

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
        rule = "单位 秒 步\n输入 x : 秒[0..5]\n结论 y : 步[0..20]\n换算 f 据 A 从 秒 到 步 乘 2 除 1 就近\n规则 R 据 A 当 总是 则 y = f(x)"
        d = compare(model(rule), model(rule.replace("乘 2", "乘 3")))
        self.assertEqual(d["changes"], ["f"])
        self.assertEqual((d["results"][0]["path"], d["results"][0]["input"]), (["y"], {"x": 1}))
