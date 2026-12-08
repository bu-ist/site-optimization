# Image descriptions

Use this when images on your site have no [alt text](../glossary.md), when a checker reports
images "missing a text alternative", or when the alt text you have needs a review. Claude
drafts a description for each image and you accept or correct every draft. The result is a
fix list that you enter in WordPress by hand. Nothing is changed on your site.

## What to say

- `Write alt text for the images on https://www.example.edu/department/`
- `A checker says these pages have images missing a text alternative` (then paste the pages)
- `Review the alt text we already have on https://www.example.edu/department/people/`

## What happens

1. Claude checks that the site loads and settles two things with you. Do you want missing alt
   text added, or a review of what is there? The whole site, or certain pages? "Missing"
   covers images with no alt text, empty alt text, or a file name used as alt text.
2. Claude lists the images, waiting a second between requests, and tells you the counts. It
   also tells you what it did not read, such as pages that need a sign-in. Claude never asks
   for a password. If there are hundreds of images, you agree where to start.
3. Claude saves a copy of each image on your computer and looks at every one. If one could
   not be fetched, Claude asks you what it shows or leaves it out and says so.
4. Claude asks you, in one message, what it cannot know: who is in a photo the page does not
   name, or what an unlabeled chart is meant to show.
5. Claude drafts about one sentence for each image, and a review page opens in your browser.
   Each image stays closed until you open it. You compare the draft with the image and its
   page, correct the text if needed, and choose **Accept**, **Skip** or, for true
   decoration, **Mark as decoration**. A draft that contains a name, a number or words
   copied from the image asks you to tick a box first. **Save decisions** puts a file named
   `alt-decisions-<id>.json` in your Downloads folder.
6. Claude turns your decisions into the fix list.

Each decision on the review page takes a few seconds. The page works with a keyboard and a
[screen reader](../glossary.md), and your choices survive closing it.

## What you get

A folder in your Documents folder, `site-optimization/alt-text/<site>-<date>/`. The files you use:

| File | What it is |
|---|---|
| `alt-review.html` | The review page from step 5. |
| `<site>-alt-text-fix-list-<date>.html` | The fix list, page by page: each image, the alt text it has now, the approved alt text, and where to click. |
| The workbook with the same name | The same entries as a spreadsheet, to share the work out. |
| `decisions.json` | The record of each decision. Keep it. A later count uses it. |

A second check of the same site on the same day goes in a new folder ending in `-2`, so the
first one's report is kept.

The line the listing prints, from a run on a small test site:

```
Images to decide: 8 on 3 pages. No alt text: 5. Empty alt text: 1. File name or placeholder word: 2.
```

One entry from that site's fix list. Each label was put on one line with its value and the
long step was wrapped. The words are unchanged.

```
Page: People
Image 1 of 2: IMG_2041-300x225.png
Find it by:   Under the heading: Faculty
Alt text now: IMG_2041
New alt text: Sample jars on the lab bench
What to do
  1. Sign in to WordPress and open this page for editing.
  2. Click the image in the editor (IMG_2041-300x225.png).
  3. Find the box labeled "Alternative text". In the block editor it is in the settings
     panel on the right, under the Block tab. In the classic editor, click the pencil icon
     that appears on the image.
  4. Type or paste the new alt text in the box, in place of anything already there.
  5. Choose Update (or Save) to save the page.
```

## What to do next

Work through the fix list one page at a time in WordPress, and copy the new alt text exactly.
Some entries have a second set of steps for the Media Library. WordPress keeps alt text in two
places, and changing the Media Library does not change images already placed on pages.

Skipped and undecided images are not in the list. Images in the [theme](../glossary.md) are
in their own table to pass to your web team. Anything under "The page also needs" is a change
to the page's text, such as putting a flyer's date and place in the page itself.

When you have made your changes, ask Claude to count the images again and compare. A page
cache can show the old page for a while, so a change may take time to appear. To check a
whole page beyond its images, read [Checking one page or a draft](page-check.md).

## Common questions

### Can Claude make the changes for me?

No. This version hands you a list. It does not sign in to your site or edit it.

### Can I accept all the confident drafts at once?

No. Every draft gets its own decision. Drafts made from pictures are wrong often enough, and
plausibly enough, that your check is the point of the review. Claude can see what is in a
picture. It cannot know who the people are or why the picture is on the page.

### Can I mark photos as decoration to clear the checker's count?

Marking an image as decoration tells screen readers to skip it, so someone who cannot see the
photo is not told it exists. Checkers stop counting such images whether or not they are
decoration. Decide each one from the image and its page.

### Nobody can review the drafts right now

Claude can write the same files with every entry marked "Recommended, not yet approved". That
list is a draft until someone reviews it.

[Back to the overview](../../README.md)
