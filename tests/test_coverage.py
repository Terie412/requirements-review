import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from reqreview.coverage import cover_topic, coverage
from reqreview.observations import batch
from reqreview.packet import topics
from reqreview.spec import SPEC, Spec
from reqreview.terms import Invalid

from .test_cli import command
from .test_language import model


def goals(r, kind, status=None):
    return [
        g for g in r["goals"] if g["category"] == kind and (not status or g["status"] == status)
    ]


class ObservationCoverage(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory(prefix="观测 ")
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)

    def log(self, rows):
        file = self.folder / "rows.json"
        file.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf8")
        return file

    def test_two_sides_dont_cover_a_boundary(self):
        d = coverage("delivery", observations=SPEC / "delivery_observations.json")
        self.assertEqual(d["source"], "observations")
        self.assertEqual(d["summary"]["boolean"]["covered"], 2)
        self.assertEqual(d["booleanFields"]["both"], 1)
        self.assertEqual(d["summary"]["boundaries"]["covered"], 2)
        self.assertEqual(d["summary"]["boundaries"]["feasible"], 3)
        (missing,) = goals(d["topics"][0], "boundaries", "missing")
        self.assertEqual(missing["input"], {"是本人": "是", "已过": 30})
        self.assertEqual(missing["result"], "是")
        self.assertEqual(coverage("delivery")["summary"], d["summary"])

    def test_nearest_grid_and_short_circuit(self):
        s = model("""input 命中 : bool
input 时刻 : int[0..5100]
constraint X [A] 时刻%25==0
output 触发 : bool
rule R [A]
    触发 = 命中 && 时刻<5000
case E
    given 时刻=5000, 命中=false
    expect 触发=false""")
        r = cover_topic(s, None, False)
        self.assertEqual(
            {v["value"] for v in goals(r, "boundaries", "missing")}, {4975, 5000, 5025}
        )
        self.assertTrue(all(v["input"]["命中"] == "是" for v in goals(r, "boundaries", "missing")))
        self.assertTrue(goals(r, "conditions", "missing"))
        self.assertTrue(goals(r, "conditions", "covered"))

    def test_partial_examples_do_not_manufacture_hits(self):
        s = model("""input 人数 : int[0..3]
input 可用 : bool
output 请求 : bool
rule R [A]
    请求 = 人数>=2 || 可用
case E
    given 可用=true
    expect 请求=true""")
        r = cover_topic(s, None, False)
        self.assertEqual(len(goals(r, "boolean", "covered")), 1)
        self.assertEqual(len(goals(r, "boundaries", "covered")), 0)
        self.assertEqual(len(goals(r, "boundaries", "missing")), 3)

    def test_tiers_constant_results_and_applicability(self):
        r = cover_topic(Spec("levels"), None, False)
        self.assertEqual(len(goals(r, "tiers", "missing")), 3)
        r = cover_topic(
            model("""output 非空 : bool
rule R [A]
    非空 = true"""),
            None,
            False,
        )
        self.assertEqual(len(goals(r, "boolean", "infeasible")), 1)
        self.assertEqual(goals(r, "boolean", "missing")[0]["input"], {})
        r = cover_topic(Spec("mark"), None, False)
        self.assertTrue(
            any(g["name"] == "不适用" and g["status"] == "covered" for g in goals(r, "conditions"))
        )
        self.assertEqual(len(goals(r, "boolean", "covered")), 1)

    def test_repeated_input_one_sided_and_independent_recomputation(self):
        row = {
            "topic": "delivery",
            "given": {"是本人": True, "已过": 30},
            "measured": {"可以开柜": True},
            "calculated": {"可以开柜": False},
        }
        out = coverage("delivery", observations=self.log([row, row, row]))
        obs = out["observations"]
        self.assertEqual(
            (obs["records"], obs["distinctInputs"], obs["uniqueComparisons"]), (3, 1, 1)
        )
        self.assertEqual(out["differences"], [])
        self.assertEqual(out["booleanFields"]["oneSided"], 1)
        self.assertEqual(
            out["topics"][0]["booleanFields"]["oneSided"], [dict(field="可以开柜", missing="否")]
        )
        (missing,) = goals(out["topics"][0], "boolean", "missing")
        self.assertEqual(missing["result"], "否")
        other = {**row, "measured": {"可以开柜": False}}
        out = coverage("delivery", observations=self.log([other]))
        self.assertEqual(out["summary"]["fields"]["covered"], 0)
        self.assertEqual(out["differences"][0]["expected"], "是")
        self.assertEqual(out["status"], "有反例")

    def test_concrete_edges_require_post_state(self):
        src = """spec "计时"
fact A "只前进一步。"
state 当前 : int[0..3] init 0
output 到点 : bool
rule T [A]
    next(当前) = min(2,当前+1)
rule D [A]
    到点 = 当前>=2
"""
        file = self.folder / "counter.req"
        file.write_text(src, encoding="utf8")
        log = [
            {"given": {"当前": 0}, "measured": {"到点": False}},
            {"given": {"当前": 1}, "measured": {"后当前": 2}},
            {"given": {"当前": 3}, "measured": {"到点": True, "后当前": 2}},
        ]
        r = coverage(file, observations=self.log(log))["topics"][0]
        self.assertEqual(r["excluded"], [3])
        self.assertEqual(r["transitions"]["reachable"], 3)
        self.assertEqual(r["transitions"]["covered"], 1)
        self.assertEqual(r["transitions"]["feasible"], 3)
        (missing,) = goals(r, "boolean", "missing")
        self.assertEqual(len(missing["path"]), 3)
        self.assertEqual(missing["input"], {"当前": 2})
        self.assertEqual(goals(r, "boundaries", "infeasible")[0]["name"].split()[-1], "当前>2")

    def test_unknown_and_budget_are_not_passes(self):
        p = self.folder / "large.req"
        p.write_text(
            """spec "时钟"
fact A "计数。"
state 点数 : int[0..1] init 0
input 序号 : int[0..30000]
rule R [A]
    next(点数) = 点数
""",
            encoding="utf8",
        )
        d = coverage(p)
        self.assertFalse(d["complete"])
        self.assertEqual(d["status"], "检查未完成")
        self.assertGreater(d["summary"]["successors"]["unknown"], 0)
        self.assertEqual(coverage("select_any")["status"], "检查未完成")
        self.assertEqual(coverage("ambiguous")["status"], "有待确认项")

    def test_real_batch_formats_and_order(self):
        data = [
            dict(topic="pickup", given={"是本人": True, "已过": 30}),
            dict(topic="delivery", given={"是本人": "是", "已过": "30"}),
            dict(topic="pickup", given={"是本人": False, "已过": 0}),
        ]
        p = self.log(data)
        index = SPEC / "review_lab.list"
        out = json.loads(command("batch", index, p).stdout)
        self.assertEqual([r["topic"] for r in out["rows"]], ["pickup", "delivery", "pickup"])
        self.assertEqual(out["rows"][0]["calculated"]["需要人工核验"], "否")
        self.assertEqual(out["rows"][0]["measured"], {})
        self.assertIn("需要人工核验", out["rows"][0]["unmeasured"])
        self.assertEqual(out["rows"][1]["rules"]["可以开柜"], ["D3"])
        self.assertEqual(coverage(index)["summary"]["fields"]["feasible"], 2)
        self.assertEqual(coverage(index, imports=True)["summary"]["fields"]["feasible"], 3)
        command("coverage", index, "--observations", p, code=1)

    def test_unknown_measurements_are_distinct_from_mismatches(self):
        r = {"given": {"护盾类型": "普通盾", "伤害类型": "真实"}, "measured": {"允许吸收": "否"}}
        out = coverage("ambiguous", observations=self.log([r]))
        self.assertTrue(out["differences"][0]["unknown"])
        self.assertEqual(out["observations"]["mismatches"], 0)

    def test_malformed_records_do_not_count(self):
        row = dict(given={"是本人": True, "已过": 1}, measured={"可以开柜": True})
        for invalid in [
            None,
            [],
            [dict(topic="wrong", **row)],
            [dict(given={"是本人": True})],
            [dict(given={"是本人": 1, "已过": True})],
            [dict(given={"已过": 1.2, "是本人": True})],
            [{**row, "measured": {"可以开柜": 0}}],
            [{**row, "measured": {"其他项": True}}],
        ]:
            with self.subTest(data=invalid), self.assertRaises(Invalid):
                batch(topics("delivery"), self.log(invalid))

    def test_cli_coverage_json(self):
        x = json.loads(command("coverage", "delivery", "--json", "--strict", code=2).stdout)
        self.assertEqual(x["summary"]["boundaries"]["covered"], 2)
        self.assertIn("30", command("coverage", "delivery").stdout)
