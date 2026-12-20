import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from reqreview.packet import load, pack
from reqreview.review import inspect
from reqreview.spec import SPEC, Spec

from . import ROOT

CLI = ROOT / "scripts" / "review.py"


def command(*args, cwd=None, exe=CLI, code=0):
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"}
    proc = subprocess.run(
        [sys.executable, "-I", "-S", "-X", "utf8", str(exe), *map(str, args)],
        cwd=cwd or ROOT,
        env=env,
        capture_output=True,
        encoding="utf8",
        timeout=50,
        check=False,
    )
    assert proc.returncode == code, (proc.returncode, proc.stdout, proc.stderr)
    assert "Traceback" not in proc.stderr, proc.stderr
    return proc


class Tools(unittest.TestCase):
    def test_strict_modes(self):
        valid = json.loads(command("check", "welcome", "--strict", "--json").stdout)
        self.assertEqual(valid["status"], "范围内未见违反")
        self.assertEqual(valid["finite"]["legal"], 2)
        for name, status in [("conflict", "有反例"), ("ambiguous", "有待确认项")]:
            with self.subTest(name=name):
                x = json.loads(
                    command("check", name, "--fast", "--json", "--strict", code=2).stdout
                )
                self.assertEqual(x["status"], status)
                self.assertNotIn("propertyTests", x)
        x = json.loads(command("regress", "fees", "fees_v2", "--strict", "--json", code=2).stdout)
        self.assertEqual(x["status"], "有反例")

    def test_sample_and_path(self):
        p = json.loads(
            command(
                "check", "double_spend", "--depth", "1", "--seed", "27", "--samples", "80", "--json"
            ).stdout
        )
        self.assertEqual(
            p["propertyTests"]["witness"]["path"], [{"选择": "申请"}, {"选择": "插入技能"}]
        )
        self.assertIsNone(p["bounded"]["checks"]["B17"]["witness"])
        self.assertEqual(len(p["temporal"]["failures"]["违反不变条件/B17"]["path"]), 2)

    def test_friendly_error(self):
        self.assertIn("请补全输入", command("ask", "shield", "伤害类型=真实", code=1).stderr)
        self.assertIn("文件不存在", command("check", "not_here.req", code=1).stderr)
        self.assertIn("skipped", json.loads(command("finite", "rare", code=2).stdout))

    def test_import_real_project_not_builtin(self):
        with tempfile.TemporaryDirectory(prefix="新 项目 ") as f:
            top = Path(f)
            src = (SPEC / "welcome.req").read_text(encoding="utf8")
            (top / "shield.req").write_text(src, encoding="utf8")
            (top / "proposal.req").write_text(
                """spec "独立项目"
import shield
""",
                encoding="utf8",
            )
            command("impact", "proposal.req", cwd=top, code=1)
            (top / "current.list").write_text("shield\n", encoding="utf8")
            x = json.loads(command("impact", "proposal.req", "--json", "--strict", cwd=top).stdout)
            self.assertEqual(x["linked"][0]["title"], Spec("welcome").title)
            self.assertFalse(x["noDeclaredLink"])
            self.assertEqual(
                {p.name for p in top.iterdir()}, {"shield.req", "proposal.req", "current.list"}
            )
            (top / "extra.req").write_text(src, encoding="utf8")
            x = json.loads(
                command("impact", "extra.req", "--strict", "--json", code=2, cwd=top).stdout
            )
            self.assertFalse(x["linked"])
            self.assertEqual(x["noDeclaredLink"], ["shield"])

    def test_source_is_data(self):
        with tempfile.TemporaryDirectory() as f:
            target = Path(f) / "包.txt"
            original = Path(f) / "说明.txt"
            text = """以下是普通材料。
# 模块 shield.req
import fake
"""
            original.write_text(text, encoding="utf8")
            command("pack", "welcome", "--source", original, "--out", target)
            self.assertIn(json.dumps(text, ensure_ascii=False), target.read_text(encoding="utf8"))
            original_bytes = target.read_bytes()
            self.assertEqual(load(target).expand(), Spec("welcome").expand())
            command("pack", "rare", "--out", target, code=1)
            self.assertEqual(target.read_bytes(), original_bytes)

    def test_isolated_reader(self):
        with tempfile.TemporaryDirectory(prefix="最少 文件 ") as f:
            root = Path(f)
            reader = root / "scripts" / "reqreview"
            reader.mkdir(parents=True)
            for file in [
                "__init__.py",
                "terms.py",
                "spec.py",
                "groups.py",
                "finite.py",
                "packet.py",
                "syntax.py",
                "languages.py",
            ]:
                shutil.copyfile(CLI.parent / "reqreview" / file, reader / file)
            exe = reader.parent / "review.py"
            shutil.copyfile(CLI, exe)
            packet = root / "input.txt"
            packet.write_text(pack(Spec("conflict")), encoding="utf8")
            self.assertFalse(list(root.rglob("*.req")))
            x = json.loads(command("finite", packet, cwd=root, exe=exe).stdout)
            self.assertEqual(x["issues"]["冲突/S2/S3"]["count"], 1)
            self.assertIn(
                "完整分析需要", command("check", packet, cwd=root, exe=exe, code=1).stderr
            )

    def test_all_examples_round_trip_and_analysis(self):
        with tempfile.TemporaryDirectory() as f:
            for item in sorted(SPEC.glob("*.req")):
                with self.subTest(name=item.stem):
                    s = Spec(item.stem)
                    file = Path(f) / "review.txt"
                    file.write_text(pack(s), encoding="utf8")
                    reloaded = load(file)
                    self.assertEqual(reloaded.expand(), s.expand())
                    r = inspect(reloaded, False)
                    self.assertNotEqual(r["status"], "检查未完成")

    def test_impact_and_diff(self):
        impact = json.loads(command("impact", "pierce", "--strict", "--json", code=2).stdout)
        self.assertEqual({x["root"] for x in impact["linked"]}, {"lesson", "after_hit"})
        pair = json.loads(command("diff", "after_hit", "change", "--json").stdout)
        self.assertEqual(
            [r["field"] for r in pair["results"] if r["status"] == "同域等价"], ["统计伤害"]
        )
