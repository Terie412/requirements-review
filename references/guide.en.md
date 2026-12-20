# Getting started with requirements review

[中文](guide.zh.md)　·　[日本語](guide.ja.md)　·　[한국어](guide.ko.md)

[Back to the English overview](../README.en.md) · [Reviewer reference](../assets/reader.en.md)

Keep one authoritative specification. Write field names, units, descriptions and design intent in the language used by the project. For a new project use the language of the request unless directed otherwise. Explain findings in the user's preferred language. When they differ, quote original identifiers alongside translated explanations. Keep existing IDs and import names stable. Never silently rename fields to translate a report.

## Try a review

Run these commands from the Skill directory using Python 3.11 or newer. For solver checks, install the dependencies with `python -m pip install --target .deps -r scripts/requirements.txt` if needed. The [example](../assets/languages/en/retry.req) allows a retry at exactly three seconds if the reward grant failed.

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

```bash
python scripts/review.py --lang en check assets/languages/en/retry.req --strict
python scripts/review.py --lang en ask assets/languages/en/retry.req elapsed=3 grantSucceeded=false
python scripts/review.py --lang en check assets/languages/en/conflict.req --fast
python scripts/review.py --lang en pack assets/languages/en/retry.req --source assets/languages/en/source.txt
```

At 2 seconds R1 denies the retry. At 3 it allows one. The [proposal](../assets/languages/en/conflict.req) adds R2, which allows an immediate retry after failure. Both rules apply at 0 seconds but require opposite outcomes. Ask which commitment should change. The [state example](../assets/languages/en/claim.req) checks a countdown and a single successful claim.

The checker matches composed and decomposed spellings of voiced kana and modern Hangul in names. Duplicate names are errors. Quoted text, including email addresses, stays intact. Avoid reserved words such as `class` for fields. Use `playerClass` instead.

## How to write and review a specification

1. Extract the actor, target, conditions, event order, units, rounding, exclusions and observable outcome. Capture reasons in `intent`, accepted statements in `fact`, and unconfirmed assumptions in `assume`. Preserve the distinction between “only if” and “if”. Keep engine code out of the DSL.
2. Write UTF-8 .req files. Start statements in column one and indent continuations. Use double-quoted JSON strings for prose. Use one `spec` per module and `import` to share local definitions. An identifier may contain English letters, Chinese characters, kana, Hangul syllables, ASCII digits and underscores. Never start with a digit. Use at most 60 characters and avoid reserved words. Use lowercase for English letters in filenames. Keep operators and punctuation ASCII.
3. Declare types, bounded integers, enumerations, inputs, state and outputs. Give every rule a stable ID and references such as `[F1]`. Use `constraint` for legal inputs and `applies` for applicability. Distinguish `na` from unknown. Include an independent `case` or property on each side of a boundary. Use `next(energy)` for successor state. Read the [DSL reference for reviewers](../assets/reader.en.md) for every clause family.
4. Use `pack --source` for independent review. Give an authorized reviewer the packet alone, without expected defects or solver results. Check the source against clauses in both directions. Mark self-review honestly if isolation is unavailable. Use `audit --source original.txt --review review.json` to check the returned references. Preserve the digest exactly.
5. Run `validate`, `ask` and `check` as appropriate. Check feasibility separately with `feasible --profile` and optional `--catalog`. Establish what the actor knows at commitment, execution and observation times, and whether one approved configuration per required device group meets all requirements and budgets. Report missing evidence as unknown. Keep project facts in TOML outside the DSL.
6. Use `diff`, `impact`, `change` and `regress` to track dependencies and prior commitments. Use `mutate` and `coverage` to challenge tests. Observations use JSON booleans, `na` and keys such as `next(energy)`. Present the consequence, smallest witness, assumptions and options. Only update an approved specification when authorized.

`--lang en` selects human summaries and packet instructions. It never translates the source. Raw `--json` evidence, `batch` output and some diagnostics retain their original schema and may include Chinese text. Read the structured evidence when reporting details. Exit code 1 means an input or execution error. With `--strict`, 2 marks unresolved or failing checks. Passing a check only covers the modeled scope.
