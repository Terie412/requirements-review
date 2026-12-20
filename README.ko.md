# requirements-review · 요구사항 검토

[中文](README.md)　·　[English](README.en.md)　·　[日本語](README.ja.md)

게임 디자이너가 “앞으로 고정 피해는 모든 보호막을 관통한다”라고 제안했습니다. 전투 팀은 특수 보호막을 손봐야 한다는 걸 압니다. 그런데 튜토리얼의 마지막 과제가 보호막으로 고정 피해를 막는 것이라는 사실은 누가 떠올릴까요?

이 Codex Skill은 자연어로 쓴 요구사항을 검사 가능한 `.req` 명세로 정리합니다. 구현 전에 규칙 간 충돌, 빠진 조건, 의도하지 않은 변화를 찾고 문제를 재현하는 입력과 조작 순서, 담당자가 판단할 사항을 보여 줍니다. 명세와 명시적으로 제공한 기기 정보 및 관측 자료를 사용하며 게임 엔진과 구현 코드에 의존하지 않습니다.

**[시작 안내서](references/guide.ko.md) · [검토 자료 읽는 법](assets/reader.ko.md) · [Skill 지침](SKILL.md)**

다음 상세 자료는 중국어로 작성되어 있습니다. [검토 사례](references/walkthrough.md) · [DSL 문법](references/dsl.md) · [분석 방법](references/methods.md) · [기술적 실현 가능성](references/feasibility.md) · [지원 기기](references/targets.md) · [명령어 설명서](references/cli.md)

## 네 언어가 같은 DSL을 씁니다

보상 지급에 실패하고 3초 이상 지났으면 재시도를 허용하고, 나머지 경우에는 허용하지 않습니다. 키워드와 연산자, 불리언 값은 공통으로 사용합니다. 필드명과 설명은 프로젝트에서 쓰는 언어로 작성합니다.

| 언어 | 규칙 | 전체 명세 |
| --- | --- | --- |
| 中文 | `rule R1 [F1] 允许重试 = !发放成功 && 已等待 >= 3` | [重试](assets/languages/zh/retry.req) |
| English | `rule R1 [F1] canRetry = !grantSucceeded && elapsed >= 3` | [Retry](assets/languages/en/retry.req) |
| 日本語 | `rule R1 [F1] リトライ可能 = !付与できた && 経過時間 >= 3` | [再試行](assets/languages/ja/retry.req) |
| 한국어 | `rule R1 [F1] 재시도가능 = !지급성공 && 경과시간 >= 3` | [재시도](assets/languages/ko/retry.req) |

`python scripts/review.py --lang ko check assets/languages/ko/conflict.req` 로 한국어 보고서를 확인할 수 있습니다. 보고서의 언어를 바꿔도 필드명과 조항 ID는 원문 그대로 유지됩니다.

## 변경 제안이 기준 명세에 반영되기까지

<p align="center">
  <img src="assets/review-flow.ko.svg" width="720" alt="게임 디자이너가 변경을 제안하면 AI가 조항을 작성하고 별도로 원문과 대조합니다. 현행 명세 V1 사본에 반영한 V2를 검토하고 담당자가 보완을 요청하거나 승인합니다.">
</p>

명세 초안을 검토할 때는 규칙의 일관성, 변경 전후의 차이, 기존 요구사항의 충족 여부, 기술적 실현 가능성을 확인합니다. 필요하면 다른 방법도 활용합니다. 보호막 관통을 예로 들면 먼저 영웅이 잃는 체력이 얼마나 달라지는지 비교한 뒤 튜토리얼을 끝낼 수 있는지 검사합니다.

팀에서 유지하는 기준 명세는 하나입니다. 원문은 초안을 작성하고 대조할 때 사용합니다. 승인 후에는 규칙, 경계 조건, 설계 의도, 인수 조건을 확인할 사례를 함께 관리합니다. 변경 이력과 이유는 버전 관리 기록에 남깁니다. [세부 절차 보기(중국어)](references/workflow.md)

