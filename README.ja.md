# requirements-review · 要件レビュー

[中文](README.md)　·　[English](README.en.md)　·　[한국어](README.ko.md)

「確定ダメージはすべてのシールドを貫通するようにしたい」とゲームデザイナーが提案しました。バトル担当は特殊シールドの調整に気づきます。では、チュートリアルの最終課題が「シールドで確定ダメージを防ぐ」だったことに、誰が気づくでしょうか。

この Codex Skill は、自然言語の要件を検査可能な `.req` 仕様にまとめます。実装前に規則の矛盾、条件の漏れ、意図しない変更を探し、問題を再現する入力や操作手順と、担当者の判断が必要な点を示します。使用するのは仕様と明示的に渡された機器情報や観測データです。ゲームエンジンや実装には依存しません。

**[入門ガイド](references/guide.ja.md) · [レビュー用の読み方](assets/reader.ja.md) · [Skill の指示](SKILL.md)**

中国語の詳しい資料もあります。[レビュー事例](references/walkthrough.md) · [DSL の構文](references/dsl.md) · [分析手法](references/methods.md) · [実現可能性](references/feasibility.md) · [対応端末](references/targets.md) · [コマンド一覧](references/cli.md)

## 4 言語で共通の DSL を使う

「報酬の付与に失敗してから 3 秒以上経過すれば再試行でき、それ以外はできない」という同じ要件です。キーワード、演算子、真偽値は共通です。項目名と説明にはプロジェクトの用語を使います。

| 言語 | 規則 | 仕様全体 |
| --- | --- | --- |
| 中文 | `rule R1 [F1] 允许重试 = !发放成功 && 已等待 >= 3` | [重试](assets/languages/zh/retry.req) |
| English | `rule R1 [F1] canRetry = !grantSucceeded && elapsed >= 3` | [Retry](assets/languages/en/retry.req) |
| 日本語 | `rule R1 [F1] リトライ可能 = !付与できた && 経過時間 >= 3` | [再試行](assets/languages/ja/retry.req) |
| 한국어 | `rule R1 [F1] 재시도가능 = !지급성공 && 경과시간 >= 3` | [재시도](assets/languages/ko/retry.req) |

`python scripts/review.py --lang ja check assets/languages/ja/conflict.req` で日本語の結果を確認できます。報告の言語を変えても、項目名や条項 ID は元のままです。

## 提案を現行仕様に反映するまで

<p align="center">
  <img src="assets/review-flow.ja.svg" width="720" alt="ゲームデザイナーが変更を提案し、AI が条項を作成して別の視点で原文と照合します。現行仕様 V1 のコピーに統合した V2 をレビューし、責任者が差し戻すか承認するかを判断します。">
</p>

候補仕様のレビューでは、整合性、仕様の差分、既存要件への影響、技術的な実現可能性を確認します。必要に応じてほかの手法も使います。シールド貫通の例では、変更前後の残り HP を比較し、次にチュートリアルをクリアできるか検証します。

チームで管理する現行仕様は一つです。原文をもとに条項を作成して別途照合し、承認後は規則、境界条件、設計意図、受け入れ例を一緒に保管します。変更履歴と理由はバージョン管理に残します。[詳しい手順（中国語）](references/workflow.md)

## 実際の仕様を読む

[retry.req](assets/languages/ja/retry.req) では、失敗してからちょうど 3 秒で再試行できます。すでに付与に成功していれば、何秒待っても再試行できません。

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

## Codex で試す

[SKILL.md](SKILL.md) のパスを Codex に渡すか、個人の skills ディレクトリにリポジトリを `requirements-review` という名前で配置します。Skill が使える会話で次のように依頼してください。

> $requirements-review でこの変更案をレビューしてください。原文と照合した上で、現行仕様と矛盾する箇所や条件の漏れを具体例で示してください。承認済みの規則は変更しないでください。

原文の確認とレビュー資料の作成にはゲームプロジェクトは不要です。コマンドは Python 3.11 以降で、リポジトリのルートから実行します。短い名前は中国語の[付属例](assets/examples)を指します。自分の仕様を使う場合は `assets/languages/ja/retry.req` のようにパスを指定します。

```bash
python scripts/review.py --lang ja validate welcome
python scripts/review.py --lang ja finite conflict
```

ソルバーによる検査、操作履歴の探索、プロパティベーステストには依存パッケージを導入します。

