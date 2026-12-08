# Reading the results

A checkup writes five files into its results folder:

| File | What it is |
|---|---|
| `<site>-checkup-<date>.html` | The report, for the person to open in a browser. |
| `<site>-checkup-<date>.xlsx` | A workbook with every item page by page, for sorting and for sharing with colleagues. |
| `findings.json` | The summary for you to read whole: each kind of problem once, ranked. |
| `items.jsonl` | Every single occurrence, one to a line. Search it; do not read it whole. |
| `pages.jsonl` | The raw result for each page. The `reduce` command rebuilds the report from it. |

## findings.json

Top level:

| Field | Meaning |
|---|---|
| `site`, `date` | What was checked and when. |
| `profile` | Organization profiles that were applied, if any. |
| `pages_checked` | Pages that loaded and were checked. |
| `pages_failed` | Pages that did not load. The workbook's "Pages checked" sheet says why. |
| `pages_not_reached` | Pages found but not checked because the run hit `--max-pages`. |
| `counts` | Numbers of items in each group. |
| `limits` | The sentence about what an automated check cannot tell. Say it in your own words. |
| `fix_first` | Problems that break the standard, grouped by kind and ranked. |
| `worth_fixing` | Good practice beyond the standard. |
| `easier_reading` | Advice on long paragraphs, capitals, justified text and the like. No standard requires it. |
| `questions` | Things a person has to decide. |
| `web_team` | Theme and plugin problems. |
| `items_file` | The name of the file that holds every single occurrence, `items.jsonl`. |

Each entry in `fix_first`, `worth_fixing`, `easier_reading`, `questions` and `web_team` is one
kind of problem:

| Field | Meaning |
|---|---|
| `title` | The problem in plain words. |
| `standard` | The rule it breaks, for example `WCAG 1.1.1`, or "Good practice". With a profile, the organization's own checkpoint comes first. |
| `requirement` | The organization's own wording of the rule, when a profile supplies it. |
| `harm` | 1 stops some people from getting the content, 2 makes the page hard to use, 3 is friction. |
| `pages`, `places` | How many pages have it and how many times it occurs. |
| `score` | The ranking number: harm weight times pages. The lists are already in this order. |
| `why` | Who it affects and how. |
| `fix` | What to do, naming the editor control. |
| `ask` | The question to put to the person, for entries in `questions`. |
| `where_to_edit` | Set when every occurrence is in the same kind of place, such as a menu. When some are in a menu or widget and others in page content, it says how many are in each. In `web_team`, it says which part of the site the theme or a plugin writes and who to pass it to: the same title can appear in `fix_first` for the editor's own images and in `web_team` for the theme's. |
| `parts` | The parts of the page it was found in, such as "Site footer". |
| `example_pages` | Up to five pages that have it. |

## items.jsonl

Each line is one occurrence, as one JSON object. On a large site this file has thousands of
lines, so search it for the page address or the `check` name you are working on (the `check`
of an entry in `fix_first` is the `check` of its lines here) and read only what matches. The
check of one page with the `page` command prints the same objects inline, as `items`.

| Field | Meaning |
|---|---|
| `page` | The page address. |
| `where`, `kind` | The part of the page: `content`, `menu`, `widget` and `banner` are places an editor changes; `template` and `listing` are written by the theme or a plugin. |
| `text` | Words to look for on the page (the link text, the heading, the image's alternative text). |
| `detail` | Extra facts, such as a contrast ratio or a file name. |
| `selector`, `html` | Where the element is in the page's code. Useful to a developer, not to an editor. |
| `bucket` | `fix`, `check` (a question) or `team`. |
| `required` | True when it breaks WCAG 2.0 or 2.1 at level A or AA, or a rule the organization's profile marks as required. |
| `sitewide`, `group_pages` | True, with the number of pages, when the same thing in a menu or widget appears on most pages. One edit fixes all of them. |
| `owner`, `reason` | For `team` items: who most likely owns it and why it was set aside. |
| `pdf` | The PDF's address, for PDF findings. |

## How the ranking works

Problems are ordered by what they do to a visitor multiplied by how many pages have them. A
missing form label on one page outranks an untidy link title on thirty, because the first
stops someone from finishing a task. The ordering follows what screen reader users report as
most troublesome in WebAIM's surveys. Of the things an editor controls, those are, in the
survey's order: links and buttons that do not make sense, images with missing or wrong
alternative text, forms that are hard to complete, and missing or improper headings.

## Why an item is a question

A tool can see that an image has empty alternative text. It cannot see whether the image is
decoration or a photograph of the person the page is about. It can see a video. It cannot
see whether anyone corrected the captions. These go to the person as questions, each with
what to do if the answer is yes.

Something found outside the page content, in a part of the page the check does not
recognize, is also a question on a single page. When the same element turns up on most
pages it is almost certainly the theme's and moves to the web team list.

## Why an item was dropped

`counts.dropped` is the number of results found on the first load of a page and not on the
second, or found on text no visitor sees. Rotating banners and content loaded by scripts
cause most of these. They are left out of the report on purpose.
