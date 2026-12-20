"""Exercise the published examples as actual specifications and business scenarios."""

import re
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from tempfile import TemporaryDirectory

from reqreview.packet import load
from reqreview.portfolio import index_review
from reqreview.spec import SPEC, Spec

from . import ROOT
from .test_language import model, physical, result


class Documentation(unittest.TestCase):
    def test_switch_language_within_the_same_document(self):
        languages = {"zh": "中文", "en": "English", "ja": "日本語", "ko": "한국어"}
        for lang in languages:
            suffix = "" if lang == "zh" else "." + lang
            home = "README" + suffix + ".md"
            guide = f"references/guide.{lang}.md"
            for filename, is_home in [(home, True), (guide, False)]:
                with self.subTest(doc=filename):
                    text = (ROOT / filename).read_text(encoding="utf8")
                    nav = text.split("\n\n", 2)[1]
                    entries = re.findall(r"\[([^]]+)\]\(([^)]+)\)", nav)
                    expected = []
                    for other, label in languages.items():
                        if other == lang:
                            continue
                        overview = "README.md" if other == "zh" else f"README.{other}.md"
                        expected.append((label, overview if is_home else f"guide.{other}.md"))
                    self.assertCountEqual(entries, expected)
                    self.assertNotIn(languages[lang], nav)
                    self.assertIn("](" + (guide if is_home else "../" + home) + ")", text)
            svg = f"assets/review-flow{suffix}.svg"
            self.assertIn(f'src="{svg}"', (ROOT / home).read_text(encoding="utf8"))
            image = ET.parse(ROOT / svg).getroot()
            self.assertEqual(
                image.get("{http://www.w3.org/XML/1998/namespace}lang").split("-")[0], lang
            )
            self.assertEqual(len(image.findall(".//{http://www.w3.org/2000/svg}text")), 9)

    def test_links_and_examples(self):
        for doc in [
            ROOT / "SKILL.md",
            *ROOT.glob("README*.md"),
            *(ROOT / "references").glob("*.md"),
        ]:
            text = doc.read_text(encoding="utf8")
            for link in re.findall(r"\]\(([^)]+)\)", text):
                if link.startswith(("https://", "#")):
                    continue
                dst = (doc.parent / link.split("#")[0]).resolve()
                self.assertTrue(dst.is_relative_to(ROOT) and dst.exists(), (doc, link))
            for fragment in re.findall(r"\x60{3}text\n(.*?)\n\x60{3}", text, re.S):
                if fragment.startswith("spec "):
                    records = {
                        f.stem: f.read_text(encoding="utf-8-sig") for f in SPEC.glob("*.req")
                    }
                    self.assertIn(fragment.strip(), [text.strip() for text in records.values()])
                    snap = Spec("article", sources={**records, "article": fragment})
                    self.assertTrue(snap.outputs or snap.criteria)

    def test_business_question_and_registered_claim(self):
        actual = Spec("reward_translation")
        self.assertFalse(result(actual)["issues"])
        for doubled in ("是", "否"):
            values = dict(任务完成="是", 今天已领="否", 双倍日=doubled, 发放成功="否")
            before = physical(actual, **values)
            after = physical(Spec("reward"), **values)
            self.assertEqual((before["本次到账"], before["之后记为已领"]), (0, "是"))
            self.assertEqual((after["本次到账"], after["之后记为已领"]), (0, "否"))

    def test_shared_modules_and_scope(self):
        before = Spec("after_hit")
        after = Spec("change")
        kwargs = dict(
            伤害类型="真实", 护盾类型="实盾", 伤害值=80, 现有盾值=50, 当前生命=60, 有免死保护="是"
        )
        v1, v2 = (physical(spec, **kwargs) for spec in [before, after])
        self.assertEqual([v1["受击后生命"], v2["受击后生命"]], [30, 1])
        self.assertEqual([v1["触发免死"], v2["触发免死"]], ["否", "是"])
        self.assertEqual([v1["统计伤害"], v2["统计伤害"]], [80, 80])
        kwargs["有免死保护"] = "否"
        self.assertEqual(physical(after, **kwargs)["有回复资格"], "否")
        self.assertIn("无满足例子/L4", result(Spec("full_review"))["issues"])

    def test_replay_merged_packets(self):
        packets = {}
        index_review(Spec("pierce"), packets=packets)
        with TemporaryDirectory() as tmp:
            for name, data in packets.items():
                f = Path(tmp) / (name + ".txt")
                f.write_text(data, encoding="utf8")
                self.assertIn("验收不符/E2/允许吸收", result(load(f))["issues"])

    def test_no_fallback_after_mismatched_import(self):
        src = Spec("pierce").files.copy()
        src["shield"] = src["shield"].replace("只允许实盾", "仅允许实盾")
        report = index_review(Spec("pierce", sources=src))
        self.assertEqual(report["status"], "检查未完成")
        self.assertTrue(all(x["after"] == "无法合并" for x in report["linked"]))

    def test_hard_problem_and_timed_limit(self):
        number = physical(Spec("levels"), 技能等级=2, 物攻=101)
        self.assertEqual(number["此次回复"], 214)
        issue = result(Spec("typo"))["smt"]["issues"]["数值越界/S6"]
        self.assertEqual(issue["more"]["value"], -1)
        self.assertEqual((issue["input"]["伤害值"], issue["input"]["现有盾值"]), (7351, 4289))

    def test_no_hidden_reject_by_term_overlap(self):
        x = result(
            model("""input x : bool
output y : bool
rule R [A]
    y = x
rule S [A]
    y = x""")
        )
        self.assertEqual(x["status"], "范围内未见违反")
        self.assertEqual(x["smt"]["issues"]["同值重叠/R/S"]["count"], 2)
