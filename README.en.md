# requirements-review · Requirements review

[中文](README.md)　·　[日本語](README.ja.md)　·　[한국어](README.ko.md)

requirements-review is a Codex Skill for reviewing proposed changes to game rules. Describe the change in your own words. Codex checks it against the project's current requirements and shows which players and features would be affected.

[Quick start](references/guide.en.md) · [Reviewer reference](assets/reader.en.md) · [Skill instructions](SKILL.md)

## When the design document and the game disagree

In game development, I've often found that locating the original design document is the easy part. Several people share responsibility for combat. Each knows what changed in their part of the system during playtesting. Some of those decisions never make it back into the document.

When someone takes over, they can see where the game behaves differently from the written design. What they can’t tell is whether to file a bug or correct the document.

As AI got faster at writing code, I started worrying more about what I might have missed in the request. I started studying formal verification to catch contradictions before implementation. I ran into a problem almost immediately. Which of the team's many documents could I trust to describe the rules we were shipping?

## One place to look up a decision

Write the proposal wherever the team already discusses design. Codex translates it into a draft specification and checks it alongside existing rules. Once the team agrees on the outcome, the approved rules, their rationale and acceptance cases live together in versioned `.req` files. The next review starts there. The proposal can stay in the meeting notes.

This takes maintenance. A last-minute adjustment during playtesting has to make its way back into the specification, or the next reviewer faces the same problem.

## A change to shields can break the tutorial

In an early experiment, we tried the same change in two independent Godot projects. A particular kind of damage would now bypass heavy shields. Both reviews found a mission that required players to break a shield with that very damage. The new combat rule made sense in isolation. The mission had become impossible.

The [smaller example in this repository](references/walkthrough.md) uses a tutorial. Players must block true damage with a shield. Only one shield can do it. The proposal removes that exception.

The [tutorial specification](assets/examples/lesson.req) contains two separate requirements. L3 defines when the player passes the exercise. L4 says at least one legal combination of shield and damage must let a player finish the exercise.

**Leave out the second requirement and the first can hold even when every player fails.** An AI reviewer can ask whether the exercise will still be possible. Once the team writes that requirement down as L4, the checker can repeat the test every time the shield rules change.

## Try the review

Install the repository as `requirements-review` in your personal Codex skills directory, or point Codex to [SKILL.md](SKILL.md). Try this from the repository root.

> Use $requirements-review with `assets/examples/current.list`. I want true damage to bypass all shields, including the special shield. Show me one situation that changes for the player and tell me which other features need attention. Leave the files alone.

To reproduce the analysis directly, use Python 3.11 or later. Install the dependencies once.

```bash
python -m pip install --target .deps -r scripts/requirements.txt
python scripts/review.py --lang en impact pierce
```

Look for `lesson` and `after_hit` in the report. Those are the two places that depend on the shield rule. The [worked example](references/walkthrough.md) follows one hit through both versions. Consider a hero with 60 HP, a 50-point shield and protection against a lethal hit. An 80-point hit used to leave 30 HP. Now it consumes the protection and leaves 1 HP. The team can decide whether to accept that outcome while revising the tutorial.

The checker follows declared dependencies. It can miss a tutorial left off the list or a second copy of the shield rule written under a different name. For an existing game, start with one frequently changed rule and trace its uses with the people who own those features.

<p align="center">
  <img src="assets/review-flow.en.svg" width="720" alt="A game designer proposes a change. AI drafts clauses and a separate review checks them against the request. Merge into a copy of V1 for review. The owner can send V2 back for clarification or approve an update.">
</p>

## A specification that travels between engines

Our first prototype fed rules straight into a combat engine. That made for a good demo, but reviewing a design meant understanding that engine's event order. Even teams using the same engine can disagree on how to resolve a hit.

Today a `.req` file describes observable outcomes. You can check it without a game build. The DSL uses English keywords and mathematical operators. Keep the project's own terms for fields and explanations. The shield example uses Chinese identifiers even when the report is in English.

<details>
<summary>Full English example — retrying a failed reward claim after three seconds</summary>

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

[Run the example](references/guide.en.md) · [Source file](assets/languages/en/retry.req)

</details>

## Further reading

The detailed manuals are in Chinese. The [review workflow](references/workflow.md) covers decisions and revisions. The [DSL reference](references/dsl.md) and [CLI manual](references/cli.md) cover syntax and commands.

[Cross-review](references/cross-review.md) shows how a refund could be wrong even though the accounts balanced. [Analysis methods](references/methods.md) and [test coverage](references/review-quality.md) explain how to find a counterexample. [Feasibility](references/feasibility.md) and [device support](references/targets.md) cover timing and resource limits.

## License

This project uses the [MIT + NO CLAUDE License (MITNC-1.0)](LICENSE). Eligible third parties may use, modify, redistribute and sell the work. Section 2 excludes Anthropic and the other parties it identifies. Redistributions must retain the copyright notice, permission notice and Section 2 restrictions.
