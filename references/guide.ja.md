# 要件レビュー入門

[中文](guide.zh.md)　·　[English](guide.en.md)　·　[한국어](guide.ko.md)

[日本語のトップに戻る](../README.ja.md) · [レビュー用の読み方](../assets/reader.ja.md)

正本となる仕様は一つに保ちます。項目名、単位、設計意図や説明はプロジェクトの用語に合わせます。新規プロジェクトでは、指定がなければ依頼文の言語を使います。レビュー結果は依頼者が希望する言語で説明し、言語が異なる場合は元の識別子を併記します。説明の翻訳に合わせて既存の名称や ID を変更しないでください。

## 実際に試す

Python 3.11 以降を使用し、Skill のディレクトリで実行します。ソルバー用の依存関係が必要な場合は `python -m pip install --target .deps -r scripts/requirements.txt` で導入します。[この例](../assets/languages/ja/retry.req)では、報酬の付与に失敗してからちょうど 3 秒経つと再試行できます。

```req
spec "報酬の付与に失敗したら再試行できるか"
intent "付与の失敗で当日の受け取り権を失わないようにする。"
fact F1 "付与に失敗してから3秒以上経過すれば再試行できる。それ以外は再試行できない。"

unit 秒
input 経過時間 : 秒[0..5]
input 付与できた : bool
output リトライ可能 : bool

rule R1 [F1]
    リトライ可能 = !付与できた && 経過時間 >= 3

case E1 given 経過時間=2, 付与できた=false expect リトライ可能=false
case E2 given 経過時間=3, 付与できた=false expect リトライ可能=true
case E3 given 付与できた=true expect リトライ可能=false
```

```bash
python scripts/review.py --lang ja check assets/languages/ja/retry.req --strict
python scripts/review.py --lang ja ask assets/languages/ja/retry.req 経過時間=3 付与できた=false
python scripts/review.py --lang ja check assets/languages/ja/conflict.req --fast
python scripts/review.py --lang ja pack assets/languages/ja/retry.req --source assets/languages/ja/source.txt
```

R1 は 2 秒では再試行を認めず、3 秒なら認めます。[変更案](../assets/languages/ja/conflict.req)の R2 は失敗直後から許可します。経過時間が 0 秒のとき、二つの規則が正反対の結果を要求します。どちらを変更するかは担当者に確認します。[状態の例](../assets/languages/ja/claim.req)では待ち時間と二重受領の防止を検査できます。

名前に含まれる濁点・半濁点付きの仮名や現代ハングルは、合成形と分解形を同じ名前として照合します。重複はエラーになります。引用符内の説明やメールアドレスはそのまま残ります。項目名には `class` などの予約語を避け、`playerClass` などを使います。

## 仕様の書き方とレビューの進め方

1. 操作者、対象、前提、発生順、単位、丸め、例外、観測できる結果を整理します。設計意図は `intent`、確定した根拠は `fact`、仮定は `assume` に書きます。「場合に限る」と「場合は必ず」を区別します。実装コードは含めません。
2. UTF-8 の .req ファイルに書きます。各文は行頭から始め、続きの行だけを字下げします。説明は JSON 形式の二重引用符で囲みます。各モジュールに `spec` を一つ置き、共通定義は同じディレクトリから `import` します。識別子は英字、漢字、ひらがな、カタカナ、ハングル音節、半角数字、下線を使い、先頭を数字にせず、60 文字以内にします。予約語は避け、ファイル名の英字は小文字にします。演算子と構文の記号は半角です。
3. 型、範囲、列挙型、入力、状態、出力を宣言します。規則には固定 ID と `[F1]` などの根拠を付けます。入力制約は `constraint`、適用条件は `applies` です。対象外の `na` と未決を区別します。境界の前後と境界そのものを `case` や独立した保証で検査します。次の状態は `next(残り時間)` と書きます。各構文の意味は[レビュー用の読み方](../assets/reader.ja.md)にあります。
4. `pack --source` で独立レビューの資料を作ります。権限のあるレビュアーにはこの資料だけを渡し、想定される問題や検査結果を先に伝えません。原文と条項を双方向に確認します。独立した確認ができなければ自己点検と明記します。`audit --source original.txt --review review.json` で対応漏れを調べます。資料 ID はそのまま使います。
5. `validate`、`ask`、`check` を目的に応じて実行します。実現可能性は `feasible --profile` と必要に応じて `--catalog` で確認します。判断時点で分かる事実、実行と観測の時刻、必須端末ごとの機能と予算を確認します。情報がなければ未確認として残します。技術的な前提は仕様とは別の TOML に置きます。
6. `diff impact change regress` で変更と既存の保証への影響を確認し、`mutate coverage` で検証漏れを探します。観測 JSON では真偽値、`na`、`next(残り時間)` などを使えます。利用者への影響、反例、仮定と選択肢を示し、承認と更新権限がある場合だけ正本を更新します。

`--lang ja` は要約とレビュー資料の説明を日本語にします。原文は変わりません。`--json` の詳細、`batch` の出力、一部の診断は機械処理用の形式や中国語の表記が残ります。必要な根拠を読み、日本語で結果を説明します。終了コード 1 は入力や実行のエラーです。`--strict` で未解決や違反がある場合は 2 です。合格はモデル化した範囲に限ります。
