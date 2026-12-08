# Contributing

Thank you for helping. This project is used by people who are not developers, so most of
its rules are about keeping it safe, honest and plain for them.

## Ways to help

- **Tell us where a report was wrong.** A problem reported that was not one, or one missed.
  Open an issue with the page address (if it is public), the finding, and what you expected.
- **Tell us where you got stuck.** If an instruction or a report confused you, that is a
  defect. Say where.
- **Add a profile for your organization.** See [profiles/README.md](profiles/README.md).
- **Tell us what the checks miss for you.** If you use assistive technology and a page these
  tools passed did not work for you, we want to hear it. That is the evidence this project
  is built on.
- **Fix or add a check.** Read the rules below first.

## Ground rules

1. **Read only.** No check signs in to a site, submits a form or changes anything.
2. **One runtime.** Python 3.9 or newer with the standard library only, plus the Chrome or
   Edge a person already has. No packages to install. The PDF skill's `scripts/advanced/`
   folder is the single exception and says so.
3. **No claims of compliance.** Nothing the tools print says a site "is accessible", "is
   compliant" or "passes". A finding is an "error" only when it is a definite failure.
   Anything that needs judgment is worded as a question.
4. **Evidence for every check.** A new check needs a reason from a standard, from research,
   or from what disabled people have said they need, with a link, in
   [docs/evidence.md](docs/evidence.md). Advice that no standard requires is labeled as
   advice.
5. **Every fix names a control.** Tell an editor where to click, not which HTML to write.
6. **Theme and plugin problems go to the web team.** A site editor is shown only what an
   editor can change.
7. **Dates and legal statements come from data.** Compliance dates live in
   `data/legal-dates.json` with a source and the day it was checked. Nowhere else.
8. **Nothing private.** No internal host names, ticket numbers, staff names or network
   details, in code, profiles, tests or documentation.
9. **Plain American English.** Short sentences, no jargon an editor would have to look up,
   no em dashes. The lint checks some of this; a careful reread checks the rest.

## Running the tests

```
bash tests/run-tests.sh
```

It runs the text lint, compiles every Python file, and runs each test. Tests that load pages
need Chrome, Edge or Chromium; `SKIP_BROWSER=1` skips them. No test sends a request beyond
your own computer.

`python3 tools/measure-accuracy.py` runs the site checkup against the built-in test site and
prints, for each check, how many planted problems it found and how many of the things it
reported were planted. A change to a check has to keep both at 100 percent, or come with a
reason.

When you add a check:

1. Plant an example of the problem in `tests/fixture_site.py` and add it to that page's
   expected list.
2. Plant a near miss too: something that looks similar and is fine.
3. Add the catalog entry in `lib/sclib/catalog.py`: a plain title, who it affects, the fix,
   the WCAG criterion if there is one, and a harm level from 1 (stops some people) to 3
   (friction).
4. Run `tools/measure-accuracy.py`.

The tool's own reports are checked with axe-core in the tests. A report with an
accessibility violation fails the build.

## Evals

The tests check what the scripts print. The evals check what Claude does with them: whether
a request reaches the right skill, whether the answer is plain and correct, and whether it
is better than Claude's answer without the plugin. They use your Claude account and cost
money, so they are not part of the test run. See [evals/README.md](evals/README.md).

## Skills

Each skill is a folder under `skills/` with a `SKILL.md`. Its description says what the
skill does, when to use it, and under "Not:" which neighboring skill handles the cases it
does not, so that one request reaches one skill. Keep `SKILL.md` under 500 lines and put
detail in `references/`.

## License and credit

The project is licensed GPL-3.0-or-later. By contributing you agree your contribution is
under the same license. Code adapted from elsewhere needs a compatible license and a line in
the skill's `CREDITS.md`.

Do not add attribution lines for AI tools to commits or pull requests.
