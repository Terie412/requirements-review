# requirements-review · Requirements review

[中文](README.md)　·　[日本語](README.ja.md)　·　[한국어](README.ko.md)

A game designer asks for true damage to bypass every shield. The combat team knows which shields will change. Who remembers that the last step of the tutorial asks new players to block true damage with a shield?

This Codex Skill turns requests into `.req` specifications. Reviewers can see which rules conflict, which cases are missing and who would see a different result. The checker shows the inputs or sequence of actions that reproduce a problem. It works with the specification and any device profiles or observations you supply, independently of the game engine and application code.

**[Quick start](references/guide.en.md) · [Reviewer reference](assets/reader.en.md) · [Skill instructions](SKILL.md)**

Detailed manuals in Chinese cover the [walkthrough](references/walkthrough.md), [DSL](references/dsl.md), [methods](references/methods.md), [feasibility](references/feasibility.md), [devices](references/targets.md) and [CLI](references/cli.md).

## One DSL in four languages

Allow a retry exactly when the reward grant failed and at least three seconds have elapsed. Keywords, operators and Boolean constants stay the same. Write the domain terms and explanations in the project's language.

| Language | Rule | Full specification |
| --- | --- | --- |
| 中文 | `rule R1 [F1] 允许重试 = !发放成功 && 已等待 >= 3` | [重试](assets/languages/zh/retry.req) |
| English | `rule R1 [F1] canRetry = !grantSucceeded && elapsed >= 3` | [Retry](assets/languages/en/retry.req) |
| 日本語 | `rule R1 [F1] リトライ可能 = !付与できた && 経過時間 >= 3` | [再試行](assets/languages/ja/retry.req) |
| 한국어 | `rule R1 [F1] 재시도가능 = !지급성공 && 경과시간 >= 3` | [재시도](assets/languages/ko/retry.req) |

Run `python scripts/review.py --lang en check assets/languages/en/conflict.req` to see where immediate retries conflict with the three-second wait. Change `--lang` to switch the report language. The field names stay the same.

## How a request becomes an approved change

<p align="center">
  <img src="assets/review-flow.en.svg" width="720" alt="A game designer proposes a change. AI drafts clauses and a separate review checks them against the request. Merge into a copy of V1 for review. The owner can send V2 back for clarification or approve an update.">
</p>

Review the proposal for internal consistency, changes in behavior, regressions and technical feasibility. Use other checks as needed. For example, compare how much health the hero loses before and after the shield change, then check whether a player can still finish the tutorial.

The team maintains a single approved specification. Use the original request for drafting and independent review. Keep the current rules, boundaries, design intent and acceptance cases together. Record prior decisions and their reasons in version control. The owner decides whether to approve the change. See the [workflow in Chinese](references/workflow.md).

## What the DSL looks like

In [retry.req](assets/languages/en/retry.req), a failed grant allows another attempt at three seconds. A successful grant rules it out at every time in scope.

```req
spec "Can the player retry a failed reward claim?"
intent "A failed attempt must not use up the daily reward."
fact F1 "The player can retry if and only if the grant failed and at least three seconds have elapsed."

unit Seconds
input elapsed : Seconds[0..5]
input grantSucceeded : bool
output canRetry : bool

rule R1 [F1]
    canRetry = !grantSucceeded && elapsed >= 3

case E1 given elapsed=2, grantSucceeded=false expect canRetry=false
case E2 given elapsed=3, grantSucceeded=false expect canRetry=true
case E3 given grantSucceeded=true expect canRetry=false
```

## Try the Skill

Point Codex to [SKILL.md](SKILL.md) or install the repository as `requirements-review` in your personal skills directory. Once the Skill is available, try this request.

> Use $requirements-review to compare this proposal with the original request and the current specification. Show concrete cases where rules conflict or leave a gap. Leave approved rules unchanged.

You can review a draft and create a packet without a game project. Run the CLI with Python 3.11 or newer from the repository root. Short names select [bundled examples](assets/examples) with Chinese domain terms. Use a file path such as `assets/languages/en/retry.req` for a specific project.

