"""Four writing systems, one DSL and one set of product decisions."""

import json
import tempfile
import unittest
from itertools import product
from pathlib import Path

from reqreview.audit import audit, trace
from reqreview.coverage import coverage
from reqreview.finite import assess
from reqreview.languages import LABELS, report
from reqreview.mutation import mutate
from reqreview.observations import batch
from reqreview.packet import catalogue, load, material_id, pack
from reqreview.review import inspect
from reqreview.spec import Spec
from reqreview.terms import Invalid

from . import ROOT
from .test_cli import command

DIR = ROOT / "assets" / "languages"
DATA = {
    "zh": (
        "已等待",
        "发放成功",
        "允许重试",
        "剩余秒数",
        "领取请求",
        "已领取",
        "有反例",
        "材料编号",
    ),
    "en": (
        "elapsed",
        "grantSucceeded",
        "canRetry",
        "remaining",
        "claimRequested",
        "claimed",
        "Conflict",
        "Material ID",
    ),
    "ja": (
        "経過時間",
        "付与できた",
        "リトライ可能",
        "残り時間",
        "受け取り要求",
        "受け取り済み",
        "矛盾",
        "資料 ID",
    ),
    "ko": (
        "경과시간",
        "지급성공",
        "재시도가능",
        "남은시간",
        "수령요청",
        "수령완료",
        "충돌",
        "자료 ID",
    ),
}


