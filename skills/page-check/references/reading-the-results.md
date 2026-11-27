# Reading the results

`page` and `draft` print one JSON object. This page explains its fields, what each list means
and how to talk about it.

## The lists

| List | What is in it | How to present it |
|---|---|---|
| `fix_first` | Definite failures in the content: they break WCAG 2.0 or 2.1 at level A or AA, or a rule an organization profile marks as required. | As problems to fix, in order. These are the only entries to call errors. |
| `worth_fixing` | Good practice beyond the standard, such as "click here" links or a skipped heading level. | As improvements. Each one makes the page harder for someone, and none is a failure. |
| `easier_reading` | Advice on long paragraphs, long italic passages, capitals, justified text. | As suggestions, last. No standard requires them. |
| `questions` | Things a tool cannot decide. | As questions to the person, using `ask`. |
| `web_team` | Problems in what the theme or a plugin writes: header, footer, menus, page structure. | As a note to pass on. The editor cannot fix them by editing the page. |

Each entry in a list is one kind of problem:

| Field | Meaning |
|---|---|
| `title` | The problem in plain words. |
| `standard` | The rule it breaks, for example `WCAG 1.1.1`, or "Good practice". With a profile, the organization's own checkpoint comes first. |
| `requirement` | The organization's own wording of the rule, when a profile supplies it. |
| `harm` | 1 stops some people from getting the content or finishing a task. 2 makes the page hard to use or easy to misread. 3 is friction. |
| `places` | How many times it occurs on the page. |
| `score` | The ranking number. The lists are already sorted by it. |
| `why` | Who it affects and how. Say this in your own words. |
| `fix` | What to do, naming the editor control. |
| `ask` | The question to put to the person, for entries in `questions`. |

`items` holds every single occurrence, with the detail you need to point at it:

| Field | Meaning |
|---|---|
| `check`, `title`, `bucket` | Which problem it is and which list it belongs to: `fix`, `check` (a question) or `team`. |
| `where`, `kind` | The part of the page. `content`, `menu`, `widget` and `banner` are places an editor changes. `template` and `listing` are written by the theme or a plugin. `unknown` means the page's markup did not say. |
| `text` | Words to look for on the page: the link text, the heading, the alternative text. When the element has no text, a hint such as its address. |
| `detail` | Extra facts: a contrast ratio, a file name, a size in pixels. |
| `selector`, `html` | Where the element is in the page's code. Useful to a developer and for your own reading, not something to show an editor unless they ask. |
| `required` | True for entries that belong in `fix_first`. |
| `owner`, `reason` | For `team` items: who most likely owns it and why it was set aside. |
| `line`, `block` | Drafts only: the line of the draft the element starts on, and the block it is in ("Table block", "Custom HTML block"). |
| `found_by` | Drafts only: `markup` when the finding came from reading the draft's markup. Absent when it came from the browser. |

Other top-level fields: `counts` (the size of each list), `limits` (the sentence about what an
automated check cannot tell; say it in your own words), `profile` (organization profiles that
were applied), `manual_checks` (the short form of the manual pass; the full form is in
`manual-checks.md`), and `needs_look`.

`needs_look` lists elements the engine thinks deserve a look before anyone decides about
them: images with no alternative text, low-contrast text, unnamed links and buttons, and
everything axe-core could not decide for itself. It is a list of places, not of failures. Use
it when the person asks you to look at something specific or shares a screenshot. Do not
report its entries as problems.

## How the ranking works

Each kind of problem has a harm rank, and the lists are sorted by harm first and by how often
the problem occurs second. One form field with no label outranks five untidy link titles,
because the first stops someone from finishing a task and the second is friction. The harm
ranks follow what screen reader users report as their biggest obstacles (links and buttons
with no clear name, images with no description, missing or misleading headings) and what
blocks a task outright (forms, captions).

Keep the order when you report. If the person only has time for one thing, it is the first
entry of `fix_first`.

## What the second load confirms

`page` loads the address twice. Anything an editor could fix is reported only if it was found
both times, in the same element. Rotating banners, content that scripts add late and one-off
loading glitches produce findings on one load and not the other; those are dropped and
counted in `counts.dropped`. `--once` skips the second load.

