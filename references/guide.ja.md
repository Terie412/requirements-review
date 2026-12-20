# 要件レビュー入門

[中文](guide.zh.md)　·　[English](guide.en.md)　·　[한국어](guide.ko.md)

[日本語のトップに戻る](../README.ja.md) · [レビュー用の読み方](../assets/reader.ja.md)

報酬の付与に失敗したら、3 秒待ってから再試行できる。ここに「失敗したらすぐに再試行できるようにしたい」という変更案が届きました。同じ申請を例に、現行仕様と変更案がどの時点で食い違うかを調べます。

## 現行の規則を読む

[retry.req](../assets/languages/ja/retry.req) では、付与を試みた直後から 5 秒後までを 1 秒単位で扱います。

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

当日の受け取り権を失わないという設計意図だけなら、すぐに再試行できても、3 秒待っても構いません。待ち時間を定めているのは F1 です。R1 にある `[F1]` から式の根拠をたどれます。

ちょうど 3 秒のときに再試行できるのは、`>=` に等号があるからです。E1 と E2 はこの境界を確かめます。E3 には経過時間の指定がありません。付与に成功していれば、範囲内のどの時刻でも再試行できないという意味です。

## 2 秒後と 3 秒後を比べる

Python 3.11 以降を使い、Skill のルートで実行します。`ask` は標準ライブラリだけで動きます。

```bash
python scripts/review.py --lang ja ask assets/languages/ja/retry.req 経過時間=2 付与できた=false
python scripts/review.py --lang ja ask assets/languages/ja/retry.req 経過時間=3 付与できた=false
```

どちらにも R1 が適用されます。2 秒後は `リトライ可能=false`、3 秒後は `リトライ可能=true` です。実機でボタンが光るのが 4 秒後だったら、サーバーが申請を受け付ける時刻と画面に反映される時刻を分けて調べます。

## 変更案を検査する

[変更案](../assets/languages/ja/conflict.req) は `import retry` で現行仕様を読み込み、R2 を追加します。初回だけ依存パッケージをインストールしてください。

```bash
python -m pip install --target .deps -r scripts/requirements.txt
python scripts/review.py --lang ja check assets/languages/ja/retry.req --strict
python scripts/review.py --lang ja check assets/languages/ja/conflict.req --fast
```

現行仕様の検査は通ります。変更案では、失敗直後の 0 秒で R1 が再試行を禁止し、R2 が許可します。1 秒後と 2 秒後にも矛盾します。3 秒後には両方が許可するので、同じ結果を返す規則の重複も報告されます。

私なら 0 秒の例を見せて、提案者にこう聞きます。「すぐに次の申請を受け付けたいですか。それともボタンはすぐに表示し、3 秒後に押せるようにしますか」

表示だけを変えるなら R1 を残し、ボタンの表示条件を別に書けます。待ち時間をなくすなら R1 を明示的に置き換え、既存の例を再検査し、E1 を廃止する理由を記録します。

## 原文と照合する

```bash
python scripts/review.py --lang ja pack assets/languages/ja/retry.req --source assets/languages/ja/source.txt
```

このコマンドで[原文](../assets/languages/ja/source.txt)と仕様をまとめた資料ができます。分析結果を知らない人や独立した AI にこの資料だけを渡し、3 秒の境界と二重受領の禁止が原文どおりか確認してもらいます。条項に参照先があっても、式が正しいとは限りません。

[状態を持つ例](../assets/languages/ja/claim.req)では、カウントダウンから受け取り後の再操作までを追えます。次の状態は `next(残り時間)` と書きます。各構文の意味は[レビュー資料の読み方](../assets/reader.ja.md)を参照してください。

## 自分のプロジェクトで使うとき

UTF-8 の `.req` ファイルに `spec` を一つ置きます。各文は行頭から始め、続きの行だけを字下げします。構文記号は半角、説明は JSON 形式の二重引用符で囲みます。共通定義は同じディレクトリから `import` します。

識別子は英字、漢字、仮名、ハングル音節、半角数字、下線で 60 文字以内です。数字で始めず、`class` などの予約語を避けます。ファイル名の英字は小文字です。濁点・半濁点付きの仮名や現代ハングルは合成形と分解形を同じ名前として扱います。引用符内の原文は変わりません。

仮定は `assume`、入力の制約は `constraint`、個々の出力の適用条件は `applies` に書きます。`na` は適用対象外を表し、未決とは区別します。

`diff` で結果の差、`regress` で既存の要件、`impact` で追加の影響、`change` で置き換えの影響を調べます。検証漏れには `mutate` と `coverage` を使います。端末の条件は別の TOML にまとめ、`feasible --profile` と必要に応じて `--catalog` で検証します。

`--lang ja` は要約とレビュー資料の説明を日本語にします。既存の ID は変わりません。`--json` と `batch` の出力には一部中国語が残ります。終了コード 1 はエラー、`--strict` での 2 は未解決事項または違反を示します。