class Multilingual(unittest.TestCase):
    def test_dsl_and_witnesses(self):
        for lang, (elapsed, success, allowed, *_) in DATA.items():
            folder = DIR / lang
            path = folder / "retry.req"
            spec = load(path)
            self.assertEqual(inspect(spec, False)["status"], "范围内未见违反")
            for n, ok in product(range(6), (True, False)):
                got = assess(spec, {elapsed: n, success: ok})
                self.assertEqual(got.env[allowed], n >= 3 and not ok)
            bad = inspect(load(folder / "conflict.req"), False)
            item = bad["smt"]["issues"]["冲突/R1/R2"]
            self.assertEqual(item["input"], {elapsed: 0, success: "否"})
            self.assertEqual(item["count"], 3)
            self.assertEqual(item["more"]["values"], ["否", "是"])
            trial = mutate(path, kind="boundary")
            self.assertEqual(trial["counts"]["caught"], 1)
            self.assertEqual(trial["results"][0]["witness"]["input"][elapsed], 3)
            if lang != "zh":
                guide = (ROOT / "references" / f"guide.{lang}.md").read_text("utf8")
                self.assertIn(path.read_text("utf8").strip(), guide)

    def test_state_and_observation_encoding(self):
        for lang, (_, __, ___, remaining, request, claimed, *_rest) in DATA.items():
            path = DIR / lang / "claim.req"
            s = load(path)
            data = inspect(s, False)
            self.assertEqual((data["status"], data["temporal"]["reachable"]), ("范围内未见违反", 5))
            self.assertEqual(data["bounded"]["checks"]["C6"]["witness"], 4)
            row = dict(
                given={remaining: 0, request: True, claimed: False},
                measured={f"next({remaining})": 0, f"next({claimed})": True},
            )
            with tempfile.TemporaryDirectory() as d:
                log = Path(d) / "観測.json"
                log.write_text(json.dumps([row]), encoding="utf8")
                self.assertEqual(batch({"claim": s}, log)["differences"], [])
                self.assertEqual(
                    coverage(path, observations=log)["summary"]["transitions"]["covered"], 1
                )
                row["measured"]["后" + claimed] = False
                log.write_text(json.dumps([row]), encoding="utf8")
                with self.assertRaises(Invalid):
                    batch({"claim": s}, log)
            if lang != "zh":
                shown = report(lang, "check", data, s)
                self.assertIn("C5", shown)
                self.assertNotIn(
                    LABELS["违反不变条件"].split("|")[("en", "ja", "ko").index(lang)], shown
                )

    def test_packet_and_trace_language_are_independent(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "資料.txt"
            for locale in DATA:
                folder = DIR / locale
                s = load(folder / "retry.req")
                source = (folder / "source.txt").read_text("utf8")
                digest = material_id(s, source)
                for lang, labels in DATA.items():
                    body = pack(s, source, lang)
                    self.assertIn(labels[-1], body)
                    self.assertIn(digest, body)
                    path.write_text(body, encoding="utf8")
                    self.assertEqual(load(path).expand(), s.expand())
                response = dict(
                    digest=digest,
                    items=[
                        dict(lines=[1], refs=[], verdict="context", note=source.splitlines()[0]),
                        dict(
                            lines=[2],
                            refs=list(s.named),
                            verdict="match",
                            note=source.splitlines()[1],
                        ),
                    ],
                )
                review = trace(s, source, response)
                self.assertFalse(
                    review["findings"] or review["missingLines"] or review["missingIds"]
                )
                with self.assertRaises(Invalid):
                    trace(s, source + "!", response)
                self.assertNotIn("R2", body)
            with self.assertRaises(Invalid):
                pack(s, lang="../bad")

    def test_module_files_member_templates_and_units(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            (folder / "基礎データ.req").write_text(
                """spec "初期値"
fact F "プレイヤーごとに判定する"
enum プレイヤー = アリス | 유나
unit 초
each プレイヤー input @대기 : 초[0..5]
each プレイヤー output @使える : bool
each プレイヤー rule 待ち_@ [F] @使える = @대기 >= 3
""",
                encoding="utf8",
            )
            (folder / "재시도.req").write_text(
                """spec "재시도"
import 基礎データ
fact 조건 "모두 준비되면 시작한다"
output 준비완료 : bool
rule 시작 [조건] 준비완료 = all(プレイヤー, $使える)
case 確認 given アリス대기=4, 유나대기=3 expect 준비완료=true
""",
                encoding="utf8",
            )
            index = folder / "team.list"
            index.write_text("재시도\n", encoding="utf8")
            spec = catalogue(index)["재시도"]
            self.assertEqual(inspect(spec, False)["status"], "范围内未见违反")
            packet = folder / "team.txt"
            packet.write_text(pack(spec, lang="ko"), encoding="utf8")
            self.assertEqual(load(packet).expand(), spec.expand())
            for bad in ["../基礎データ", "a/b", "x.y", "_hidden", "1bad", "A", "Ｘ"]:
                with self.assertRaises(Invalid):
                    Spec(bad, sources={bad: spec.files["基礎データ"]})

    def test_no_silent_identifier_folding(self):
        for token in ["Ｄamage", "ﾀﾞﾒｰｼﾞ", "x\u200by", "1초", "__import__"]:
            with self.assertRaises(Invalid):
                Spec(
                    "broken",
                    sources={
                        "broken": f'spec "test"\ninput {token} : bool\noutput result : bool\n'
                    },
                )
        with self.assertRaises(Invalid):
            Spec(
                "broken",
                sources={
                    "broken": 'spec "test"\nfact F "note"\ninput x : bool\noutput y : bool\nrule R [F] y = ｘ\n'
                },
            )

    def test_audit_language_hints(self):
        for key, text in [
            ("剩余时间", "剩余时间大于零"),
            ("cooldownMs", "cooldownMs must be positive"),
            ("残り時間", "残り時間は正の整数"),
            ("남은시간", "남은시간은 0보다 큰 값"),
        ]:
            s = Spec(
                "data",
                sources={
                    "data": f'''spec "test"
scope "{text}"
fact F "sample"
input {key} : int[0..2]
output ok : bool
rule R [F] ok = {key} > 0'''
                },
            )
            rows = audit(s)
            self.assertEqual(rows["scopeQuestions"][0]["input"], {key: 0})
            self.assertTrue(rows["fields"][0]["hints"])

    def test_cli_and_json_consistency(self):
        for lang, (_, __, output, *rest) in DATA.items():
            path = DIR / lang / "conflict.req"
            r = command("check", path, "--lang", lang, "--fast", "--strict", code=2)
            self.assertIn(rest[-2], r.stdout)
            self.assertIn(output, r.stdout)
            self.assertIn("R1", r.stdout)
        path = DIR / "ja" / "conflict.req"
        original = command("check", path, "--fast", "--json").stdout
        self.assertEqual(
            command("--lang", "ko", "check", path, "--fast", "--json").stdout, original
        )
        mixed = command("--lang", "en", "check", path, "--fast").stdout
        self.assertIn("Conflict", mixed)
        self.assertIn("リトライ可能", mixed)
        self.assertIn("검토할 명세", command("pack", path, "--lang", "ko").stdout)
        for text in LABELS.values():
            self.assertEqual(len(text.split("|")), 3, text)
