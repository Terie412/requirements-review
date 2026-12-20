"""Presentation only. Never translate identifiers, quoted evidence, or the JSON contract."""

from __future__ import annotations

import json
import re

LANGS = ("zh", "en", "ja", "ko")
# Each entry holds English, Japanese and Korean. The original Chinese renderer is unchanged.
LABELS = {
    "list": "List examples|サンプル一覧|예제 목록",
    "validate": "Validate syntax and types|構文と型の検査|구문 및 타입 검사",
    "ask": "Evaluate one input|入力を1件評価|입력 한 건 평가",
    "batch": "Evaluate records and compare observations|観測データの一括照合|관측 데이터 일괄 대조",
    "audit": "Audit requirements and review trace|仕様とレビュー記録の照合|명세와 검토 기록 대조",
    "mutate": "Test which edits escape detection|変更を見逃す箇所の検査|변경을 놓치는 지점 검사",
    "coverage": "Measure case or observation coverage|受け入れ例・観測の網羅性|인수 사례 및 관측 범위",
    "feasible": "Check technical feasibility|技術的な実現可能性|기술적 실현 가능성",
    "change": "Check dependents after replacement|置換後の参照元を検査|교체 후 영향받는 모듈 검사",
    "finite": "Enumerate one-step inputs|単一ステップの全入力を列挙|단일 단계 입력 열거",
    "pack": "Prepare an independent review packet|独立レビュー用の資料作成|독립 검토 자료 만들기",
    "check": "Check requirements and find counterexamples|要件の検査と反例の探索|요구사항 검사 및 반례 탐색",
    "diff": "Compare behavior|動作の比較|동작 비교",
    "impact": "Trace proposal impact|提案の影響を追跡|제안의 영향 추적",
    "regress": "Recheck previous commitments|既存の保証を再検査|기존 약속 재검증",
    "main": "Review requirements in UTF-8 .req files|UTF-8 の .req 仕様をレビュー|UTF-8 .req 파일의 요구사항 검토",
    "lang": "Report and packet language|表示とレビュー資料の言語|보고서 및 검토 자료 언어",
    "file": "Specification, packet or example|仕様・レビュー資料・サンプル|명세, 검토 자료 또는 예제",
    "records": "JSON array of observations|観測の JSON 配列|관측 JSON 배열",
    "other": "Candidate revision|変更案|변경안",
    "imports": "Include imported modules|参照先も含める|참조 모듈 포함",
    "index": "Entry list|入口一覧|진입점 목록",
    "observations": "Observation log|観測記録|관측 기록",
    "grid": "Sampling grid FIELD=STEP[@OFFSET]|標本間隔 FIELD=STEP[@OFFSET]|표본 간격 FIELD=STEP[@OFFSET]",
    "profile": "Feasibility profile (TOML)|実現条件 (TOML)|실현 조건 (TOML)",
    "catalog": "Shared capabilities (TOML)|共通の動作環境 (TOML)|공통 실행 환경 (TOML)",
    "source": "Original requirements (UTF-8)|要件の原文 (UTF-8)|요구사항 원문 (UTF-8)",
    "review": "Returned JSON review|レビュー結果の JSON|검토 결과 JSON",
    "out": "New .txt file|新規 .txt ファイル|새 .txt 파일",
    "strict": "Exit 2 unless clear within scope|未解決や違反があれば終了コード 2|미해결 또는 위반 시 종료 코드 2",
    "fast": "Skip sampling|サンプリングを省略|표본 검사 생략",
    "depth": "Path depth|経路の深さ|경로 깊이",
    "seed": "Random seed|乱数シード|난수 시드",
    "samples": "Sampling budget|標本数の上限|표본 수 한도",
    "rule": "Rule ID, repeatable|規則 ID、複数指定可|규칙 ID, 반복 가능",
    "step": "Numeric step|数値の変更幅|수치 변경 폭",
    "offset": "Skip this many edits|スキップ数|건너뛸 변경 수",
    "limit": "Maximum edits|変更件数の上限|최대 변경 수",
    "json": "Raw machine report|機械処理用の元データ|기계 처리용 원본 결과",
    "error": "Review stopped|検査を中止しました|검사를 중단했습니다",
    "valid": "Syntax and types valid. Behavior was not checked.|構文と型は有効です。動作は未検査です。|구문과 타입은 유효합니다. 동작은 검사하지 않았습니다.",
    "hint": "Use --json for the complete evidence.|詳細な根拠は --json で確認してください。|전체 근거는 --json으로 확인하세요.",
    "范围内未见违反": "No violation found within scope|指定範囲で違反なし|지정 범위에서 위반 없음",
    "有反例": "Counterexample found|反例あり|반례 발견",
    "检查未完成": "Incomplete|検査未完了|검사 미완료",
    "有待确认项": "Needs a decision|確認が必要|확인 필요",
    "无法合并": "Cannot merge|統合不可|병합 불가",
    "没有已声明的关联，需确认术语和共享条款": "No declared dependencies|参照関係の宣言なし|선언된 의존 관계 없음",
    "冲突": "Conflict|矛盾|충돌",
    "遗漏": "Missing rule|規則の漏れ|규칙 누락",
    "同值重叠": "Overlapping rules agree|同じ結果の重複|같은 결과의 중복",
    "空域": "Inconsistent premises|前提が矛盾|전제 모순",
    "违反保证": "Failed assertion|保証違反|보장 위반",
    "无满足例子": "No satisfying input|満たす入力なし|충족하는 입력 없음",
    "数值越界": "Out of range|範囲外|범위 초과",
    "已注明待定": "Open question|未決事項|미결 사항",
    "待定与裁定并存": "Both pending and decided|未決と確定が併存|미결과 확정이 공존",
    "例子未决": "Undecided case|判定不能な例|미결 사례",
    "验收不符": "Case failed|受け入れ例と不一致|인수 사례 불일치",
    "例子超出范围": "Case outside the domain|適用範囲外の例|범위 밖 사례",
    "例外越界": "Exception outside parent|元の規則を外れる例外|원 규칙 범위 밖 예외",
    "引用不适用项": "Inactive output referenced|対象外の値を参照|적용 제외 값 참조",
    "保证未覆盖": "Assertion not evaluable|保証の判定不能|보장 평가 불가",
    "保证前提不成立": "Antecedent never holds|前件が成立しない|전제가 성립하지 않음",
    "完全被覆盖": "Rule completely shadowed|規則が完全に隠れている|규칙이 완전히 가려짐",
    "条件不可达": "Unreachable condition|到達不能な条件|도달 불가 조건",
    "违反不变条件": "Invariant violated|不変条件違反|불변 조건 위반",
    "承诺未兑现": "Unfulfilled eventuality|将来の保証に違反|최종 이행 조건 위반",
    "目标不可达": "Unreachable goal|到達不能な目標|목표 도달 불가",
    "无后继": "No successor|後続状態なし|다음 상태 없음",
    "无合法候选": "No valid choice|選択肢なし|유효한 선택지 없음",
    "多个合法候选": "Multiple valid choices|複数の選択肢|유효한 선택지 여러 개",
    "候选仍未决": "Unresolved choice|選択肢が未確定|선택지 미확정",
    "成立": "Holds|成立|충족",
    "可达": "Reachable|到達可能|도달 가능",
    "不可达": "Unreachable|到達不能|도달 불가",
    "未定": "Undecided|未確定|미정",
    "违反": "Violation|違反|위반",
    "可能永不兑现": "May never hold|永遠に満たされない可能性あり|끝내 충족되지 않을 수 있음",
    "从未触发": "Never triggered|未発火|발동되지 않음",
    "reachable": "Reachable states|到達可能な状態|도달 가능한 상태",
    "unreachableCase": "Case is not reachable from the initial state|初期状態から到達できない例|초기 상태에서 도달할 수 없는 사례",
    "input": "Inputs|入力|입력",
    "output": "Outputs|出力|출력",
    "rules": "Matching rules|該当する規則|적용 규칙",
    "issues": "Findings|指摘事項|검토 결과",
    "domain": "Input combinations|入力の組み合わせ|입력 조합",
    "scope": "One step only|単一ステップのみ|한 단계만 확인",
    "scopeHint": "Check whether zero is allowed|ゼロを許すか確認|0 허용 여부 확인",
    "measured": "Observed|実測値|관측값",
    "expected": "Expected|期待値|기댓값",
    "row": "Record|記録|기록",
    "scenario": "Scenario|具体例|사례",
    "changedClauses": "Changed clauses|変更された条項|변경된 조항",
    "changedContracts": "Changed constraints or commitments|制約・保証・事例の変更|제약과 보장 조건의 변경",
    "range": "Check declared bounds|宣言範囲を確認|선언한 범위 확인",
    "unit": "Check units|単位を確認|단위 확인",
    "untested": "No acceptance check found|受け入れ条件なし|인수 조건 없음",
    "observed": "Field mismatches|観測の不一致|관측 불일치",
    "assumptions": "Assumptions|仮定|가정",
    "unlinked": "Unlinked sources|未参照の根拠|연결되지 않은 근거",
    "conditional": "Hypothetical|仮定に基づく結果|가정에 따른 결과",
    "pass": "Meets the stated conditions|条件を満たす|조건 충족",
    "blocked": "Blocked|実現を妨げる条件あり|실현을 가로막는 조건 있음",
    "unknown": "Unknown|不明|알 수 없음",
    "required": "Required|必須|필수",
    "optional": "Optional|任意|선택",
    "同域等价": "Equivalent on shared inputs|共通入力で同等|공통 입력에서 동등",
    "结构变更": "Schema changed|構造変更|구조 변경",
    "有差异": "Changed|差異あり|차이 있음",
    "仍有未决": "Unresolved|未確定|미확정",
    "仍满足": "Still holds|引き続き成立|계속 충족",
    "新增违反": "New failure|新たな違反|새 위반",
    "原有违反": "Existing failure|既存の違反|기존 위반",
    "现未决": "Now undecided|現在は未確定|현재 미확정",
    "现满足": "Now satisfied|現在は成立|현재 충족",
    "由未决变为违反": "Previously undecided, now fails|未確定から違反へ|미결에서 위반으로 변경",
    "未确定": "unknown|不明|알 수 없음",
    "不适用": "na|na|na",
    "gap": "Uncovered|未検証|미검증",
    "已确认不变": "Unchanged|変化なし|변경 없음",
    "存在性未决": "Existence unresolved|存在が未確定|존재 여부 미확정",
    "没有统一口径": "No consistent interpretation|一貫した解釈なし|일관된 해석 없음",
    "列出的口径都不满足": "All interpretations ruled out|すべての解釈が不成立|모든 해석 제외",
    "部分口径被排除": "Some interpretations ruled out|一部の解釈が不成立|일부 해석 제외",
    "列出的口径仍有可能": "Interpretations remain possible|解釈の余地あり|가능한 해석이 남아 있음",
    "承诺从未触发": "Trigger never reached|発動条件が成立しない|발동 조건이 충족되지 않음",
    "候选无解": "No valid candidate|有効な候補なし|유효한 후보 없음",
    "多解不符": "Uniqueness violated|一意性違反|유일성 위반",
    "path": "Path|経路|경로",
    "cycle": "Cycle|循環|순환",
    "legal": "Legal inputs|許可された入力|허용 입력",
    "resolved": "Resolved|確定|확정",
    "require": "Eligibility|適格性|적격 여부",
    "help": "Show this help and exit|ヘルプを表示して終了|도움말 표시 후 종료",
    "有区分例": "Distinguishing input|区別できる入力|구분 가능한 입력",
    "要求不变却有差异": "Unexpected difference|想定外の差異|예상 밖 차이",
    "要求有影响但恒等": "Expected effect missing|期待した影響なし|예상한 영향 없음",
    "无法只改这一项": "No isolated input pair|単独変更不可|단독 변경 불가",
    "caught": "Detected|検出|검출",
    "consumer": "Detected by dependent|参照元で検出|참조 모듈에서 검출",
    "survived": "Change not detected|変更を見逃す|변경 미검출",
    "unreachable": "Unreachable|到達不能|도달 불가",
    "uncertain": "Inconclusive|判定不能|판단 보류",
    "equivalent": "Equivalent|等価|동등",
    "invalid": "Invalid edit|無効な変更|잘못된 변경",
    "fields": "Output fields|出力項目|출력 필드",
    "successors": "Successor fields|次の状態|다음 상태",
    "boolean": "Boolean outcomes|真偽の両側|참과 거짓",
    "conditions": "Conditions|条件|조건",
    "boundaries": "Boundaries|境界|경계",
    "tiers": "Tiers|段階|단계",
    "transitions": "Transitions|遷移|상태 전이",
    "choice": "Shared choice|共通の選択肢|공통 선택지",
    "information": "Information at decision time|決定時の情報|결정 시점 정보",
    "precision": "Precision|精度|정밀도",
    "execution": "Execution time|実行時刻|실행 시점",
    "observation": "Observation time|観測時刻|관측 시점",
    "strategy": "Sustained response|継続的な対応|지속적인 대응",
    "signal": "Signal deadline|受信期限|신호 기한",
    "fleet": "Device support|端末対応|기기 지원",
    "feature": "Capability|機能|기능",
    "budget": "Budget|予算|예산",
    "performance": "Performance|性能|성능",
    "contract": "Required behavior|必須動作|필수 동작",
    "spec": "Specification|仕様|명세",
    "excluded": "Excluded inputs|除外された入力|제외된 입력",
    "extra": "Added inputs|追加された入力|추가된 입력",
    "missingLines": "Unreviewed source lines|未確認の原文行|미검토 원문 행",
    "missingIds": "Unreviewed clauses|未確認の条項|미검토 조항",
    "findings": "Review findings|レビュー指摘|검토 지적 사항",
}


