# Slow pages

Use this when a page or a site feels slow, or someone has told you it is. Claude measures the
page the way a phone on a slow connection loads it, says what is heavy, and separates what
you can change in the editor from what needs your web team.

## What to say

- `Why is this page slow? https://www.example.edu/department/about/`
- `Which images on my site should I shrink? https://www.example.edu/department/`
- `I replaced the big photo. Measure the page again.`

## What happens

1. Claude asks for the address. If you name one page, it measures that page. If you say "my
   site", it measures the home page and the pages its menu links to, five pages unless you
   ask for more.
2. Each page is loaded in a browser with no window and an empty profile, so every load is a
   first visit. The screen is phone sized, the connection is slowed to 1.6 megabits per
   second and the processor is slowed four times: roughly a mid-range phone on slow 4G.
3. A single page is loaded three times and the middle result is used. That takes about a
   minute for an ordinary page and longer for a heavy one. For a site, each page is measured
   once.
4. Claude tells you how long the [main content](../glossary.md) took to appear on each page.
   2.5 seconds or less is good and more than 4 seconds is slow. Those are the thresholds
   Google publishes for its Core Web Vitals.
5. Claude tells you whether the page holds still while it loads, then what you can change,
   largest saving first. Each item names the page, the image or [embed](../glossary.md), how
   big it is, and what to do in the WordPress editor.
6. Claude asks whether your department still uses each outside service the page loads.
   Scripts, fonts, server response and theme output go in a separate list for your web team,
   and Claude offers to write a short note you can pass on.

The check only reads. It does not sign in, click, or change anything.

## What you get

A folder in your Documents folder, `site-optimization/speed/<site>-<date>/`, with three files:

| File | What it is |
|---|---|
| `<site>-speed-<date>.html` | The report. Open it in your browser. |
| `<site>-speed-<date>.xlsx` | A workbook: one row per page, every item, and each page's fifteen largest files. |
| `speed.json` | The same results in the form Claude reads. |

A second check of the same site on the same day goes in a new folder ending in `-2`, so the
first one's report is kept.

Part of `speed.json` for one deliberately heavy test page. The address was replaced with an
example one, the lines were wrapped and most fields were left out. Nothing else was changed.

```
url:           https://www.example.edu/department/
main_content:  Slow
timing_ms:     main_content 5352
while_loading: Jumps a lot
bytes:         1004981

title:         Images with far more pixels than the page shows
detail:        wide.png is 1200 pixels wide and 422 KB; the page shows it at most 160
               pixels wide
fix:           Select the image in the editor and pick a smaller size in the block's
               settings (Large or Medium instead of Full Size). If the original is very
               large, resize it to about 2,000 pixels wide before you upload it.
saves_bytes:   401750
```

These are [lab measurements](../glossary.md): one computer, one moment, a simulated phone.
They show what is heavy and let you compare a page with itself after a change. They are not
what any particular visitor experienced. If your site has enough traffic, Google Search
Console's Core Web Vitals report shows what real visitors experienced.

## What to do next

Start with the first item under "You can change", because it saves the most. For an oversized
image, select it in the editor and choose **Large** or **Medium** in the size control, which
is called **Resolution** in current versions of WordPress and **Image size** in older ones.
Claude walks you through the others.

After you change something, ask Claude to measure the same page again and compare. The
numbers move a little between runs even when nothing changed. A difference of a few tenths
of a second is noise. For the rest of the site, read
[Checking a whole site](site-checkup.md).

## Common questions

### What score did my page get?

There is no score out of 100. Claude gives sizes and seconds, because a score hides what to
do.

### Will shrinking this image make the page load in two seconds?

Nobody can promise that. What the report can say is how big the file is, how big the page
shows it, and roughly how much of the download a smaller size saves.

### It says the page "timed out loading"

The page did not finish loading in 90 seconds on the slowed connection. For a visitor on a
slow phone, that is the answer. Claude can measure once at your computer's full speed to see
what is on the page.

### The numbers differ a lot between runs

Something on the page changes from load to load, such as a rotating banner, or your computer
was busy. Ask Claude to load the page five times.

### My page freezes when I tap the menu

This check cannot measure how quickly a page responds to a tap, because nobody is using the
page while it is measured.

[Back to the overview](../../README.md)
