import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from reqreview.changes import replace_review
from reqreview.portfolio import index_review
from reqreview.spec import Spec
from reqreview.terms import Invalid

from .test_cli import command


class WholeModule(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory(prefix="旧版 与 新版 ")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.old = self.root / "rate.req"
        self.new = self.root / "candidate" / "rate.req"
        self.new.parent.mkdir()
        base = """专题 提现
输入 金额 : 整数[1..100]
依据 A 约定。
结论 达标 : 判断
规则 O 据 A 当 总是 则 达标 = 金额>=30
"""
        self.old.write_text(base, encoding="utf8")
        self.new.write_text(base.replace(">=30", ">30"), encoding="utf8")
        self.mid = self.root / "bridge.req"
        self.mid.write_text("专题 中间层\n引入 rate\n", encoding="utf8")
        self.consumer = self.root / "user.req"
        self.consumer.write_text(
            "专题 奖励\n引入 bridge\n例子 E 给 金额=30 应 达标=是\n", encoding="utf8"
        )
        (self.root / "other.req").write_text(base, encoding="utf8")
        self.index = self.root / "current.list"
        self.index.write_text("user\nother\n", encoding="utf8")

    def test_nested_uses_and_undeclared_relationship(self):
        paths = {f: f.read_bytes() for f in self.root.rglob("*") if f.is_file()}
        d = json.loads(command("change", self.old, self.new, "--json", "--strict", code=2).stdout)
        self.assertTrue(d["indexed"])
        self.assertEqual(d["noDeclaredLink"], ["other"])
        self.assertEqual(d["failures"], ["user"])
        users = {r["root"]: r for r in d["linked"]}
        self.assertEqual(users["user"]["paths"], [["user", "bridge", "rate"]])
        self.assertEqual(users["user"]["regression"]["contracts"][0]["outcome"], "新增违反")
        self.assertEqual(users["rate"]["delta"]["results"][0]["input"], {"金额": 30})
        self.assertEqual(paths, {f: f.read_bytes() for f in self.root.rglob("*") if f.is_file()})

    def test_frozen_legacy_even_if_new_example_deleted(self):
        r = replace_review("fees", "fees_v2")
        self.assertEqual(r["status"], "有反例")
        old = r["linked"][0]
        self.assertEqual(old["after"]["status"], "范围内未见违反")
        t = next(v for v in old["regression"]["contracts"] if v["id"] == "T1")
        self.assertEqual((t["change"], t["outcome"]), ("删除", "新增违反"))

    def test_mapping_failure_cannot_pass(self):
        self.new.write_text(self.new.read_text("utf8").replace("金额", "总额"), encoding="utf8")
        r = replace_review(self.old, self.new)
        self.assertEqual(r["status"], "检查未完成")
        self.assertEqual(set(r["incomplete"]), {"rate", "user"})

    def test_missing_index_and_mixed_baselines(self):
        self.index.rename(self.index.with_suffix(".old"))
        r = replace_review(self.old, self.new)
        self.assertFalse(r["indexed"])
        self.assertEqual(r["status"], "有待确认项")
        other = self.new.parent / "current.list"
        other.write_text("rate\n", encoding="utf8")
        with self.assertRaises(Invalid):
            replace_review(self.old, self.new, other)

    def test_changed_import_also_affects_sibling(self):
        root = self.new.parent / "bridge.req"
        root.write_text(self.mid.read_text("utf8"), encoding="utf8")
        (self.root / "sibling.req").write_text(
            "专题 另一入口\n引入 rate\n例子 X 给 金额=30 应 达标=是\n", encoding="utf8"
        )
        self.index.write_text("sibling\nuser\n", encoding="utf8")
        r = replace_review(self.mid, root)
        self.assertEqual(set(r["failures"]), {"user", "sibling"})
        self.assertEqual(r["changedModules"], ["rate"])
        self.assertEqual(r["status"], "有反例")

    def test_incremental_proposal_checks_old_promises(self):
        r = index_review(Spec("pierce"))
        self.assertEqual({x["root"] for x in r["linked"]}, {"after_hit", "lesson"})
        self.assertTrue(all(x["regression"]["status"] == "有反例" for x in r["linked"]))
        with self.assertRaises(Invalid):
            replace_review("shield", "pierce")
