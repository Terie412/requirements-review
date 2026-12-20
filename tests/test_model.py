import unittest

from reqreview.finite import accepts, assess
from reqreview.sampling import branch_samples, properties
from reqreview.spec import SPEC, Spec
from reqreview.terms import Invalid
from reqreview.timecheck import bounded, explore, invariant_errors, successor

from .test_language import model, result


class Paths(unittest.TestCase):
    def test_safety(self):
        for name, k, n in [
            ("double_spend", "B17", 2),
            ("chest_lost", "P4", 4),
            ("time_bug", "T11", 5),
        ]:
            s = Spec(name)
            data = result(s)
            a = data["temporal"]["failures"]["违反不变条件/" + k]
            self.assertEqual(len(a["path"]), n)
            self.assertIsNone(bounded(s, n - 1)["checks"][k]["witness"])
            self.assertEqual(bounded(s, n)["checks"][k]["witness"], n)
            p = s.initial
            for t in a["path"]:
                self.assertEqual(s.pretty(p), t["before"])
                d = {k: s.inputs[k].encode(str(v)) for k, v in t["event"].items()}
                self.assertTrue(accepts(s, {**p, **d}))
                p = successor(s, assess(s, {**p, **d}))
                self.assertEqual(s.pretty(p), t["after"])
            self.assertIn(k, invariant_errors(s, p))

    def test_unreachable(self):
        for name, k in [
            ("reserve", "B17"),
            ("chest", "P4"),
            ("time_claim", "T11"),
            ("time_fix", "T11"),
        ]:
            x = result(Spec(name))
            self.assertTrue(x["temporal"]["complete"])
            self.assertFalse(x["issues"])
            self.assertIn("违反不变条件/" + k, x["smt"]["issues"])

    def test_safety_is_not_eventual_success(self):
        r = explore(Spec("chest_stuck"))
        self.assertIn("目标不可达/P5", r["failures"])
        self.assertNotIn("违反不变条件/P4", r["failures"])
        self.assertIn("无后继/终点", explore(Spec("chest_dead"))["failures"])

    def test_liveness(self):
        for m, good, key in [("loop", "promise", "P14"), ("reflect_loop", "reflection", "End")]:
            cyc = explore(Spec(m))["failures"]["承诺未兑现/" + key]["cycle"]
            self.assertTrue(cyc)
            self.assertEqual(cyc[0]["before"], cyc[-1]["after"])
            self.assertNotIn("承诺未兑现/" + key, explore(Spec(good))["failures"])

    def test_initial_state(self):
        s = model("""state x : bool init false
rule R [A]
    next(x) = true
always Q [A] x""")
        r = result(s)
        self.assertEqual(r["bounded"]["checks"]["Q"]["witness"], 0)
        self.assertEqual(r["temporal"]["failures"]["违反不变条件/Q"]["path"], [])

    def test_limits_fail_visible(self):
        r = result(Spec("reserve"), limit=1)
        self.assertEqual(r["status"], "检查未完成")
        r = result(Spec("double_spend"), limit=1)
        self.assertIn("违反不变条件/B17", r["issues"])
        self.assertFalse(explore(Spec("reserve"), 5)["complete"])

    def test_unwritten_transition(self):
        s = model(
            """state x : bool init false
pending Q [A] when true ask next(x) "以后是否变化？"
reachable E [A] x"""
        )
        r = result(s)
        self.assertEqual(r["status"], "检查未完成")
        self.assertFalse(r["temporal"]["complete"])
        self.assertNotIn("目标不可达/E", r["issues"])

    def test_dead_end_without_response(self):
        s = model(
            """state x : bool init false
constraint L [A] !x
rule R [A]
    next(x) = true
eventually Q [A] when x then !x"""
        )
        r = explore(s)["failures"]
        self.assertIn("无后继/终点", r)
        self.assertEqual(r["承诺未兑现/Q"]["cycle"], [])

    def test_time_alternatives(self):
        v = result(Spec("deadline"))["variants"][0]
        self.assertEqual(len(v["differences"]), 4)
        self.assertEqual({r["input"]["死亡毫秒"] for r in v["differences"]}, {3000})

    def test_rare_point(self):
        s = Spec("rare")
        u = result(s)
        self.assertEqual(
            u["smt"]["issues"]["违反保证/I1"]["input"], {"甲方承担": 550057, "乙方承担": 549920}
        )
        self.assertIn("skipped", u["finite"])
        self.assertFalse(branch_samples(s)["issues"])
        self.assertIsNone(properties(s, 80, 27)["witness"])

    def test_temporal_no_changing_reading(self):
        with self.assertRaises(Invalid):
            model(
                """state x : bool init false
enum 口径 = 甲 | 乙
option 版本 [A] : 口径 "选谁"
rule R [A]
    next(x) = 版本 == 甲"""
            )

    def test_no_reserved_actions(self):
        for f in SPEC.glob("*.req"):
            txt = f.read_text(encoding="utf8")
            self.assertNotRegex(
                txt,
                r"(?i)(?:res://|godot|unityengine|gdscript|uobject|_physics_process|\.(?:gd|cs|tscn)\b)",
            )
