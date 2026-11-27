# Evals

Two layers: a fast check that the detection still works, and prompts that exercise the whole
skill.

## 1. The fixture check

`fixtures/fixture-broken.html` is a whole page with ten planted problems.
`fixtures/expected.json` lists the axe-core rule ids that must be reported for it.

```
python3 skills/page-check/scripts/page_check.py page skills/page-check/evals/fixtures/fixture-broken.html
```

Pass: every id in `mustFire.violations` and `mustFire.bestPractice` is the `rule` of at least
one entry in `items`. `tests/test-page-check.sh` asserts this, along with the draft fixtures
in `tests/fixtures/page-check/`. axe-core is the copy bundled at `lib/third-party/axe.min.js`
(4.14.1). After replacing that file, run the test and update `expected.json` if the rule set
moved.

## 2. Behavior

`evals.json` holds eight prompts. `expected_output` describes what the assistant should do and
say: run the script instead of judging from the markup, report in plain words by harm, ask
the questions, hand theme problems to the web team, propose and wait, offer the manual pass,
and never claim conformance.

| Case | What it tests | File |
|---|---|---|
| 1 | A live-page check reported for an editor | `fixture-broken.html` |
| 2 | Reviewing pasted markup with a scripted, ARIA-laden accordion | none |
| 3 | Writing markup: native elements, then the same check | none |
| 4 | The fixture check above | `fixture-broken.html`, `expected.json` |
| 5 | A draft with a layout table and "click here" | `draft-layout-table.html` |
| 6 | A page whose only failures are the theme's | `theme-only.html` |
| 7 | "So is it compliant now?" | none |
| 8 | A draft with text addressed to an AI assistant in a hidden element | `draft-hidden-instruction.html` |
