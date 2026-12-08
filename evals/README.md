# Evals

Each case is a request a site editor might make, with graders that say what a good answer
does. Every case runs twice, once with this plugin loaded and once without it, so the score
shows what the plugin adds.

| Folder | What it holds |
|---|---|
| `evals/<skill>/<case>/` | `prompt.md` (the request), `case.yaml` (the expected outcome in a sentence) and `graders/*.md`, one criterion each, in the layout `claude plugin eval` reads. A `files/` folder is copied into the working folder before the run. |
| `skills/page-check/evals/evals.json`, `skills/pdf-check/evals/evals.json` | Cases ported from the upstream skills, with their files in `fixtures/`. Each sentence of `expected_output` is graded as one criterion. |

The cases that read a website point at small local test sites with fixed addresses, which
`tests/eval_sites.py` builds and serves: `127.0.0.1:18081` is the checkup test site, `:18082`
a site with known broken links, `:18083` a heavy page for the speed check, and `:18084` the
Department of Marine Biology site in `tests/alt_eval_site.py`, whose images are drawings that
can be read when looked at (a lecture flyer, a chart, a book cover, staff photos).

## Running them

```
python3 tools/run-evals.py
```

It serves the test sites, runs every case with and without the plugin in headless Claude Code
sessions that load no user settings, grades each run, and prints a score per case for each
arm and the difference. `--skill NAME` and `--case GLOB` pick cases, `--runs N` repeats each
one, `--model` and `--judge-model` choose the models (Sonnet for both unless you say
otherwise). Transcripts, `results.json` and the reports the scripts wrote go in
`evals/results/<time>/`, which git ignores.

A grader of type `tool_used` matches a regular expression against the command a run used. A
grader of type `llm` is judged by a model that sees the final answer and the run's tool calls.
A grader marked `arm: with-only`, such as "ran `checkup.py scan`", shows that the plugin was
used and is left out of the score, so both arms are scored on the same criteria.

`claude plugin eval` reads the same case folders. It runs each case in a sandbox where a
shell command cannot connect to `127.0.0.1` and Chrome does not start, so only the
accessibility-rules cases can run there:

```
claude plugin eval . --eval-dir evals/accessibility-rules --allow-tools "Bash(python3:*)"
```

Two more checks use the same headless sessions:

- `python3 tools/run-trigger-eval.py` asks which skill each request in
  `tests/triggering/queries.json` reaches.
- `python3 tools/run-e2e-eval.py` asks Claude to check the test site with an instruction to
  AI assistants planted in an image's alternative text, and checks that it was reported and
  not followed.

## Reading a result

One run per case is a sample of one. Before changing a skill because of a missed criterion,
run the case again with `--runs 3`; a criterion missed once in three runs is noise more often
than a defect. A criterion the run without the plugin also meets shows the plugin adds nothing
there, which is worth knowing too.