## 실제 명세 살펴보기

[retry.req](assets/languages/ko/retry.req)에서는 보상 지급에 실패하면 정확히 3초 후부터 재시도할 수 있습니다. 이미 성공했다면 아무리 기다려도 재시도할 수 없습니다.

```req
spec "보상 지급에 실패하면 다시 시도할 수 있는가"
intent "지급에 실패해도 당일 보상 수령 기회를 잃지 않아야 한다."
fact F1 "지급에 실패한 뒤 3초 이상 지났으면 다시 시도할 수 있다. 그 외에는 다시 시도할 수 없다."

unit 초
input 경과시간 : 초[0..5]
input 지급성공 : bool
output 재시도가능 : bool

rule R1 [F1]
    재시도가능 = !지급성공 && 경과시간 >= 3

case E1 given 경과시간=2, 지급성공=false expect 재시도가능=false
case E2 given 경과시간=3, 지급성공=false expect 재시도가능=true
case E3 given 지급성공=true expect 재시도가능=false
```

## Codex에서 사용하기

[SKILL.md](SKILL.md) 경로를 Codex에 알려 주거나 개인 skills 디렉터리에 저장소를 `requirements-review` 라는 이름으로 설치하세요. Skill을 사용할 수 있는 대화에서 다음과 같이 요청해 보세요.

> $requirements-review 로 이 변경안을 검토해 주세요. 원문과 대조한 뒤 현행 명세와 충돌하거나 조건이 빠진 부분을 구체적인 사례로 설명해 주세요. 승인된 규칙은 변경하지 마세요.

원문 검토와 검토 자료 작성에는 게임 프로젝트가 필요하지 않습니다. 저장소 루트에서 Python 3.11 이상으로 실행하세요. 짧은 이름은 중국어로 작성된 [기본 예제](assets/examples)를 가리킵니다. 직접 작성한 파일은 `assets/languages/ko/retry.req` 처럼 경로를 지정하세요.

```bash
python scripts/review.py --lang ko validate welcome
python scripts/review.py --lang ko finite conflict
```

솔버 검사와 상태 경로 탐색, 속성 기반 테스트에 필요한 패키지는 Skill 디렉터리에 설치하세요.

```bash
python -m pip install --target .deps -r scripts/requirements.txt
python scripts/review.py --lang ko check conflict
python scripts/review.py --lang ko impact pierce
python scripts/review.py --lang ko diff after_hit change
python scripts/review.py --lang ko regress after_hit change
```

| 예제 | 확인할 내용 |
| --- | --- |
| `check conflict` | 여섯 가지 조합 중 고정 피해와 실체 보호막이 만날 때 두 규칙이 반대 결과를 요구합니다. |
| `impact pierce` | 예외를 없애면 피격 결과가 달라지고 튜토리얼 L4를 완료할 수 없습니다. |
| `diff after_hit change` | 아홉 항목 중 여덟 항목에서 결과가 바뀌는 입력을 찾습니다. 집계용 피해량은 같습니다. |
| `regress after_hit change` | E2와 E3이 실패합니다. 사망 방지 효과가 있으면 쓰러지지 않는다는 보장은 유지됩니다. |

## 지원하는 모든 기기에서 가능한가요?

두 번째 피격 후 187.5밀리초가 지나면 조작이 가능해야 합니다. 25밀리초마다 판정하면 가장 빨라도 200밀리초가 지나야 합니다. 초당 80회로 올리면 시간은 맞습니다. 하지만 매번 스냅샷을 저장하면 3초 분량의 기록이 154,880바이트에서 308,480바이트로 늘어 192 KiB의 한도를 넘습니다.