def tr(lang, key):
    if lang == "zh" or key not in LABELS:
        return key
    return LABELS[key].split("|")[LANGS.index(lang) - 1]


def report(lang, mode, data, spec=None):
    """A short human view over the same evidence. JSON and solver state stay untouched."""

    def t(k):
        return tr(lang, k)

    def field(k):
        if spec and k.startswith("后") and k[1:] in spec.states:
            return f"next({k[1:]})"
        return k

    def value(v):
        if v == "是":
            return True
        if v == "否":
            return False
        if v in ("未确定", "不适用"):
            return t(v)
        return v

    def fmt(v):
        if isinstance(v, dict):
            return ", ".join(f"{field(k)}={fmt(x)}" for k, x in v.items())
        if isinstance(v, list):
            return "[" + ", ".join(map(fmt, v)) + "]"
        return (
            json.dumps(value(v), ensure_ascii=False)
            if isinstance(value(v), bool)
            else str(value(v))
        )

    def issue_id(key):
        code, sep, ids = key.partition("/")
        return t(code) + sep + ids

    lines = []

    def title(key, details=""):
        lines.append(t(key) + ("  " + str(details) if details != "" else ""))

    def issues(entries):
        for r in entries:
            code = r["code"]
            label = t(code) + "  " + ", ".join(r["ids"])
            if r.get("location"):
                label += "  (" + ", ".join(r["location"]) + ")"
            lines.append(label)
            if r.get("input"):
                lines.append("  " + fmt(r["input"]))
            extra = r.get("more") or {}
            if code == "冲突":
                lines.append(
                    "  "
                    + "  /  ".join(
                        f"{k} → {field(extra['field'])}={fmt(v)}"
                        for k, v in zip(r["ids"], extra["values"], strict=True)
                    )
                )
            elif extra:
                lines.append("  " + fmt(extra))

    if mode == "ask":
        for label, key in (
            ("input", "输入"),
            ("output", "结论"),
            ("rules", "适用条款"),
            ("require", "合规"),
        ):
            if key in data:
                title(label, fmt(data[key]))
        issues(data["问题"])
        if "说明" in data:
            title("scope")
        return "\n".join(lines)
    if mode == "validate":
        title("valid")
        title("input", ", ".join(spec.sources))
        title("output", ", ".join(field(k) for k in spec.order) or spec.choice_name or "—")
        return spec.title + "\n" + "\n".join(lines)
    if mode == "finite":
        title("scope")
        title("domain", data["domain"])
        if "skipped" in data:
            title("检查未完成")
        else:
            title("legal", data["legal"])
            title("resolved", data["resolved"])
        issues(data.get("issues", {}).values())
        return "\n".join(lines)
    if mode == "diff":
        lines.append(data["old"] + " → " + data["new"])
        for key, label in (("changes", "changedClauses"), ("obligations", "changedContracts")):
            if data.get(key):
                title(label, ", ".join(data[key]))
        for row in data["results"]:
            lines.append(field(row["field"]) + "  " + t(row["status"]))
            if "input" in row:
                lines.append(
                    "  " + fmt(row["input"]) + "  " + fmt(row["before"]) + " → " + fmt(row["after"])
                )
        for key in ("excluded", "extra"):
            if data[key] is not None:
                title(key, fmt(data[key]))
        if data["states"]:
            title("scope")
    else:
        title(data["status"], data.get("title", data.get("topic", "")))
    if mode == "check":
        title("domain", data["domain"])
        graph = data["temporal"]
        raw = data["smt"]["issues"]
        if graph:
            title(
                "reachable",
                str(graph.get("reachable", "?")) + " / " + str(graph.get("potential", "?")),
            )
            for key, r in graph.get("local", {}).items():
                if key not in raw and r["code"] == "例子超出范围" and graph.get("complete"):
                    title("unreachableCase", ", ".join(r["ids"]))
            for k, v in graph.get("failures", {}).items():
                title(issue_id(k))
                for branch in ("path", "cycle"):
                    if v.get(branch):
                        lines.append(
                            "  "
                            + t(branch)
                            + "  "
                            + " → ".join(fmt(step["event"]) for step in v[branch])
                        )
            for item in graph.get("obligations", []):
                lines.append(item["id"] + "  " + t(item["result"]))
            raw = {k: r for k, r in raw.items() if r["code"] != "违反不变条件"}
            if raw:
                title("scope")
        issues(raw.values())
        for key in data["issues"]:
            if key not in raw and key not in (graph or {}).get("failures", {}):
                lines.append(issue_id(key))
        for k in ("assumptions", "unlinked"):
            if data[k]:
                title(k, ", ".join(data[k]))
        for r in data["questions"]:
            lines.append(r["id"] + "  " + r["text"])
        if data.get("readings"):
            title(data["readings"]["status"], fmt(data["readings"]["notRuledOut"]))
        for k, r in (data.get("relation") or {}).get("results", {}).items():
            title(k, fmt(r["input"]) + " → [" + ", ".join(r["yes"]) + "]")
        for r in data.get("effects", []):
            lines.append(r["id"] + "  " + t(r["status"]))
    elif mode in ("change", "impact"):
        for r in data["linked"]:
            after = r.get("after", "检查未完成")
            if isinstance(after, dict):
                after = after["status"]
            lines.append(r["root"] + "  " + t(after))
            for path in r.get("paths", []):
                lines.append("  " + " → ".join(path))
            for k in r.get("new", r.get("addedIssues", [])):
                lines.append("  " + issue_id(k))
            for c in r.get("regression", {}).get("contracts", []):
                if c["outcome"] != "仍满足":
                    lines.append("  " + c["id"] + "  " + t(c["outcome"]))
    elif mode == "regress":
        for r in data["contracts"]:
            lines.append(r["id"] + "  " + t(r["outcome"]))
            for e in r["after"]["evidence"]:
                if e.get("input"):
                    lines.append("  " + fmt(e["input"]))
    elif mode == "mutate":
        title("mutate", f"{data['examined']} / {data['total']}")
        for row in data["results"]:
            lines.append(
                f"{row['module']}.req:{row['line']}  {','.join(row['ids'])}  {row['old']} → {row['new']}  "
                + t(row["outcome"])
            )
            w = row.get("witness")
            if w:
                lines.append(
                    "  "
                    + fmt(w.get("input", {}))
                    + "  "
                    + fmt(w.get("before"))
                    + " → "
                    + fmt(w.get("after"))
                )
    elif mode == "coverage":
        successors = {}
        for domain in [data, data.get("sampling")]:
            if not domain:
                continue
            if domain is not data:
                title("grid", domain["grids"])
            for k, v in domain.get("summary", {}).items():
                if v["feasible"] or v["unknown"]:
                    title(k, f"{v['covered']} / {v['feasible']}  {t('unknown')} {v['unknown']}")
        for topic in data["topics"]:
            successors[topic["id"]] = {
                g["field"]: "next(" + g["field"][1:] + ")"
                for g in topic.get("goals", [])
                if g["category"] == "successors"
            }
            for g in [g for g in topic.get("goals", []) if g["status"] == "missing"][:3]:
                key = successors[topic["id"]].get(g["field"], g["field"])
                title("gap", topic["id"] + "  " + key + "  " + fmt(g.get("input", {})))
        if data["differences"]:
            title("observed", len(data["differences"]))
            for item in data["differences"][:3]:
                key = successors.get(item["topic"], {}).get(item["field"], item["field"])
                title("row", f"{item['row']}  {item['topic']}  {key}  " + fmt(item["given"]))
                title("expected", fmt(item["expected"]))
                title("measured", fmt(item["measured"]))
    elif mode == "audit":
        for label, ids in [
            ("assumptions", [f["id"] for f in data["facts"] if f["kind"] == "假设"]),
            ("unlinked", [f["id"] for f in data["facts"] if not f["linked"]]),
        ]:
            if ids:
                title(label, ", ".join(ids))
        if spec:
            for r in spec.rules.values():
                if r.question:
                    lines.append(r.key + "  " + r.question)
            for k, choice in spec.choices.items():
                lines.append(k + "  " + choice["question"])
        for row in data["fields"]:
            for h in row["hints"]:
                title("unit" if h.startswith("名称") else "untested", row["name"])
        for row in data["wideRanges"]:
            title("range", row["field"] + "  " + fmt(row["declared"]))
        for row in data["scopeQuestions"]:
            title("scopeHint", row["field"] + "  " + row["phrase"] + "  " + fmt(row["input"]))
        trace = data["trace"]
        if trace:
            for key in ("missingLines", "missingIds", "findings"):
                if trace[key]:
                    title(key, fmt(trace[key]))
            for i in trace["findings"]:
                item = trace["items"][i - 1]
                lines.append(item["note"])
                if item.get("scenario"):
                    title("scenario", item["scenario"])
    elif mode == "feasible":
        if data["conditional"]:
            title("conditional")

        def explain(row):
            title(row["kind"], str(row.get("id", "")) + "  " + t(row["result"]))
            for w in row.get("worlds", []):
                allowed = (
                    "[" + ", ".join(w["allowed"]) + "]" if "allowed" in w else fmt(w.get("answer"))
                )
                lines.append("  " + fmt(w["input"]) + " → " + allowed)
            for k in (
                "target",
                "earliest",
                "firstSeen",
                "unit",
                "allowed",
                "deadline",
                "metric",
                "limit",
                "used",
                "feature",
                "steps",
                "earliestGuaranteed",
                "missing",
            ):
                if k in row:
                    lines.append("  " + k + "=" + fmt(row[k]))

        for row in data["checks"]:
            explain(row)
            for target in row.get("targets", []):
                title(
                    "required" if target["required"] else "optional",
                    target["target"] + "  " + t(target["result"]),
                )
                for p in target["paths"]:
                    lines.append("  " + p["path"] + "  " + t(p["result"]))
                    for c in p["checks"]:
                        if c["result"] != "pass":
                            explain(c)
            for g in row.get("groups", []):
                lines.append(g["group"] + " → " + fmt(g["valid"]))
    title("hint")
    return "\n".join(lines)