A draft is loaded once. Its scripts are not run, so it draws the same way every time and a
second load would add nothing.

## Why something is a question

A tool can see that an image has empty alternative text. It cannot see whether the image is
decoration or a photograph of the person the page is about. It can see a two-column table.
It cannot see whether the columns are a grid or a list of terms and explanations. It can see
a video. It cannot see whether anyone corrected the captions. Each of these goes to the
person with the question in `ask` and, in `fix`, what to do if the answer points that way.

On a live page, something found outside any part of the page the check recognizes is also a
question: "Is this part of the page something you edit, or does the theme write it?"

## What a profile adds

Without a profile the standard is WCAG 2.1 at levels A and AA. An organization profile layers
that organization's own published standard on top:

- `standard` names the organization's checkpoint before the WCAG criterion, and `requirement`
  quotes its wording.
- Some good-practice findings become required, where the organization's standard says "must".
  "Click here" as link text is the usual example.
- `web_team` items name the right team and known theme or plugin behavior.
- The parts of a page that organization's themes use are recognized, so fewer findings arrive
  as "outside any content area".

A profile whose addresses match the page is applied automatically, and `profile` in the result
says so. A draft has no address, so pass `--profile NAME` yourself when the person's site
uses one.

## Draft results

A `draft` result has the same lists, plus a `draft` object:

| Field | Meaning |
|---|---|
| `title` | The page title the draft was checked under: the one passed with `--title`, or the file's own. |
| `source` | The file the draft was read from, or `standard input`. |
| `markup` | `block editor`, `classic editor`, or `complete page` when the file was a whole HTML page and only its body was checked. |
| `browser` | True when the browser pass ran. False when no browser was found or the pass did not finish. |
| `scripts_run` | Always false. Scripts in a draft are never run. |
| `notes` | Plain sentences to pass on: what was blocked, blocks and shortcodes WordPress fills in later that the check could not see, stray closing tags, text addressed to an AI tool. |
| `not_checked` | When `browser` is false, what was skipped because it needs the page drawn. Say these to the person. |

Three things are different about a draft, and the person should hear them:

- It is drawn without the site's theme. Contrast results cover only colors set in the draft
  itself. Theme colors, fonts, the header and the menus need the published page or the
  preview.
- Images and embeds from other addresses are not loaded. Findings that depend on a picture
  or a player appearing are left out.
- When the markup pass decides a table should not be a table at all (one column, or two
  columns that are a list of pairs), findings about that table's header cells are left out on
  purpose. Adding header cells to the wrong element makes it look finished without making it
  right.

## What the check covers

axe-core 4.14.1 is bundled with the plugin at `lib/third-party/axe.min.js`. Nothing is fetched
from the network to run it. It tests WCAG 2.0 and 2.1 at levels A and AA, and this check also
turns on its one rule for a criterion new in WCAG 2.2, target size (2.5.8). The other new 2.2
criteria have no automated rule and are not tested: 2.4.11 Focus Not Obscured, 2.5.7 Dragging
Movements, 3.2.6 Consistent Help, 3.3.7 Redundant Entry and 3.3.8 Accessible Authentication.
If someone compares this result with a tool that reports those, the difference is coverage.

An entry whose `standard` is "Good practice" has no WCAG success criterion. Skipped heading
levels, a page with no Heading 1 and content outside landmarks are the common ones. They are
worth fixing. Do not attach a criterion to them, and do not count them against the standard.

Where axe-core could not decide (most often text over an image or gradient, where it cannot
measure contrast), the engine turns the case into a question when it is in the content and
leaves it out otherwise. Nothing undecided is reported as a failure, and nothing undecided is
reported as fine.

## Who owns a finding

The check sorts by where the element sits. A third case needs your judgment: markup inside
the content area that a form, a plugin or a shortcode produced. It looks like content and the
editor did not write it. Signs are the same structure repeated many times, class names from a
plugin, and many identical findings in a row. Ask the person whether they typed it. If they
did not, it goes in the note for whoever maintains the site, described once, not listed
hundreds of times.
