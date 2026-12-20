import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from reqreview.audit import audit, trace
from reqreview.packet import material_id, pack
from reqreview.spec import SPEC, Spec
from reqreview.terms import Invalid

from .test_cli import command
from .test_language import model


class Authoring(unittest.TestCase):
    def test_declared_range_is_not_a_derived_fact(self):
        s = model("""input 已用 : int[0..3]
output 下一段 : int[0..20000]
rule R [A]
    下一段 = if(已用<3,已用+1,1)""")
        before = s.expand()
        report = audit(s)
        (item,) = report["wideRanges"]
        self.assertEqual(item["computed"], [1, 3])
        self.assertEqual(item["declared"], [0, 20000])
        self.assertEqual(s.expand(), before)
        self.assertEqual(report["fields"][-1]["checks"], [])
        self.assertFalse(audit(Spec("levels"))["wideRanges"])

    def test_prompt_for_scope_never_filters_the_shared_topic(self):
        src = """scope "余额必须为正数。"
input 余额 : int[0..10]
output 有效 : bool
rule R [A]
    有效 = 余额>0"""
        self.assertEqual(audit(model(src))["scopeQuestions"][0]["input"]["余额"], 0)
        for suffix in ("constraint L [A] 余额>0", "applies P [A] 有效 when 余额>0"):
            self.assertFalse(audit(model(src + "\n" + suffix))["scopeQuestions"])

    def test_observer_dependency_and_units(self):
        s = model("""input 时长 : int[0..10]
output 剩余 : int[0..10]
output 过期 : bool
rule R1 [A]
    剩余 = 10-时长
rule R2 [A]
    过期 = 剩余==0
case E
    given 时长=10
    expect 过期=true""")
        all_fields = {x["name"]: x for x in audit(s)["fields"]}
        self.assertEqual(all_fields["剩余"]["checks"], ["E"])
        self.assertTrue(all_fields["时长"]["hints"])

    def test_review_packet_includes_no_solution(self):
        s = Spec("delivery")
        text = (SPEC / "delivery_source.txt").read_text("utf-8")
        payload = pack(s, text)
        self.assertIn(material_id(s, text), payload)
        self.assertNotIn("第四次提醒请求", payload)
        data = audit(s, SPEC / "delivery_source.txt", SPEC / "delivery_review.json")
        self.assertEqual(data["trace"]["findings"], [3])
        self.assertFalse(data["trace"]["missingIds"])
        self.assertFalse(data["trace"]["missingLines"])
        self.assertEqual(data["trace"]["source"][1]["items"], [2])
        self.assertEqual(data["status"], "有待确认项")

    def test_trace_material_changes_and_missing_links(self):
        spec = Spec("pickup")
        original = "第一句\n\n第二句"
        d = material_id(spec, original)
        data = dict(
            digest=d,
            items=[
                dict(lines=[1], refs=["P2", "D3"], verdict="对应", note="核对同一条件"),
                dict(lines=[], refs=[], verdict="背景", note="仅阅读"),
            ],
        )
        table = trace(spec, original, data)
        self.assertEqual(table["missingLines"], [3])
        self.assertEqual(set(table["missingIds"]), {"P1", "P3"})
        self.assertEqual(next(v for v in table["clauses"] if v["id"] == "D3")["items"], [1])
        mutated = Spec(
            "pickup",
            sources={**spec.files, "delivery": spec.files["delivery"].replace("<=30", "<30")},
        )
        for s, raw in [(mutated, original), (spec, original + "！")]:
            with self.assertRaises(Invalid):
                trace(s, raw, data)
        for bad in [
            dict(lines=[2]),
            dict(lines=[True]),
            dict(refs=["no_id"]),
            dict(verdict="遗漏"),
            dict(verdict="背景"),
            dict(note=""),
            dict(lines=[]),
        ]:
            with self.subTest(bad=bad), self.assertRaises(Invalid):
                trace(spec, original, dict(digest=d, items=[{**data["items"][0], **bad}]))

    def test_background_metadata_does_not_close_gaps(self):
        s = Spec("delivery")
        note = {"verdict": "背景", "refs": [], "lines": [], "note": "只读了材料"}
        tr = trace(s, "原文", {"digest": material_id(s, "原文"), "items": [note]})
        self.assertEqual(tr["missingLines"], [1])
        self.assertIn("D3", tr["missingIds"])

    def test_cli_refuses_broken_review_and_never_claims_an_ai_pass(self):
        src = SPEC / "delivery_source.txt"
        data = json.loads(
            command("audit", "delivery", "--source", src, "--json", "--strict", code=2).stdout
        )
        self.assertFalse(data["trace"]["received"])
        self.assertEqual(data["trace"]["missingLines"], [1, 2, 3])
        command("audit", "delivery", "--review", SPEC / "delivery_review.json", code=1)
        with TemporaryDirectory() as f:
            path = Path(f) / "review.json"
            for bad in ('{"items":[],"items":[]}', "null", "not json"):
                path.write_text(bad, encoding="utf8")
                command("audit", "delivery", "--source", src, "--review", path, code=1)