def localized_error(lang, message):
    if lang == "zh":
        return "规格检查中止：" + message
    # Keep the original file location and user-provided identifiers intact.
    prefix = re.match(r"^(.*?\.req:\d+ )", message)
    location = prefix[0] if prefix else ""
    reason = message[len(location) :]
    for token, variants in {
        "未声明的词 ": "Unknown identifier|未宣言の名前|선언되지 않은 이름",
        "未声明结论 ": "Unknown output|未宣言の出力|선언되지 않은 출력",
        "名称不可用 ": "Invalid identifier|使用できない名前|사용할 수 없는 이름",
        "名称与 DSL 保留字冲突 ": "Reserved DSL word|DSL の予約語|DSL 예약어",
        "组合字符规范化后模块名重复": "Duplicate module after character composition|合成後にモジュール名が重複しています|문자 조합 후 모듈 이름 중복",
        "组合字符规范化后字段重复": "Duplicate field after character composition|合成後に項目名が重複しています|문자 조합 후 필드 이름 중복",
        "未声明依据 ": "Unknown source ID|未宣言の根拠 ID|선언되지 않은 근거 ID",
        "文件不存在 ": "File not found|ファイルがありません|파일을 찾을 수 없음",
        "缺少本地规格 ": "Missing module|モジュールがありません|모듈 없음",
        "请补全输入 ": "Missing inputs|入力不足|누락된 입력",
        "单位或类型不同 ": "Incompatible types or units|型または単位の不一致|타입 또는 단위 불일치",
        "输入不存在、重复或格式错误 ": "Invalid or duplicate input|不正または重複した入力|잘못되거나 중복된 입력",
        "未知 DSL 关键字 ": "Unknown DSL keyword|不明な DSL キーワード|알 수 없는 DSL 키워드",
        "bool 值请写 true 或 false": "Use true or false|true または false を指定してください|true 또는 false를 사용하세요",
        "表达式含有未定义的符号": "Invalid expression symbol|未定義の記号|정의되지 않은 기호",
        "未知类型或单位 ": "Unknown type or unit|未宣言の型または単位|알 수 없는 타입 또는 단위",
    }.items():
        if reason.startswith(token):
            detail = reason[len(token) :].split("。请使用 spec")[0]
            reason = variants.split("|")[LANGS.index(lang) - 1] + " " + detail
            break
    return tr(lang, "error") + "  " + location + reason
