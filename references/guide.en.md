# Getting started with requirements review

[中文](guide.zh.md)　·　[日本語](guide.ja.md)　·　[한국어](guide.ko.md)

[Back to the English overview](../README.en.md) · [Reviewer reference](../assets/reader.en.md)

Players can retry a failed reward claim after three seconds. A proposed change would let them retry immediately. We'll use the same failed claim to check the current rule, find the conflict and decide what to ask the author.

## Read the existing rule

[retry.req](../assets/languages/en/retry.req) covers the first five seconds in whole-second increments.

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

The design intent alone allows either policy. A delay of three seconds comes from F1. The reference `[F1]` tells a reviewer where to check the formula in R1.

The equals sign in `>=` matters. E1 and E2 test the two sides of that decision. E3 leaves `elapsed` out, so a successful grant must prevent another claim at **every** time in the declared range.

## Ask about two points in time

Run these from the Skill directory with Python 3.11 or later. `ask` needs only the standard library.

```bash
python scripts/review.py --lang en ask assets/languages/en/retry.req elapsed=2 grantSucceeded=false
python scripts/review.py --lang en ask assets/languages/en/retry.req elapsed=3 grantSucceeded=false
```

Both requests match R1. The first gives `canRetry=false`, the second `canRetry=true`. If a game only lights up its retry button at four seconds, check whether you're measuring when the server accepts another request or when the screen updates.

## Review the proposed change

The [proposal](../assets/languages/en/conflict.req) imports the current rules and adds R2. Install the solver dependencies once before running `check`.

```bash
python -m pip install --target .deps -r scripts/requirements.txt
python scripts/review.py --lang en check assets/languages/en/retry.req --strict
python scripts/review.py --lang en check assets/languages/en/conflict.req --fast
```

The baseline passes. In the proposal, R1 refuses a retry at zero seconds while R2 allows it. They disagree at one and two seconds too. At three seconds both allow it, so the report also shows an overlap where the rules agree.

I'd take the zero-second case back to the designer. “Should the server accept a second request immediately, or should we show the button right away and enable it after three seconds?”

For a display change, keep R1 and specify when the button appears. For a change to eligibility, explicitly replace the old rule, rerun the old cases and record why E1 is being retired.

## Check the wording independently

```bash
python scripts/review.py --lang en pack assets/languages/en/retry.req --source assets/languages/en/source.txt
```

This produces a packet with the [original request](../assets/languages/en/source.txt) and specification. Give it to a reviewer who hasn't seen the analysis. Ask them to trace the boundary and the ban on duplicate claims back to the request. A matching set of references alone can't establish that the formula is correct.

The [stateful example](../assets/languages/en/claim.req) follows a countdown and a sequence of clicks. It uses `next(remaining)` for the next state. The [reviewer reference](../assets/reader.en.md) covers the other clauses.

## Using your own files

Write UTF-8 `.req` files with one `spec` per module. Start each statement in column one and indent continuations. Use ASCII punctuation and double-quoted JSON strings. Keep shared definitions in the same directory and use `import`. Keep existing IDs stable. English letters in filenames must be lowercase. Names can include Latin letters A–Z, Chinese characters, kana, Hangul syllables, underscores and ASCII digits. Start with a non-digit, avoid reserved words like `class` and stay within 60 characters. Composed and decomposed voiced kana and modern Hangul match in identifiers. Quoted text stays intact.

Use `assume` for tentative claims, `constraint` for valid inputs and `applies` to restrict an individual output. `na` means the output doesn't apply. Uncertainty is a separate finding.

For an existing project, compare behavior with `diff` and retest old cases with `regress`. Use `impact` for additions and `change` for replacements. `mutate` and `coverage` help locate gaps in acceptance tests. Keep device capabilities in TOML for `feasible --profile` and use `--catalog` for shared data.

`--lang en` changes the summary and packet instructions. Identifiers stay in the project language. `--json` and `batch` retain the machine schema, including some Chinese text. Exit code 1 indicates an error. With `--strict`, 2 indicates an unresolved or failing check.
