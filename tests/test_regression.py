"""These assertions are frozen independently of the candidate's own tests."""

import unittest

from reqreview.regression import regress
from reqreview.spec import Spec
from reqreview.terms import Invalid
from reqreview.timecheck import explore

from .test_language import SIMPLE, model, physical, result


def by_id(data):
    return {r["id"]: r for r in data["contracts"]}


class FrozenChecks(unittest.TestCase):
    def test_deleted_test_still_fails(self):
        fixed = Spec("fees_v2")
        self.assertFalse(result(fixed)["issues"])
        data = regress(Spec("fees"), fixed)
        self.assertEqual(data["status"], "有反例")
        x = by_id(data)
        self.assertEqual(x["I1"]["outcome"], "仍满足")
        self.assertEqual((x["T1"]["change"], x["T1"]["outcome"]), ("删除", "新增违反"))
        w = x["T1"]["after"]["evidence"][0]
        self.assertEqual(
            (w["input"]["标价"], w["more"]["expected"], w["more"]["actual"]), (100, 95, 96)
        )

    def test_changed_expected_answer(self):
        v1 = model(SIMPLE + "\n例子 E 给 x=是 应 y=是")
        v2 = model(SIMPLE.replace("= x", "= 非 x") + "\n例子 E 给 x=是 应 y=否")
        self.assertFalse(result(v2)["issues"])
        row = by_id(regress(v1, v2))["E"]
        self.assertEqual((row["change"], row["outcome"]), ("改写", "新增违反"))

    def test_deleted_but_still_holds(self):
        x = regress(model(SIMPLE + "\n例子 E 给 x=是 应 y=是"), model(SIMPLE))
        self.assertEqual(by_id(x)["E"]["outcome"], "仍满足")
        self.assertEqual(x["status"], "有待确认项")
        self.assertEqual(regress(model(SIMPLE), model(SIMPLE))["status"], "有待确认项")

    def test_preserve_scope_loss(self):
        text = SIMPLE + "\n例子 E 给 x=是 应 y=是"
        baseline = model(text)
        now = model(text + "\n限定 L 据 A 要求 非 x")
        report = regress(baseline, now)
        self.assertEqual(report["removedInput"], {"x": "是"})
        self.assertEqual(by_id(report)["E"]["outcome"], "现未决")
        self.assertEqual(report["status"], "有待确认项")
        self.assertEqual(regress(now, baseline)["addedInput"], {"x": "是"})

    def test_legacy_breakage_is_distinct(self):
        baseline = model(SIMPLE + "\n例子 E 给 x=否 应 y=是")
        self.assertEqual(by_id(regress(baseline, baseline))["E"]["outcome"], "原有违反")

    def test_no_silent_remapping(self):
        old = model(SIMPLE + "\n保证 Q 据 A 要求 y == x")
        with self.assertRaises(Invalid):
            regress(old, model(SIMPLE.replace("y", "z")))
        with self.assertRaises(Invalid):
            regress(old, model(SIMPLE + "\n输入 b : 判断"))
        with self.assertRaises(Invalid):
            regress(old, model(SIMPLE + "\n依据 Q 新的需求。"))
        with self.assertRaises(Invalid):
            regress(Spec("select_any"), Spec("select_only"))

    def test_freeze_conversion_semantics(self):
        src = """单位 天 点
输入 d : 天[1..3]
结论 p : 点[0..30]
换算 倍率 据 A 从 天 到 点 乘 2 除 1 向下
规则 R 据 A 当 总是 则 p = 倍率(d)
保证 G 据 A 要求 p == 倍率(d)"""
        before = model(src)
        after = model(src.replace("乘 2", "乘 3"))
        self.assertFalse(result(after)["issues"])
        self.assertEqual(by_id(regress(before, after))["G"]["outcome"], "新增违反")

    def test_freeze_impact_and_existence(self):
        s = model(SIMPLE + "\n影响 K 据 A 只改 x 应能改变 y\n存在 E 据 A 要求 y")
        changed = model(SIMPLE.replace("= x", "= 否"))
        checks = by_id(regress(s, changed))
        self.assertEqual([checks[k]["outcome"] for k in ("K", "E")], ["新增违反"] * 2)

    def test_temporal_promises(self):
        for a, b, k in [
            ("reserve", "double_spend", "B17"),
            ("promise", "loop", "P14"),
            ("chest", "chest_stuck", "P5"),
        ]:
            with self.subTest(k=k):
                claim = by_id(regress(Spec(a), Spec(b)))[k]
                self.assertEqual(claim["outcome"], "新增违反")
                self.assertTrue(claim["after"]["evidence"])

    def test_two_wrong_transcriptions(self):
        bad, ok = Spec("cancel"), Spec("cancel_fixed")
        self.assertFalse(result(bad)["issues"])
        self.assertFalse(result(ok)["issues"])
        for time, price, want, was in [(30, 100, 100, 80), (15, 101, 81, 80), (1, 1, 1, 0)]:
            givens = {"申请人": "客户", "提前时间": time, "实付": price}
            self.assertEqual(physical(ok, **givens)["应退"], want)
            self.assertEqual(physical(bad, **givens)["应退"], was)
        self.assertEqual(regress(bad, ok)["status"], "范围内未见违反")
        self.assertEqual(
            {r["id"] for r in regress(ok, bad)["contracts"] if r["outcome"] == "新增违反"},
            {"E4", "E5", "E6", "G3"},
        )

    def test_long_finite_path(self):
        s = model("""状态 t : 整数[0..4096] 初始 0
规则 D 据 A 当 总是 则 后t = 最小(t + 1, 4096)
可达 G 据 A 要求 t == 4096
始终 I 据 A 要求 t < 4096""")
        graph = explore(s)
        self.assertTrue(graph["complete"])
        self.assertEqual(graph["reachable"], 4097)
        self.assertEqual(len(graph["failures"]["违反不变条件/I"]["path"]), 4096)