```bash
python -m pip install --target .deps -r scripts/requirements.txt
python scripts/review.py --lang ja check conflict
python scripts/review.py --lang ja impact pierce
python scripts/review.py --lang ja diff after_hit change
python scripts/review.py --lang ja regress after_hit change
```

| コマンド例 | 確認できること |
| --- | --- |
| `check conflict` | 6 通りのうち、確定ダメージと実体シールドの組み合わせで答えが矛盾する。 |
| `impact pierce` | 例外を削除すると被弾時の結果が変わり、チュートリアルの L4 を達成できなくなる。 |
| `diff after_hit change` | 9 項目中 8 項目で結果が変わる入力が見つかる。集計用のダメージは変わらない。 |
| `regress after_hit change` | E2 と E3 が失敗する。死亡を防ぐ効果があれば倒れないという保証は成立する。 |

## すべての対応端末で実現できるか

2 回目の被弾時には 187.5 ミリ秒後に操作できる必要があります。25 ミリ秒ごとに判定する場合、最も早くて 200 ミリ秒後です。毎秒 80 回に増やすと時刻は合いますが、毎回スナップショットを保存すると 3 秒分の履歴が 154,880 バイトから 308,480 バイトに増え、上限の 192 KiB を超えます。

同じ[要件](assets/feasibility/window.req)を[二つの構成](assets/feasibility/budget.toml)と[端末別の対応方針](assets/feasibility/window.toml)に照らして調べます。順に、各構成が失敗する理由、単体 GPU と内蔵 GPU の対応経路と証拠不足の端末、マイクロ秒単位の境界と 25 ミリ秒ごとの観測の違いが分かります。データは架空です。`已过` は元の仕様の項目名です。

```bash
python scripts/review.py --lang ja feasible assets/feasibility/window.req --profile assets/feasibility/budget.toml
python scripts/review.py --lang ja feasible assets/feasibility/window.req --profile assets/feasibility/window.toml --catalog assets/feasibility/devices.toml
python scripts/review.py --lang ja coverage assets/feasibility/window.req --observations assets/feasibility/timing.json --grid 已过=25000
```

## 境界を一つ変えるとテストは失敗するか

受け取りコードは発行からちょうど 30 分でも有効です。29 分と 31 分しか試さなければ、30 分を含め忘れてもテストを通過します。別のチームが作った手動確認用の要件には、30 分ちょうどの扱いが明記されています。

```bash
python scripts/review.py --lang ja audit delivery --source assets/examples/delivery_source.txt --review assets/examples/delivery_review.json
python scripts/review.py --lang ja coverage delivery --observations assets/examples/delivery_observations.json
python scripts/review.py --lang ja mutate delivery --kind boundary
python scripts/review.py --lang ja mutate delivery --kind boundary --index assets/examples/review_lab.list
python scripts/review.py --lang ja change fees fees_v2
```

最初のコマンドではレビュー記録の例から転記漏れを探し、次に 30 分の観測がないことを確認します。続く 2 回の試行はメモリ上で境界を変更します。関連する要件を含めると P3 が誤りを検出します。最後のコマンドでは削除された受け入れ例も調べます。[検査手順と結果の読み方（中国語）](references/review-quality.md)

## 結果をどう判断するか

- AI による独立レビューは原文と仕様を双方向に照合します。独立した確認ができなければ自己点検と明記します。スクリプトが原文を外部に送ることはありません。
- 静的検査、列挙、SMT/Z3 で構文、条件の漏れ、矛盾、数値境界を調べます。モデル検査は到達できる状態や無限待ちを調べ、プロパティベーステストは失敗する操作列を探します。
- 差分分析と回帰検証は変更点と既存の保証が破られる箇所を示します。実現可能性の判定には構成、対応端末、測定結果などの根拠が必要です。
- ミューテーションテストは誤った変更を検出できるか確認します。カバレッジは項目、条件、境界、区分、状態遷移に分けて確認します。ログがなければ仕様の例だけを対象にします。

原文と仕様の両方に抜けている内容は見つからないことがあります。検査に合格したという結論は定義した範囲に限ります。[独立レビューで見つかった二つの誤り（中国語）](references/cross-review.md)

## ライセンス

本プロジェクトには [MIT + NO CLAUDE ライセンス（MITNC-1.0）](LICENSE) を適用します。許諾の対象となる第三者は、利用、改変、再配布、商用利用ができます。第 2 条は Anthropic および同条に定める関係者を許諾の対象から除外しています。再配布の際は、著作権表示、許諾表示および第 2 条の制限を維持してください。