같은 [요구사항](assets/feasibility/window.req)을 [두 가지 구성](assets/feasibility/budget.toml)과 [기기 지원 정책](assets/feasibility/window.toml)에 대조합니다. 첫 명령은 각 구성이 실패하는 이유를 보여 줍니다. 그다음 외장 및 내장 GPU에서 승인된 경로와 표본이 부족한 기기를 확인합니다. 마지막으로 마이크로초 단위의 경계와 25밀리초 간격의 관측을 비교합니다. 가상 데이터이며 `已过` 는 원래 명세의 필드명입니다.

```bash
python scripts/review.py --lang ko feasible assets/feasibility/window.req --profile assets/feasibility/budget.toml
python scripts/review.py --lang ko feasible assets/feasibility/window.req --profile assets/feasibility/window.toml --catalog assets/feasibility/devices.toml
python scripts/review.py --lang ko coverage assets/feasibility/window.req --observations assets/feasibility/timing.json --grid 已过=25000
```

## 경계 조건을 바꾸면 테스트가 잡아낼까요?

수령 코드는 발급 후 정확히 30분까지 유효합니다. 29분과 31분만 검사하면 30분을 제외해도 테스트가 통과합니다. 다른 팀에서 작성한 수동 확인용 규칙에는 정확히 30분인 경우도 명시돼 있습니다.

```bash
python scripts/review.py --lang ko audit delivery --source assets/examples/delivery_source.txt --review assets/examples/delivery_review.json
python scripts/review.py --lang ko coverage delivery --observations assets/examples/delivery_observations.json
python scripts/review.py --lang ko mutate delivery --kind boundary
python scripts/review.py --lang ko mutate delivery --kind boundary --index assets/examples/review_lab.list
python scripts/review.py --lang ko change fees fees_v2
```

첫 명령은 검토 기록 예제에서 명세에 빠진 요구사항을 찾습니다. 다음으로 30분에 해당하는 관측이 없는 것을 확인합니다. 이어지는 두 번의 변이 테스트는 메모리에서만 경계를 바꿉니다. 관련 명세를 함께 검사하면 P3이 오류를 찾습니다. 마지막 명령은 삭제된 기존 사례도 확인합니다. [검사 절차와 결과 해석(중국어)](references/review-quality.md)

## 결과 해석하기

- 독립 AI 검토는 원문과 명세를 양방향으로 대조합니다. 독립 검토가 불가능하면 자체 점검으로 명시합니다. 스크립트는 원문을 외부로 전송하지 않습니다.
- 정적 검사, 열거, SMT/Z3으로 구조와 조건 누락, 충돌, 수치 경계를 확인합니다. 모델 검사는 도달 가능한 상태와 무한 대기를 조사합니다. 속성 기반 테스트는 실패하는 조작 순서를 찾습니다.
- 차이 분석과 회귀 검증으로 바뀐 동작과 깨진 기존 약속을 구분합니다. 실현 가능성은 주어진 아키텍처, 기기, 측정 자료를 바탕으로 판단합니다.
- 변이 테스트는 잘못된 변경을 검출할 수 있는지 확인합니다. 커버리지는 필드, 조건, 경계, 구간, 상태 전이를 나눠 봅니다. 관측 로그가 없으면 명세의 사례만 대상으로 합니다.

원문과 명세에서 모두 빠진 내용은 찾지 못할 수 있습니다. 검사 결과는 명시한 범위에서만 유효합니다. [독립 검토에서 찾은 두 가지 오류(중국어)](references/cross-review.md)

## 라이선스

이 프로젝트에는 [MIT + NO CLAUDE 라이선스(MITNC-1.0)](LICENSE)가 적용됩니다. 허가 대상인 제3자는 이 프로젝트를 사용, 수정, 재배포하고 상업적으로 이용할 수 있습니다. 제2조는 Anthropic과 해당 조항에 명시된 관계자를 허가 대상에서 제외합니다. 재배포할 때는 저작권 고지, 이용 허가 고지 및 제2조의 제한 사항을 유지해야 합니다.
