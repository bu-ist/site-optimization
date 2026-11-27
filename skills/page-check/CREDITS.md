# Credits

This skill began as a copy of **html-accessibility** by Jonathan Williams.

- Source: https://github.com/jdub233/html-accessibility
- Commit: `fef592530fe46911970b97d826d6e7d13577ca25` (dated 2026-07-07)
- License: GPL-3.0-or-later

site-optimization is also licensed GPL-3.0-or-later; the license text is in `LICENSE` at the root
of this repository. This is the project's own copy and it has diverged from the original, so
changes here are not expected to merge back cleanly.

What came from the original: the rule that code does the detecting and judgment is kept for
where meaning enters, the refusal to claim conformance from an automated check, routing each
finding to whoever can fix it, the wrapper around axe-core (now `lib/axe-run.js`), the
authoring checklist and ARIA notes that `references/writing-accessible-markup.md` is built
from, the broken-page fixture in `evals/fixtures/`, and the first evals.

## What this version changed

- The audience is a site editor, not a developer. Findings are reported by the editor
  control that fixes them, and judgment calls are put to the person as questions.
- The check runs from a script in the person's own Chrome or Edge, with axe-core 4.14.1
  bundled, so there is no browser automation server to set up and nothing is fetched at run
  time. The original drove a browser over MCP and fetched axe-core 4.12.1 from a CDN.
- The script decides which list each finding goes in (fix, question, web team) and ranks by
  harm to visitors. In the original the model did the triage from raw axe-core output.
- A page is loaded twice and only what is found both times is reported.
- A `draft` command checks content before it is published. It joins the rendered check with
  checks on the markup itself, taken from a separate content-review script, and it never runs
  a draft's scripts or loads anything a draft points to.
- The skill proposes each change and waits for the person. The earlier content-review
  guidance told the assistant to make fixes without asking; that is gone.
- A guided manual pass (keyboard, zoom, headings, links, alternative text, captions, forms)
  is offered after every check, with a reference written for someone doing it for the first
  time.
- Sound and movement that start by themselves are described once, in
  `references/drafts-in-wordpress.md`, and a silent background video is not treated as
  exempt.
- Guidance on accessibility overlays was added.
- Authoring guidance was cut down to what belongs in page content: native elements, and no
  scripted ARIA widgets.
- The setup notes for two browser automation runtimes, the screenshot-annotation technique
  and the developer-facing report template were removed, along with examples that named a
  particular organization's pages.
