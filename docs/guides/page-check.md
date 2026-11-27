# Checking one page or a draft

Use this for one page that is live, or for a draft before you publish it. Claude checks it,
helps you fix what it finds one item at a time, and then walks you through a short check by
hand of what no tool can see.

## What to say

- `Check this page: https://www.example.edu/department/visit/`
- `Check my draft before I publish it` (then paste the draft)
- `Is this table OK?` (then paste the table)

## What happens

1. Claude asks for the page address or the draft, and for nothing else. For a draft, paste
   what you have. In the [block editor](../glossary.md), open the **Options** menu (three
   dots, top right), choose **Code editor**, select everything and copy it, then choose
   **Exit code editor**. In the classic editor, click the **Text** tab and copy everything.
   A preview link does not work, because a preview needs your sign-in.
2. A live page opens in a browser with no window, signed in to nothing. It is loaded twice,
   and only what was found both times is kept.
3. A draft is read as markup (the HTML behind the page), then placed in a plain page laid
   out the way a theme lays out a post and checked in the browser. Scripts in a draft are
   never run, and nothing in it is loaded from the internet. With no Chrome or Edge on the
   computer, a draft is still checked from its markup and Claude tells you what was skipped.
4. Claude reports what it found, most harmful first. For each problem you hear what is wrong,
   where it is, why it matters to a real person, and which editor control fixes it. For a
   draft, "where" includes the block and the line.
5. Claude asks you the questions a tool cannot answer, such as whether an image is decoration
   or whether a bold line is meant as a heading.
6. If something comes from the [theme](../glossary.md) or a plugin, Claude says that editing
   the page cannot fix it and offers to write a note for whoever maintains the site.
7. For a draft, Claude can show corrected markup for one finding, with the reason for each
   change. You decide whether to use it. Claude does not write
   [alternative text](../glossary.md) for an image it has not seen.
8. Claude offers the manual check every time, even when the automated check found nothing.
   It takes about ten minutes. Claude gives one step and waits for your answer before the
   next. You can stop after any step.

The manual check has seven steps: use only the keyboard, zoom to 400%, read the headings
alone, read the links alone, check the alternative text, play the video with captions on, and
submit a form with a mistake in it. For a draft, the keyboard, zoom and form steps need the
WordPress preview, which you open yourself. The others can be done on the draft right away.

## What you get

A page check writes no report and no workbook. The result arrives in the conversation. If you
want to keep it, ask Claude to save the result to a file.

Part of the result for a short test draft. The lines were wrapped. Nothing else was changed.

```
title: Data tables with no header cells
why:   Without headers, a screen reader reads a grid of values with nothing to say what
       each one is.
fix:   In the Table block's settings turn on Header section so the first row becomes headers.
block: Table block
line:  10

title: Bold lines that may be standing in for headings
ask:   Is this bold line the title of the section under it?
text:  Getting here
```

A draft result also carries notes such as this one:

> The draft was drawn without your site's theme, so contrast results cover only colors set in
> the draft itself. The theme's colors, fonts and layout need the preview or the published
> page.

Claude closes by saying which problems are fixed, which manual checks you did, and which are
still open.

## What to do next

Fix one item at a time. When you say one is done, Claude gives you the next. After you
accept changes to a draft, Claude checks the new version again. Once the page is published,
ask Claude to check its address as well. That is the only way to see it inside your theme.

For the whole site, read [Checking a whole site](site-checkup.md). For descriptions of many
images, read [Image descriptions](alt-text.md).

## Common questions

### So, does it comply now?

Claude does not answer that with a yes. A tool sees about half of the problems. Conformance
is a claim about the whole page, and it takes a person, a keyboard and a
[screen reader](../glossary.md) to back it up. What Claude can tell you is which
machine-visible problems are fixed, which manual checks are done, and which are still open.
[What the checks cannot tell you](../what-the-checks-cannot-tell.md) has more.

### It says the page "redirects to a sign-in page" or "timed out loading"

A page that redirects to a sign-in page is not public. A page that timed out is slow or
limits automated visitors, and Claude tries it once more. Either way, you can give Claude the
content as a draft.

### WAVE or Siteimprove reports something this check does not

Tools test different rules and count differently. Claude checks the page here and compares
the two results item by item. This check covers [WCAG](../glossary.md) 2.0 and 2.1 at levels
A and AA, plus target size from 2.2. The other criteria new in 2.2 are not tested.

### Most of the result is questions about parts of the page it does not recognize

The page is not laid out with the usual content markup. Claude asks you which parts you edit.

[Back to the overview](../../README.md)
