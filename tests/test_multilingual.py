"""Four writing systems, one DSL and one set of product decisions."""

import json
import tempfile
import unittest
from itertools import product
from pathlib import Path
from unicodedata import normalize

from reqreview.audit import audit, trace
from reqreview.coverage import coverage
from reqreview.feasibility import feasibility
from reqreview.finite import assess
from reqreview.languages import LABELS, report
from reqreview.mutation import decisions, mutate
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


def nfd(text):
    return normalize("NFD", text)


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
            guide = (ROOT / "references" / f"guide.{lang}.md").read_text("utf8")
            self.assertIn(path.read_text("utf8").strip(), guide)
            if lang != "zh":
                overview = (ROOT / f"README.{lang}.md").read_text("utf8")
                self.assertIn(path.read_text("utf8").strip(), overview)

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

    def test_scope_hints_distinguish_identifiers_negation_and_inclusive_zero(self):
        def flagged(text):
            model = Spec(
                "scopecheck",
                sources={
                    "scopecheck": f'''spec "Scope"
scope "{text}"
fact F "Answer"
input elapsed : int[-1..3]
input p : int[0..3]
input s : int[0..3]
input 経過 : int[0..3]
input 経過時間 : int[0..3]
output ok : bool
rule R [F] ok = elapsed > 0
'''
                },
            )
            return [r["field"] for r in audit(model)["scopeQuestions"]]

        self.assertEqual(flagged("elapsed must be positive."), ["elapsed"])
        self.assertEqual(flagged("経過時間は正の整数。"), ["経過時間"])
        for text in [
            "elapsed is not positive",
            "elapsed must be non-positive",
            "elapsed must be positive or zero",
            "elapsed > 0.5",
            "elapsed不是正数",
            "elapsed大于零或等于零",
            "elapsed은 양수가 아니어도 된다",
            "経過時間は正の整数ではない",
            "elapsedMore must be positive",
        ]:
            with self.subTest(scope=text):
                self.assertEqual(flagged(text), [])

    def test_member_expansion_keeps_quoted_evidence_verbatim(self):
        question = 'Ask team@game.io, @담당 and @審査 about "#1" and $5.'
        raw = """spec "Review"
fact F "Source"
enum Group = アヤ | 유나
each Group output @許可 : bool
each Group pending 質問_@ [F] when true ask @許可 """ + json.dumps(question, ensure_ascii=False)
        s = Spec("team", sources={"team": raw})
        self.assertEqual(set(s.rules), {"質問_アヤ", "質問_유나"})
        self.assertEqual([r.question for r in s.rules.values()], [question, question])
        for lang in ("en", "ja", "ko"):
            self.assertIn(question, report(lang, "audit", audit(s), s))
        with self.assertRaises(Invalid):
            Spec(
                "team",
                sources={
                    "team": raw.replace("質問_@", "Q")
                    .replace("@許可", "許可")
                    .replace("each Group output", "output")
                },
            )

    def test_composed_identifiers_across_imports_packets_reports_and_profiles(self):
        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            raw = f'''spec "Field {nfd("ガード")}"
fact 根拠 "{nfd("보상")} #1"
input {nfd("ガ")}1 : int[0..4]
'''
            imported = nfd("ガード")
            (base / (imported + ".req")).write_text(raw, encoding="utf8")
            topic = "보상"
            filename = base / (nfd(topic) + ".req")
            filename.write_text(
                f"""spec "보상"
import ガード
output 지급 : bool
rule {nfd("결정")} [根拠] {nfd("지급")} = {nfd("ガ")}1 >= 3
case 점검 given ガ1=3 expect 지급=true
""",
                encoding="utf8",
            )
            index = base / "current.list"
            index.write_text(nfd(topic), encoding="utf8")
            s = catalogue(index)[topic]
            self.assertEqual(list(s.files), ["ガード", topic])
            self.assertEqual(s.files["ガード"], raw)
            self.assertEqual(load(base / "보상.req").expand(), s.expand())
            self.assertEqual(inspect(s, False)["status"], "范围内未见违反")
            self.assertTrue(assess(s, {"ガ1": 3}).env["지급"])
            self.assertEqual(len(list(decisions(s, topic, "number", 1, set()))), 2)
            trial = mutate(filename, kind="boundary", rules=[nfd("보상.결정")])
            self.assertEqual(trial["counts"]["caught"], 1)
            self.assertIn(nfd("ガ1") + " > 3", trial["results"][0]["trial"])
            packet = base / "review.txt"
            packet.write_text(pack(s, raw, lang="ko"), encoding="utf8")
            self.assertEqual(load(packet).expand(), s.expand())
            source = packet.read_text(encoding="utf8")
            headers = source.replace("ガード.req", nfd("ガード.req")).replace(
                "보상.req", nfd("보상.req")
            )
            packet.write_text(headers, encoding="utf8")
            self.assertEqual(load(packet).expand(), s.expand())
            packet.write_text(headers + "\n# module ガード.req\n" + raw, encoding="utf8")
            with self.assertRaises(Invalid):
                load(packet)
            self.assertNotEqual(material_id(s, raw), material_id(s, normalize("NFC", raw)))
            answers = {
                "digest": material_id(s, raw),
                "items": [dict(lines=[1], refs=[nfd("결정")], verdict="match", note=nfd("보상"))],
            }
            self.assertNotIn("결정", trace(s, raw, answers)["missingIds"])
            answers["items"][0]["refs"].append("결정")
            with self.assertRaises(Invalid):
                trace(s, raw, answers)
            profile = base / "ability.toml"
            profile.write_text(
                nfd("""topic = "보상"
basis = "evidence"
[decision.grant]
actor = "engine"
commit = "now"
visible = ["ガ1"]
output = "지급"
source = "보상"
"""),
                encoding="utf8",
            )
            result = feasibility(s, profile)
            self.assertEqual(result["result"], "pass")
            self.assertEqual(result["checks"][0]["source"], nfd("보상"))
            log = base / "sample.json"
            record = dict(topic=nfd(topic), given={nfd("ガ1"): 3}, measured={nfd("지급"): True})
            log.write_text(json.dumps([record]), encoding="utf8")
            self.assertEqual(
                coverage(filename, observations=log, grids=[nfd("ガ1=1")])["differences"], []
            )
            self.assertEqual(
                command("ask", filename, nfd("ガ1=3"), "--lang", "ja", "--json").stdout,
                command("ask", filename, "ガ1=3", "--lang", "zh").stdout,
            )
            record["given"]["ガ1"] = 3
            log.write_text(json.dumps([record]), encoding="utf8")
            with self.assertRaises(Invalid):
                batch({topic: s}, log)
            index.write_text(topic + "\n" + nfd(topic), encoding="utf8")
            with self.assertRaises(Invalid):
                catalogue(index)
            (base / "MixedCase.req").write_text(raw, encoding="utf8")
            with self.assertRaises(Invalid):
                Spec("mixedcase", base)
            duplicate = base / "ガード.req"
            if not duplicate.exists():  # Some systems expose only one spelling.
                duplicate.write_text(raw, encoding="utf8")
                with self.assertRaises(Invalid):
                    load(filename)

    def test_declared_names_and_state_length(self):
        for key in ["class", "None", "from", "pass", "if", "true", "K", "Ｄamage"]:
            with self.subTest(key=key), self.assertRaises(Invalid):
                Spec(
                    "names",
                    sources={"names": f'spec "Test"\ninput {key} : bool\noutput x : bool\n'},
                )
        for name in ["ガ" * 60, "보" * 60, "a" * 60, "后" * 60]:
            source = f'spec "State"\nfact F "retain"\nstate {name} : bool init true\nrule R [F] next({name}) = {name}'
            s = Spec("state", sources={"state": nfd(source)})
            self.assertTrue(assess(s, {name: True}).env["后" + name])
            with self.assertRaises(Invalid):
                Spec("state", sources={"state": source.replace(name, name + "z")})

    def test_enum_values_can_share_the_wording_of_system_statuses(self):
        with tempfile.TemporaryDirectory() as d:
            model = Spec(
                "labels",
                sources={
                    "labels": """spec "Status"
fact F "Echo the supplied status if enabled"
enum 结果 = 不适用 | 未确定 | 完成
input enabled : bool
input supplied : 结果
output answer : 结果
applies A [F] answer when enabled
rule R [F] when enabled then answer = supplied
"""
                },
            )
            path = Path(d) / "out.json"

            def check(value, enabled, measured):
                row = {
                    "given": {"enabled": enabled, "supplied": value},
                    "measured": {"answer": measured},
                }
                path.write_text(json.dumps([row]), encoding="utf8")
                return batch({"labels": model}, path)

            for value in ("不适用", "未确定"):
                result = check(value, True, value)
                self.assertFalse(result["differences"])
                actual = result["rows"][0]["calculated"]["answer"]
                self.assertEqual(actual, "结果." + value)
                self.assertFalse(check(value, True, actual)["differences"])
                self.assertTrue(check(value, True, "na")["differences"])
                self.assertFalse(check(value, False, "na")["differences"])
                self.assertTrue(check(value, False, value)["differences"])

    def test_mixed_report_keeps_business_terms_and_displays_actual_difference(self):
        with tempfile.TemporaryDirectory() as d:
            path = DIR / "ko" / "claim.req"
            record = dict(
                given={"남은시간": 0, "수령요청": True, "수령완료": False},
                measured={nfd("next(수령완료)"): False},
            )
            log = Path(d) / "관측.json"
            log.write_text(json.dumps([record]), encoding="utf8")
            data = coverage(path, observations=log)
            text = report("en", "coverage", data)
            self.assertIn("next(수령완료)", text)
            self.assertIn("Expected  true", text)
            self.assertIn("Observed  false", text)
            self.assertNotIn("后수령완료", text)
            self.assertEqual(
                command("finite", path, "--lang", "ko", "--json").stdout,
                command("finite", path).stdout,
            )
            record["measured"]["next(수령완료)"] = True
            log.write_text(json.dumps([record]), encoding="utf8")
            with self.assertRaises(Invalid):
                coverage(path, observations=log)
