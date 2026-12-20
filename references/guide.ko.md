# 요구사항 검토 시작하기

[中文](guide.zh.md)　·　[English](guide.en.md)　·　[日本語](guide.ja.md)

[한국어 소개로 돌아가기](../README.ko.md) · [검토 자료 읽는 법](../assets/reader.ko.md)

보상 지급에 실패하면 3초를 기다린 뒤 다시 시도할 수 있습니다. 여기에 “실패하면 곧바로 다시 시도할 수 있게 해 달라”는 변경 요청이 들어왔습니다. 같은 신청을 놓고 두 규칙의 결과가 언제부터 언제까지 달라지는지 확인해 보겠습니다.

## 현행 규칙 읽기

[retry.req](../assets/languages/ko/retry.req)에서는 지급을 시도한 직후부터 5초 뒤까지를 1초 단위로 다룹니다.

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

당일 수령 기회를 잃지 않도록 한다는 설계 의도만 보면 바로 재시도해도 되고 3초를 기다려도 됩니다. 대기 시간을 정한 근거는 F1입니다. R1에 있는 `[F1]` 을 따라가면 식의 근거를 찾을 수 있습니다.

정확히 3초가 됐을 때 재시도할 수 있는 이유는 `>=` 에 등호가 있기 때문입니다. E1과 E2가 이 차이를 검사합니다. E3에는 경과 시간이 없습니다. 지급에 성공했다면 명세에 정한 시간 범위 전체에서 재시도가 금지된다는 뜻입니다.

## 2초와 3초 비교하기

Python 3.11 이상으로 Skill 루트에서 실행하세요. `ask` 는 표준 라이브러리만 사용합니다.

```bash
python scripts/review.py --lang ko ask assets/languages/ko/retry.req 경과시간=2 지급성공=false
python scripts/review.py --lang ko ask assets/languages/ko/retry.req 경과시간=3 지급성공=false
```

두 경우 모두 R1이 적용됩니다. 2초에는 `재시도가능=false`, 3초에는 `재시도가능=true` 입니다. 실제 게임에서 4초가 돼야 버튼이 켜진다면 서버가 요청을 받는 시점과 화면에 반영되는 시점을 따로 확인해 보세요.

## 변경안 검사하기

[변경안](../assets/languages/ko/conflict.req)은 `import retry` 로 현행 명세를 불러온 뒤 R2를 추가합니다. 처음 실행할 때만 의존 패키지를 설치하세요.

```bash
python -m pip install --target .deps -r scripts/requirements.txt
python scripts/review.py --lang ko check assets/languages/ko/retry.req --strict
python scripts/review.py --lang ko check assets/languages/ko/conflict.req --fast
```

현행 명세는 검사를 통과합니다. 변경안에서는 지급에 실패한 직후인 0초에 R1은 재시도를 금지하고 R2는 허용합니다. 1초와 2초에도 충돌합니다. 3초부터는 둘 다 허용하므로 같은 결과를 내는 규칙이 중복된다는 보고도 나옵니다.

저라면 0초의 결과를 보여 주며 제안자에게 이렇게 묻겠습니다. “서버가 곧바로 다음 요청을 받아야 하나요? 아니면 버튼만 바로 표시하고 3초 후에 누를 수 있게 할까요?”

화면만 바꾼다면 R1을 유지하고 버튼 표시 조건을 따로 작성합니다. 대기 시간을 없애기로 했다면 R1을 명시적으로 교체하고 기존 사례를 다시 검사한 뒤 E1을 폐기하는 이유를 기록합니다.

## 원문과 대조하기

```bash
python scripts/review.py --lang ko pack assets/languages/ko/retry.req --source assets/languages/ko/source.txt
```

이 명령은 [원문](../assets/languages/ko/source.txt)과 명세를 하나의 검토 자료로 묶습니다. 분석 결과를 보지 않은 사람이나 독립된 AI에 이 자료만 전달해 3초 경계와 중복 수령 금지가 원문대로 작성됐는지 확인합니다. 조항에 참조가 있어도 계산식이 틀릴 수 있습니다.

[상태가 있는 예제](../assets/languages/ko/claim.req)에서는 카운트다운부터 수령 후 다시 버튼을 누르는 상황까지 살펴볼 수 있습니다. 다음 상태는 `next(남은시간)` 으로 씁니다. 다른 구문은 [검토 자료 읽는 법](../assets/reader.ko.md)을 참고하세요.

## 내 프로젝트에 적용하기

UTF-8로 저장한 `.req` 파일에 `spec` 을 하나만 둡니다. 각 문장은 첫 열에서 시작하고 이어지는 줄만 들여 씁니다. 문법 기호는 반각으로 쓰고 설명은 JSON 형식의 큰따옴표로 감쌉니다. 공통 정의는 같은 디렉터리에서 `import` 로 불러옵니다.

식별자는 영문자, 한자, 가나, 한글 음절, 반각 숫자와 밑줄을 사용해 60자 이내로 씁니다. 숫자로 시작하지 않도록 하고 `class` 같은 예약어는 피합니다. 파일명의 영문자는 소문자입니다. 현대 한글과 일본어 탁음·반탁음의 조합형과 분해형은 같은 이름으로 인식합니다. 따옴표 안의 원문은 그대로 유지합니다.

가정은 `assume`, 입력 제약은 `constraint`, 개별 출력의 적용 조건은 `applies` 로 적습니다. `na` 는 적용 대상에서 제외된다는 뜻입니다. 아직 결정하지 못한 값과 구분하세요.

`diff` 로 결과 차이를, `regress` 로 기존 요구사항을 검증합니다. 규칙을 추가할 때는 `impact`, 교체할 때는 `change` 로 영향을 확인합니다. `mutate` 와 `coverage` 로 테스트 누락을 찾습니다. 기기 조건은 별도 TOML에 기록해 `feasible --profile` 과 필요한 경우 `--catalog` 로 검토합니다.

`--lang ko` 는 요약과 검토 자료 안내를 한국어로 표시합니다. 기존 ID는 바뀌지 않습니다. `--json` 과 `batch` 출력에는 일부 중국어가 남아 있습니다. 종료 코드 1은 오류를, `--strict` 에서 2는 미해결 사항이나 위반을 뜻합니다.