```bash
python scripts/review.py --lang en validate welcome
python scripts/review.py --lang en finite conflict
```

For solver checks, paths through states and property-based testing, install the dependencies in the Skill directory.

```bash
python -m pip install --target .deps -r scripts/requirements.txt
python scripts/review.py --lang en check conflict
python scripts/review.py --lang en impact pierce
python scripts/review.py --lang en diff after_hit change
python scripts/review.py --lang en regress after_hit change
```

| Example | What to look for |
| --- | --- |
| `check conflict` | Out of six input combinations, true damage against a solid shield produces opposite answers. |
| `impact pierce` | Removing the exception changes hit resolution and makes tutorial step L4 impossible. |
| `diff after_hit change` | Eight of nine outputs can change. Recorded damage stays the same. |
| `regress after_hit change` | E2 and E3 fail. The protection against death still holds. |

## Can every supported device meet the requirement?

On the second hit, control must return after 187.5 ms. With 25 ms updates the first eligible step is at 200 ms. Updating 80 times per second fixes that timing issue. Saving a snapshot every step then grows the example's three-second history from 154,880 to 308,480 bytes, over the 192 KiB budget.

Compare the [requirement](assets/feasibility/window.req) against [two configurations](assets/feasibility/budget.toml) and a [device policy](assets/feasibility/window.toml). The first command explains each failure. The second checks the approved paths for integrated and discrete GPUs and identifies missing samples. The third compares microsecond boundaries with 25 ms samples. The data is fictional. Keep the original field `已过` in the command.

```bash
python scripts/review.py --lang en feasible assets/feasibility/window.req --profile assets/feasibility/budget.toml
python scripts/review.py --lang en feasible assets/feasibility/window.req --profile assets/feasibility/window.toml --catalog assets/feasibility/devices.toml
python scripts/review.py --lang en coverage assets/feasibility/window.req --observations assets/feasibility/timing.json --grid 已过=25000
```

## Will a test catch a changed boundary?

A pickup code still works at minute 30. Tests at 29 and 31 alone cannot tell whether minute 30 counts. A separate manual verification rule covers that exact minute.

```bash
python scripts/review.py --lang en audit delivery --source assets/examples/delivery_source.txt --review assets/examples/delivery_review.json
python scripts/review.py --lang en coverage delivery --observations assets/examples/delivery_observations.json
python scripts/review.py --lang en mutate delivery --kind boundary
python scripts/review.py --lang en mutate delivery --kind boundary --index assets/examples/review_lab.list
python scripts/review.py --lang en change fees fees_v2
```

The audit uses a sample review record to find an omitted requirement. Coverage exposes the missing observation. The two mutation runs change a boundary in memory. Including the other team's requirements lets P3 catch the error. The last command also checks for retired acceptance cases. See the [walkthrough in Chinese](references/review-quality.md).

## How to read the results

- Independent AI review compares the wording and clauses in both directions. Mark self-review honestly. The scripts do not upload requests.
- Static checks, enumeration and SMT/Z3 find invalid structures, uncovered conditions and conflicting outcomes. Model checking examines reachable states and waiting cycles. Property-based tests look for failing sequences within their samples.
- Differences and regression checks show where behavior changes and which existing commitments fail. Technical feasibility depends on the stated architecture, devices and evidence.
- Mutation tests probe the strength of the checks. Coverage distinguishes fields, conditions, boundaries, tiers and transitions. Without logs it describes specification examples only.

A check can miss an omission shared by the request and the specification. A passing result applies only to the declared scope. An example of [two drafting errors found by independent review](references/cross-review.md) is available in Chinese.

## License

This project uses the [MIT + NO CLAUDE License (MITNC-1.0)](LICENSE). Eligible third parties may use, modify, redistribute and sell the work. Section 2 excludes Anthropic and the other parties it identifies. Redistributions must retain the copyright notice, permission notice and Section 2 restrictions.
