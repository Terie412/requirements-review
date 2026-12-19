"""Small regression cases for the published feasibility examples. No engine or device required."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from reqreview.coverage import coverage
from reqreview.feasibility import feasibility
from reqreview.packet import load
from reqreview.spec import Spec
from reqreview.terms import Invalid

from . import ROOT
from .test_cli import command

EX = ROOT / "assets" / "feasibility"


def source(name):
    return (EX / name).read_text(encoding="utf8")


def profile(spec, text, catalog=None):
    with TemporaryDirectory() as folder:
        file = Path(folder) / "profile.toml"
        file.write_text(text, encoding="utf8")
        extra = []
        if catalog:
            path = Path(folder) / "catalog.toml"
            path.write_text(catalog, encoding="utf8")
            extra.append(path)
        return feasibility(spec, file, extra)


class Feasibility(unittest.TestCase):
    def test_decision_and_message_order(self):
        doc = source("click.toml")
        s = load(EX / "click.req")
        r = profile(s, doc)
        self.assertEqual(r["spec"]["status"], "范围内未见违反")
        a, b = r["checks"]
        self.assertEqual([x["answer"] for x in a["worlds"]], ["是", "否"])
        self.assertEqual(b["earliestGuaranteed"], 325)
        again = profile(s, doc.replace("receive_first = false", "receive_first = true"))
        self.assertEqual(again["checks"][1]["earliestGuaranteed"], 300)
        first = doc.split("[clock.tick]")[0]
        self.assertEqual(profile(s, first.replace("visible = []", ""))["result"], "unknown")
        self.assertEqual(
            profile(s, first.replace("visible = []", 'visible = ["后来双击"]'))["result"], "pass"
        )

    def test_choices_and_empty_domain(self):
        choice = profile(load("select_any"), source("select.toml"))["checks"][0]
        self.assertEqual(choice["result"], "blocked")
        self.assertFalse(set.intersection(*(set(w["allowed"]) for w in choice["worlds"])))
        s = load(EX / "split.req")
        result = profile(s, source("click.toml").replace('"click"', '"split"'))
        self.assertEqual(result["checks"][0]["core"], ["T1", "T2", "T3"])
        with self.assertRaises(Invalid):
            profile(s, source("click.toml"))

    def test_safety_game(self):
        r = feasibility(load(EX / "charge.req"), EX / "charge.toml")
        self.assertEqual(r["checks"][0]["steps"], 5)
        easy = Spec(
            "charge", sources={"charge": source("charge.req").replace("连续 < 2", "连续 < 1")}
        )
        self.assertTrue(feasibility(easy, EX / "charge.toml")["checks"][0]["policy"])

    def test_hardware_and_stale_observations(self):
        s = load(EX / "window.req")
        doc, cat = source("window.toml"), source("devices.toml")
        r = profile(s, doc, cat)
        self.assertEqual(r["result"], "pass")
        self.assertEqual(r["status"], "有待确认项")
        fleet = r["checks"][-1]
        self.assertEqual([t["result"] for t in fleet["targets"]], ["pass", "pass", "unknown"])
        self.assertEqual([g["valid"] for g in fleet["groups"]], [["traced"], ["outline"]])
        self.assertEqual(
            profile(s, doc, cat.replace("gpu-b-driver-3", "driver-4", 1))["result"], "unknown"
        )
        self.assertEqual(profile(s, doc, cat.replace("30600", "40000"))["result"], "blocked")
        self.assertEqual(
            profile(s, doc, cat.replace('preserves = ["W1","W2"]', 'preserves = ["W1"]'))["result"],
            "blocked",
        )
        self.assertEqual(
            profile(
                s,
                doc.replace('group = "integrated"', 'group = "desktop"').replace(
                    '["traced","outline"]', '["traced"]', 1
                ),
                cat,
            )["result"],
            "blocked",
        )
        must = doc.replace('"integrated"]\noptional = ["portable"]', '"integrated", "portable"]')
        self.assertEqual(profile(s, must, cat)["result"], "unknown")

    def test_clocks_precision_and_budget(self):
        s = load(EX / "window.req")
        doc = source("budget.toml")
        result = profile(s, doc)
        self.assertEqual(result["result"], "blocked")
        slow, fast = result["checks"][-1]["targets"][0]["paths"]
        self.assertEqual(
            next(x["earliest"] for x in slow["checks"] if x["kind"] == "execution"), 200000
        )
        self.assertEqual(next(x["used"] for x in fast["checks"] if x["kind"] == "budget"), 308480)
        compact = doc.replace("record_bytes = 128", "record_bytes = 64")
        self.assertEqual(profile(s, compact)["result"], "pass")
        self.assertEqual(
            profile(s, compact.replace("phase = 0", 'phase = "any"'))["result"], "blocked"
        )
        self.assertEqual(profile(s, compact.replace("phase = 0", ""))["result"], "unknown")
        p = compact + '\n[decision.recover.precision]\norigin = 0\nstep = 1000\nunit = "微秒"\n'
        self.assertEqual(profile(s, p)["checks"][1]["value"], 187500)
        visible = source("window.toml").replace("observe_late = 25000", "observe_late = 0")
        r = profile(s, visible, source("devices.toml"))
        self.assertEqual(r["result"], "blocked")
        checks = r["checks"][-1]["targets"][0]["paths"][0]["checks"]
        self.assertEqual(next(c["firstSeen"] for c in checks if c["kind"] == "observation"), 200000)

    def test_grid_does_not_replace_semantics(self):
        r = coverage(EX / "window.req", observations=EX / "timing.json", grids=["已过=25000"])
        original, grid = (x["summary"]["boundaries"] for x in [r, r["sampling"]])
        self.assertEqual((original["covered"], original["feasible"]), (1, 6))
        self.assertEqual((grid["covered"], grid["feasible"]), (5, 5))
        self.assertEqual(r["status"], "有待确认项")

    def test_strict_cli(self):
        response = command(
            "feasible",
            EX / "window.req",
            "--profile",
            EX / "window.toml",
            "--catalog",
            EX / "devices.toml",
            "--strict",
            "--json",
            code=2,
        )
        self.assertTrue(json.loads(response.stdout)["conditional"])
        response = command(
            "feasible", EX / "click.req", "--profile", EX / "click.toml", "--strict", code=2
        )
        self.assertIn("325", response.stdout)
