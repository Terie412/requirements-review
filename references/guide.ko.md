# 요구사항 검토 시작하기

[中文](guide.zh.md)　·　[English](guide.en.md)　·　[日本語](guide.ja.md)

[한국어 소개로 돌아가기](../README.ko.md) · [검토 자료 읽는 법](../assets/reader.ko.md)

기준 명세는 하나만 유지합니다. 필드명, 단위, 설계 의도와 설명에는 프로젝트의 업무 용어를 사용하세요. 새 프로젝트라면 별도 지시가 없는 한 요청문의 언어를 따릅니다. 검토 결과는 사용자가 원하는 언어로 설명하고 언어가 다를 때는 원래 식별자도 함께 표기하세요. 설명을 번역할 때 기존 이름과 ID를 바꾸지 마세요.

## 직접 실행하기

Python 3.11 이상을 사용하여 Skill 디렉터리에서 실행하세요. 솔버에 필요한 패키지가 없다면 `python -m pip install --target .deps -r scripts/requirements.txt`로 설치할 수 있습니다. [이 예제](../assets/languages/ko/retry.req)에서는 보상 지급에 실패하고 정확히 3초가 지나면 다시 시도할 수 있습니다.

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

```bash
python scripts/review.py --lang ko check assets/languages/ko/retry.req --strict
python scripts/review.py --lang ko ask assets/languages/ko/retry.req 경과시간=3 지급성공=false
python scripts/review.py --lang ko check assets/languages/ko/conflict.req --fast
python scripts/review.py --lang ko pack assets/languages/ko/retry.req --source assets/languages/ko/source.txt
```

R1은 2초에 재시도를 막고 3초에 허용합니다. [변경안](../assets/languages/ko/conflict.req)의 R2는 지급 실패 직후에도 재시도를 허용합니다. 경과 시간이 0초일 때 두 규칙이 정반대의 결과를 요구합니다. 어떤 약속을 바꿀지는 담당자에게 확인하세요. [상태 예제](../assets/languages/ko/claim.req)에서는 대기 시간과 중복 수령 방지를 확인할 수 있습니다.

이름에 쓰인 현대 한글 음절과 일본어 탁음·반탁음은 조합형과 분해형을 같은 이름으로 인식합니다. 중복된 이름은 오류로 처리합니다. 따옴표 안의 설명과 이메일 주소는 원문을 유지합니다. 필드명에는 `class` 같은 예약어를 피하고 `playerClass` 등을 쓰세요.

## 명세 작성 및 검토 절차

1. 행위자, 대상, 전제, 발생 순서, 단위, 반올림 방식, 예외와 관측할 수 있는 결과를 정리하세요. 설계 의도는 `intent`, 확정된 근거는 `fact`, 확인이 필요한 가정은 `assume`에 적습니다. 필요조건과 충분조건을 구분하세요. 구현 코드는 포함하지 않습니다.
2. UTF-8로 작성한 .req 파일을 사용합니다. 문장은 첫 열에서 시작하고 이어지는 행만 들여 씁니다. 설명은 JSON 형식의 큰따옴표로 감쌉니다. 모듈마다 `spec`을 하나 두고 같은 디렉터리의 공통 정의는 `import`로 참조합니다. 식별자에는 영문자, 한자, 히라가나, 가타카나, 한글 음절, 숫자와 밑줄을 사용합니다. 숫자로 시작하지 않고 60자 이내로 작성하며 예약어는 피합니다. 파일명의 영문자는 소문자입니다. 연산자와 구문 기호는 반각을 사용합니다.
3. 타입, 범위, 열거형, 입력, 상태와 출력을 선언합니다. 각 규칙에 고정 ID와 `[F1]` 같은 근거를 붙입니다. 허용 입력은 `constraint`, 적용 조건은 `applies`로 표시합니다. 적용 대상이 아닌 `na`와 미결 값을 구분하세요. 경계 직전과 경계값, 직후를 `case` 또는 독립적인 보장으로 검증합니다. 다음 상태는 `next(남은시간)`으로 씁니다. 구문별 의미는 [검토 자료 읽는 법](../assets/reader.ko.md)을 참고하세요.
4. `pack --source`로 독립 검토 자료를 준비합니다. 권한이 있는 검토자에게 해당 자료만 제공하고 예상 오류나 검사 결과는 미리 알려 주지 마세요. 원문과 조항을 양방향으로 대조합니다. 독립적인 검토를 하지 못했으면 자체 점검이라고 표시합니다. 자료 ID를 그대로 보존하고 `audit --source original.txt --review review.json`으로 참조 누락을 확인합니다.
5. 목적에 따라 `validate`, `ask`, `check`를 실행합니다. 기술적 실현 가능성은 `feasible --profile`과 필요시 `--catalog`로 확인합니다. 결정 시점에 알 수 있는 사실, 실행 시각과 관측 시각, 필수 기기별 기능과 예산을 함께 검토합니다. 근거가 부족하면 미확인으로 둡니다. 기술적 전제는 별도 TOML에 보관합니다.
6. `diff impact change regress`로 변경과 기존 약속에 미치는 영향을 확인하고 `mutate coverage`로 검증 누락을 찾습니다. 관측 JSON에는 불리언 값과 `na`, `next(남은시간)` 같은 키를 쓸 수 있습니다. 사용자에게 미치는 영향, 반례, 가정과 대안을 설명합니다. 승인과 수정 권한이 있을 때만 기준 명세를 바꾸세요.

`--lang ko`는 요약과 검토 자료의 안내문을 한국어로 표시합니다. 원문은 바뀌지 않습니다. `--json`의 상세 결과와 `batch` 출력, 일부 진단에는 기계 처리용 형식과 중국어 문구가 유지됩니다. 근거를 확인하고 결과를 한국어로 설명하세요. 종료 코드 1은 입력이나 실행 오류입니다. `--strict`에서 미결 사항이나 위반이 있으면 2입니다. 통과 결과는 모델링한 범위에만 적용합니다.
