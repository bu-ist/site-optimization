# Starting from an accessibility checker's results

Many people arrive with a report from an automated checker (Siteimprove, WAVE, axe, Lighthouse
or another) that says images are missing a text alternative. Nothing in this skill needs a
checker. This note is for turning such a report into the work, and for not being misled by
its score.

## What checkers call these issues

The names vary; the checks are much the same.

| What the report says | What it usually is | Where it fits here |
|---|---|---|
| Image missing a text alternative | an `<img>` with no alt attribute at all | fill mode: state `missing` |
| Link missing a text alternative, or a link with no accessible name | a linked image with empty alt and no other text in the link, or an empty link the theme draws as an icon | fill mode for the first; the web team for the second |
| Is this file name an appropriate text alternative? | alt text that is a file name | fill mode: state `placeholder` |
| Image alt text is redundant | alt that repeats the text beside it | review mode |

Look at the page's HTML to see which kind an occurrence is before drafting anything. A link
reported with no name is often not a content image at all: a theme that draws an icon inside
an empty link produces the same result, and no alt text an editor can write will reach it.

## Turning the report into an inventory

1. In the checker, open the issue and export or copy its list of pages.
2. Save the page addresses one per line in a text file. A column copied out of a CSV export
   works; lines that are not addresses are ignored.
3. Run `alt.py inventory <site> --pages <file>`. Fill mode covers the missing-alt and
   file-name issues. Add `--mode all` to also look at alt text that already exists.
4. A page the inventory could not match to a WordPress post is listed in its output, and its
   images are still read from the page as a visitor gets it.

## The scoring trap

An image with empty alt is treated as decorative, so most checkers stop counting it. Marking
images as decoration therefore improves the score whether or not they are decoration, and
takes those images away from the people the check exists for. Decide each one from the image
and its page, never from the score.

The reverse also holds. A checker passes a file name, "image", or a description of the wrong
picture, because it tests that alt text exists and cannot tell whether it is right. Most of
the work in this skill does not change a checker's score at all: replacing a bad description
with a good one scores the same before and after.

So report the work first (images described, images a person decided are decoration, file
names replaced), and the checker's numbers second, as what the checker will now show.

## What alt text cannot fix

Some image-related results are about the page's markup, not its alt text, and go to whoever
maintains the theme or the page:

- A photo that links to a profile, next to a text link to the same profile. Giving the photo
  alt text clears the "link with no name" result and makes a listener hear the name twice.
  The better fix is one link around both, with empty alt on the photo. The read-through
  reports this as `adjacent-same-target`.
- An empty link left behind in a page's content. Remove the link.
- An empty link the theme draws as an icon. The theme needs to give it a name.

## After the changes

Checkers rescan on their own schedule, and a page cache can keep serving the old page for a
while, so a rescan right after a change may still show the old result. `alt.py count` with a
fresh inventory shows the same thing from this side: how many images have no alt text, empty
alt text or a file name, before and after. Dismissing an occurrence in the checker ("can't
fix", "not an issue") is the person's decision.
