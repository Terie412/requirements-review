import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from reqreview.logic import Unknown
from reqreview.mutation import decisions, mutate
from reqreview.spec import SPEC, Spec
from reqreview.terms import Invalid

from .test_cli import command
from .test_language import model


class TrialChanges(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory(prefix="变异 测试 ")
        self.addCleanup(temp.cleanup)
        self.project = Path(temp.name)

    def write(self, src):
        p = self.project / "local.req"
        p.write_text(
            """spec "本地项目"
fact A "源自约定。"
"""
            + src,
            encoding="utf8",
        )
        return p

    def test_local_vs_consumer_protection(self):
        local = mutate("delivery", kind="boundary")
        (row,) = local["results"]
        self.assertEqual(row["outcome"], "survived")
        self.assertEqual(row["witness"]["input"], {"已过": 30, "是本人": "是"})
        guarded = mutate("delivery", index=SPEC / "review_lab.list", kind="boundary")
        (row,) = guarded["results"]
        self.assertEqual(row["outcome"], "consumer")
        self.assertEqual(row["checks"][1]["regression"], ["P3"])
        self.assertEqual(row["checks"][1]["paths"], [["pickup", "delivery"]])

    def test_template_edit_only_rewrites_one_source_token(self):
        src = """enum 组 = 甲 | 乙
each 组 input @x2 : int[0..10]
each 组 output @标记 : bool
each 组 rule F3_@ [A]
    @标记 = @x2>=5 # 第4级>=9
case E4
    given 甲x2=5
    expect 甲标记=true"""
        s = model(src)
        edits = list(decisions(s, "t", "all", 1, []))
        self.assertEqual(len(edits), 3)
        (eq,) = [v for v in edits if v.kind == "boundary"]
        self.assertEqual(set(eq.ids), {"F3_甲", "F3_乙"})
        self.assertEqual(eq.apply(s).expand(), s.expand().replace(">=5", ">5"))
        self.assertTrue(all(e.old in (">=", "5") for e in edits))

    def test_durations_and_known_fault_do_not_touch_original_or_assertions(self):
        p = self.write("""input 到期 : bool
output 余时 : int[0..6000]
rule S1 [A]
    余时 = if(到期,0,5000)
case E1
    given 到期=true
    expect 余时=0
""")
        old = p.read_bytes()
        d = mutate(p, kind="number", step=1000, rules=["local.S1"])
        (item,) = [x for x in d["results"] if x["new"] == "4000"]
        self.assertEqual(item["outcome"], "survived")
        self.assertEqual(item["witness"]["after"], 4000)
        self.assertEqual(p.read_bytes(), old)
        p.write_text(
            p.read_text("utf8")
            + """assert G [A] !到期 => 余时==5000
""",
            encoding="utf8",
        )
        q = mutate(p, kind="number", step=1000)
        (item,) = [x for x in q["results"] if x["new"] == "4000"]
        self.assertEqual(item["outcome"], "caught")
        self.assertEqual(item["checks"][0]["regression"], ["G"])
        self.assertEqual(len(list(self.project.iterdir())), 1)

    def test_numeric_shortcut_is_only_positive_evidence(self):
        p = self.write("""input x : int[0..100]
output y : int[0..100]
rule N [A]
    y = if(x==47,8,0)""")
        rows = mutate(p, kind="number")["results"]
        rare = next(r for r in rows if r["old"] == "8" and r["new"] == "7")
        self.assertEqual(rare["witness"]["input"], {"x": 47})
        self.assertEqual(rare["outcome"], "survived")
        p = self.write("""input x : int[0..100]
output y : int[0..500]
rule N [A]
    y = x*3""")
        with patch("reqreview.mutation.compare", side_effect=Unknown("不应需要全域求解")):
            rows = mutate(p, kind="number")["results"]
        self.assertTrue(all(r["outcome"] == "survived" and r["witness"] for r in rows))

    def test_realistic_domains_stop_an_extra_action(self):
        text = """input 已用 : int[0..3]
output 下一段 : int[1..3]
rule R [A]
    下一段 = if(已用<3,已用+1,1)"""
        p = self.write(text)
        (row,) = mutate(p, kind="boundary")["results"]
        self.assertEqual(row["outcome"], "caught")
        self.assertEqual(row["checks"][0]["failure"]["more"]["value"], 4)
        d = mutate(self.write(text.replace("1..3", "0..20000")), kind="boundary")
        self.assertEqual(d["counts"]["survived"], 1)

    def test_equivalent_vs_unreachable(self):
        p = self.write("""input x : int[0..3]
output 得分 : int[0..3]
rule M [A]
    得分 = if(x<1,x,x)""")
        self.assertEqual(mutate(p, kind="boundary")["counts"]["equivalent"], 1)
        p = self.write("""state x : int[0..1] init 0
output 触发 : bool
rule B [A]
    触发 = x>=1
rule S [A]
    next(x) = x""")
        (item,) = mutate(p, kind="boundary")["results"]
        self.assertEqual(item["outcome"], "unreachable")
        self.assertIsNone(item["witness"])

    def test_path_to_first_difference(self):
        p = self.write("""state 时刻 : int[0..5] init 0
rule S [A]
    next(时刻) = min(5,时刻+1)
output 开放 : bool
rule R [A]
    开放 = 时刻>=3""")
        (item,) = mutate(p, kind="boundary")["results"]
        self.assertEqual(item["outcome"], "survived")
        self.assertEqual(item["witness"]["input"], {"时刻": 3})
        self.assertEqual(len(item["witness"]["path"]), 4)

    def test_invalid_changes_and_existing_problems_do_not_count_as_catches(self):
        p = self.write("""input x : int[0..2]
output y : int[0..2]
rule R [A]
    y = x//1""")
        r = mutate(p, kind="number")
        self.assertEqual(r["counts"]["invalid"], 1)
        self.assertEqual(r["status"], "检查未完成")
        o = mutate("conflict", kind="logic")
        self.assertEqual(o["counts"]["uncertain"], o["total"])
        self.assertFalse(o["counts"]["caught"])
        with patch("reqreview.mutation.compare", side_effect=Unknown("超时")):
            r = mutate("delivery", kind="boundary")
        self.assertEqual(r["counts"]["uncertain"], 1)
        self.assertEqual(r["status"], "检查未完成")

    def test_single_input_influence_is_still_checked_for_variants(self):
        p = self.write("""input x : int[0..5]
output 重试 : bool
rule R [A]
    重试 = x>=5
effect I [A] x changes 重试""")
        (item,) = mutate(p, kind="boundary")["results"]
        self.assertEqual(item["outcome"], "caught")
        self.assertEqual(item["checks"][0]["regression"], ["I"])

    def test_conversion_used_in_constraints_cannot_rewrite_its_own_oracle(self):
        p = self.write("""unit 天 点
input 时长 : 天[1..3]
output 积分 : 点[0..20]
convert 翻倍 [A] 天 -> 点 * 2 / 1 floor
constraint L [A] 翻倍(时长)==2
rule R [A]
    积分 = 翻倍(时长)
assert G [A] 积分==翻倍(时长)""")
        report = mutate(p, rules=["翻倍"], kind="number")
        (v,) = [x for x in report["results"] if x["new"] == "3"]
        self.assertEqual(v["outcome"], "caught")
        self.assertEqual(v["checks"][0]["regression"], ["G"])
        self.assertEqual(v["witness"]["input"], {"时长": 1})

    def test_shared_module_need_not_have_its_own_manifest_entry(self):
        (self.project / "delivery.req").write_text(
            Spec("delivery").files["delivery"], encoding="utf8"
        )
        (self.project / "pickup.req").write_text(Spec("pickup").files["pickup"], encoding="utf8")
        index = self.project / "current.list"
        index.write_text("pickup\n", encoding="utf8")
        result = mutate(index, kind="boundary")
        self.assertEqual(result["counts"]["consumer"], 1)
        self.assertEqual(
            [x["root"] for x in result["results"][0]["checks"]], ["delivery", "pickup"]
        )

    def test_batches_tiers_rates_and_exceptions(self):
        all_rows = mutate("levels", kind="number", rules=["J2"])
        self.assertEqual(all_rows["examined"], 6)
        self.assertEqual({r["old"] for r in all_rows["results"]}, {"80", "160", "240"})
        first = mutate("levels", kind="number", rules=["J2"], limit=3)
        rest = mutate("levels", kind="number", rules=["J2"], offset=first["nextOffset"], limit=3)
        self.assertIsNone(rest["nextOffset"])
        self.assertEqual(first["results"] + rest["results"], all_rows["results"])
        self.assertEqual(rest["status"], "检查未完成")
        self.assertEqual(mutate("levels", rules=["加成"])["examined"], 4)
        self.assertTrue(mutate("override", kind="logic", rules=["D2"])["examined"])
        with self.assertRaises(Invalid):
            mutate("levels", rules=["not_a_rule"])

    def test_cli_batch_visibility_and_strict(self):
        partial = command("mutate", "levels", "--limit", "1", "--json", "--strict", code=2)
        self.assertEqual(json.loads(partial.stdout)["nextOffset"], 1)
        done = json.loads(
            command(
                "mutate", SPEC / "review_lab.list", "--kind", "boundary", "--json", "--strict"
            ).stdout
        )
        self.assertEqual(done["counts"]["consumer"], 1)
        self.assertEqual(done["total"], 1)
        self.assertIn(
            "P3",
            command(
                "mutate", "delivery", "--kind", "boundary", "--index", SPEC / "review_lab.list"
            ).stdout,
        )
        self.assertEqual(Spec("delivery").cases[0].given["已过"], 29)
