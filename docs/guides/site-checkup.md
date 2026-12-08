# Checking a whole site

Use this when you want to know what on your site gets in visitors' way and what to fix first.
It reads every public page of a site, or of one folder of a site, and gives you one ranked
list. If you have not run any check yet, start here.

## What to say

- `Check my site: https://www.example.edu/department/`
- `What should I fix first on https://www.example.edu/department/?`
- `Review https://www.example.edu/department/ before we launch`

## What happens

1. Claude checks that your computer has what the check needs (Python, and Chrome or Edge) and
   that your site opens for a visitor. If something is missing, Claude tells you what to
   install and waits until it is there.
2. Claude tells you the check has started and roughly how long it will take. It takes about
   four seconds a page, so a site of a hundred pages takes six or seven minutes. If your site
   asks automated visitors to wait longer between pages, Claude tells you, because that can
   mean an hour for a large site.
3. Each page opens in a browser with no window, signed in to nothing. It is tested with
   [axe-core](../glossary.md) and with checks for the content mistakes editors make most.
   Anything you could fix is confirmed on a second load before it is reported.
4. The check stops at 150 pages unless you ask for more, and the report says how many pages
   were left. For a first look at a large site, 40 pages is enough to see the patterns.
5. Claude tells you how many pages were checked and gives you the top few problems, each with
   its page, the part of the page, and the WordPress control that fixes it. If your
   organization has a [profile](../../profiles/README.md), its own checkpoints are cited too.

The check only reads. It does not sign in, fill in a form, or change anything on your site.
[Privacy and safety](../privacy-and-safety.md) says what runs where.

## What you get

A folder in your Documents folder, `site-optimization/checkups/<site>-<date>/`, with five files:

| File | What it is |
|---|---|
| `<site>-checkup-<date>.html` | The report. Open it in your browser. |
| `<site>-checkup-<date>.xlsx` | A workbook with every item page by page, to sort and share. |
| `findings.json` | A summary of the findings in the form Claude reads. |
| `items.jsonl` | Every single finding, one to a line, for Claude to search. |
| `pages.jsonl` | The raw result for each page. Claude can rebuild the report from it. |

A second check of the same site on the same day goes in a new folder ending in `-2`, so the
first one's report is kept.

The report has five groups. "Fix first" holds the problems that break the standard, most
harmful first. "Questions" holds what only you can decide, such as whether an image is
decoration. "Worth fixing" and "Easier reading" are good practice and advice, never failures.
"For your web team" holds problems in the [theme](../glossary.md) or a plugin. Editing a page
cannot fix those, so Claude offers to write a note for whoever maintains the site.

Two entries from the "Fix first" group of a run on a small test site. The address was
replaced with an example one and the lines were wrapped. Nothing else was changed.

```
title:         Form fields with no label
why:           A screen reader user hears "edit text" with no idea what to type.
fix:           In the form builder, give every field a label. Placeholder text inside the
               field is not a label.
example_pages: https://www.example.edu/department/contact/

title:         Alternative text that is a file name
why:           "IMG_2041.jpg" tells a screen reader user nothing about the image.
fix:           Replace it with what the image shows or does.
```

Every report also carries this statement of its limits:

> Automated checks find roughly half of accessibility problems. They cannot tell whether
> alternative text is accurate, whether captions are right, whether a page works with a
> keyboard, or whether it makes sense read aloud. Passing every check here does not mean a
> page is accessible; it means the problems a machine can see are gone. The short manual
> checks in the report cover what matters most.

## What to do next

Ask Claude to fix the top items with you. It takes one finding, says where to click in
WordPress, and waits until you say it is done. A problem marked as being in a menu or widget
on every page is fixed once, in one place, so do those early.

Then choose what fits your site:

- [Image descriptions](alt-text.md), for the images that have none.
- [Broken links](broken-links.md) and [Slow pages](page-speed.md).
- [PDFs](pdf-check.md), for a PDF the checkup flagged.
- [Checking one page or a draft](page-check.md), for the ten-minute manual check on your most
  visited page. Do this one. It finds what no tool can.

After you have fixed things, ask Claude to run the checkup again and compare.

## Common questions

### It says my site redirects to a sign-in page

The site is not public yet. The check reads what a visitor sees, so there is nothing for it
to read until the site is public.

### The check found nothing. Am I done?

A check that finds nothing has ruled out the problems a machine can see. That is about half
of them. [What the checks cannot tell you](../what-the-checks-cannot-tell.md) lists the rest,
and the manual check in the [page guide](page-check.md) covers them.

### Many pages "timed out loading", or the browser "did not start"

Pages time out when the site is slow or is limiting automated visitors. Ask Claude to run
again later with a longer wait between pages. If the browser did not start, close every
browser window and try again. On a managed work computer a security setting may block it, and
your IT help desk can confirm.

[Back to the overview](../../README.md)
