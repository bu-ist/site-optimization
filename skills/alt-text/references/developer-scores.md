# Developer extra: before and after scores from axe-core and Lighthouse

The skill's own before and after check is `alt.py count`, which needs nothing installed. This
is an optional extra for someone who has Node and wants checker scores as well. Two free,
published checkers score the pages before the alt text is changed and again after, and
`alt.py score-compare` puts the runs side by side. The scores show what automated checkers
see. They are not a measure of whether the alt text is right, and the report says so.

`S` below is `${CLAUDE_SKILL_DIR}/scripts`.

## Contents

- [The checkers](#the-checkers)
- [What they can and cannot see](#what-they-can-and-cannot-see)
- [Setup, once](#setup-once)
- [Running it](#running-it)
- [Reading the report](#reading-the-report)
- [Limits](#limits)

## The checkers

| Checker | Publisher, license | What it gives |
|---|---|---|
| axe-core 4.14.0 | Deque Systems, MPL-2.0 | per element: how many images, image buttons, `role="img"`, SVG, image-map areas and objects pass or fail its text-alternative rules; alt that repeats nearby text; links whose only content is an image with no alt |
| Lighthouse 13.6.0 | Google (Chrome), Apache-2.0 | the page's 0 to 100 accessibility score, and pass or fail for each of its checks |

Lighthouse's accessibility checks are axe-core rules: Lighthouse 13.6.0 depends on axe-core
4.14.0, which is why the script pins the same version. From Google's scoring documentation
(developer.chrome.com/docs/lighthouse/accessibility/scoring, read 2026-11-16): the score "is a
weighted average" of the checks, "Each accessibility audit is pass or fail", and "a page doesn't
get points for partially passing an accessibility audit". Weights relevant here: `image-alt` 10,
`input-image-alt` 10, `object-alt` 7, `link-name` 7. The 55 weighted checks add up to 422.

Versions were pinned on 2026-11-16 to releases at least two weeks old. Change them together, and
compare only runs made with the same versions (the report warns when they differ).

## What they can and cannot see

Both checkers test that each image has a text alternative. Neither can tell whether it is
accurate.

- `alt=""` passes, because it marks the image as decorative. An informative image with empty alt
  scores the same as a described one.
- A file name passes (`alt="logo.png"`).
- So fill-mode work on images with empty alt, and almost all review-mode work, does not move
  either score.

On a test fixture (11 images on two pages), the run wrote 5 alts in the
pages and 2 in the Media Library. Lighthouse went from 95 to 100 and from 92 to 97. axe went from 5
failing images and image links to 1. The rendered count of images with alt text went from 1 to 7. Of
the 5 alts written, only one replaced a missing alt attribute. On one page Lighthouse gained from
its image alt check, and on the other from its link check: a link whose only content was an
image with empty alt.

Lead any report with the work (images described, decided decorative, file names replaced), and
give the scores as what checkers will now report. Never mark images decorative to raise a score.

## Setup, once

Needs Node 22.19 or later (Lighthouse 13.6.0's stated requirement) and Google Chrome. Set
`CHROME_PATH` to use another Chrome or Chromium.

```bash
npm install --prefix ~/.cache/alt-text-score --save-exact lighthouse@13.6.0 axe-core@4.14.0 puppeteer-core@25.16.0 chrome-launcher@1.2.2
```

That is about 175 MB. Set `ALT_SCORE_DEPS` if it is installed somewhere else. If it is missing,
the script stops and prints this command.

## Running it

```bash
# before: right after the inventory, before anything is changed
node "$S/dev/alt-score.mjs" --urls-from inventory.json -o scores-before.json
# after: once the changes are made; --nocache reads past a page cache or CDN
node "$S/dev/alt-score.mjs" --urls-from scores-before.json --nocache -o scores-after.json
python3 "$S/alt.py" score-compare scores-before.json scores-after.json \
  --applied alt-run/apply-result-<time>.json -o score-report.md
```

- `--urls-from` takes an inventory (every page with an image record), an earlier scores file
  (the same pages again), an apply result, or a text file of URLs. URLs can also be given
  directly.
- About 12 seconds a page with Lighthouse, a few seconds with `--no-lighthouse`. Pages are
  scored one at a time, a second apart (`--delay`). At most 200 pages unless `--max` is raised;
  for a large site, score the pages being changed, or a sample of them.
- For local development sites: `--insecure` accepts self-signed certificates, and
  `--chrome-flag=--host-resolver-rules=...` points a hostname at a local port.
- It only reads public pages. A page behind a sign-in is scored as the sign-in page;
  `score-compare` flags redirects to another host and error responses instead of reporting
  them as scores.

## Reading the report

`score-report.md` has, per page:

- Lighthouse accessibility score, before and after, with the change.
- Lighthouse image alt check: pass or fail for the whole page.
- axe, images and image links failing: elements, summed over the image rules, plus links
  whose only content is an image with no alt (`image-link-name`, from axe's `link-name` rule).
- Images with alt text: every image the visitor receives, theme and Media Library images
  included. It can rise by more than the alts written into the page, because galleries and
  featured images take the library alt.
- Alt text written for the page: from the apply result, when `--applied` is given.

Below the table, two lists. "Other Lighthouse failures" are checks that are not image checks
but still fail; where a `link-name` failure is an image link, axe's count says how many, and the
rest need a change to the page or the theme. "Images and image links still failing axe" shows
each element still failing. A page can stay under 100 because of the theme whatever its alt
text, so say so instead of promising 100.

## Limits

- Automated checks cover presence, not accuracy. The review page is where quality is decided.
- Lighthouse runs with its default mobile settings; the form factor is recorded in the scores
  file. Its score covers every automated accessibility check on the page, so
  most of it has nothing to do with images.
- Scores can change between runs for reasons other than alt text (other content edits, theme
  deploys, rotating images, checker versions). Score shortly before and after the write.
