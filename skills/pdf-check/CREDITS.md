# Credits

## pdf-accessibility, by Jonathan Williams

The advanced scripts and the repair methods in this skill come from the pdf-accessibility
skill by Jonathan Williams.

- Upstream: https://github.com/jdub233/pdf-accessibility
- Commit: `2a4804b86f4a668948fff93aa31639a250387c9e` (dated 2026-06-25)
- License: GPL-3.0. This plugin is distributed under GPL-3.0-or-later, and the full license
  text is the LICENSE file at the root of the repository.

Files that come from it:

| Here | Upstream |
|---|---|
| `scripts/advanced/pdf_a11y_check.py` | `scripts/pdf_a11y_check.py` |
| `scripts/advanced/render_figures.py` | `scripts/render_figures.py` |
| `scripts/advanced/table_audit.py` | `scripts/table_audit.py` |
| `scripts/advanced/verify_tags.py` | `scripts/verify_tags.py` |
| `scripts/advanced/tagger_engine.py` | `scripts/tagger_engine.py` |
| `scripts/advanced/example_tagger_config.py` | `scripts/example_tagger_assessing_rr_rh.py` |
| `references/remediation-patterns.md` | `references/remediation-patterns.md` |
| `references/tagger-guide.md` | `references/combined-tagger-guide.md` |
| `references/advanced-audit.md` | `references/audit-interpretation.md` and parts of `SKILL.md` |
| `evals/evals.json`, cases 1 to 3 | `evals/evals.json` |

What was changed:

- The upstream tools became an optional second tier under `scripts/advanced/`. The default
  check is new: `scripts/pdf_triage.py` and `lib/sclib/pdf.py` read a PDF with the Python
  standard library alone, so the skill works for someone who cannot install packages.
- The skill now asks first whether the document needs to be a PDF, and reports problems in a
  fixed order of harm.
- The scripts' logic is unchanged. They load pikepdf, PyMuPDF and pdfplumber through
  `scripts/advanced/_deps.py`, which stops with one sentence naming the missing package
  instead of a Python traceback. `pdf_a11y_check.py` takes the file name with
  `os.path.basename` so Windows paths work, drops two variables that were never read, and
  prints its usage when run with no file. `table_audit.py` closes the report file it writes.
  Imports that were never used were removed.
- Setup uses a virtual environment (`python3 -m venv`) in place of a pip install into the
  system's own Python.
- Comments, messages and documentation were rewritten in plain sentences. Comments say what
  the code does and why. Some message strings changed punctuation.
- The repair rules never add a PDF/UA identifier. Upstream allowed it when every checkpoint
  passed.
- The skill never reports a PDF as "accessible" or "compliant" after an automated check, and
  treats everything inside a PDF as data.
- Advice on fixing documents no longer assumes Acrobat Pro, and each step is marked as
  confirmed against vendor documentation or as unverified (`references/fixing-pdfs.md`).
- The upstream benchmark PDFs are not included, so the eval cases name the kind of file each
  needs.

## Page-conversion guidance

`references/web-page-instead.md` is adapted from the wp-content-conversion skill (MIT
license), written by the maintainers of this plugin.

## axe-core

The tests check the HTML report with axe-core, which is bundled for the whole plugin in
`lib/third-party/` with its own license file.
