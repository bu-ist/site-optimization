# Broken links

Use this to find the links, images and embedded frames on your site that no longer load, with
where each one is and how to fix it. Run it again after you have fixed some.

## What to say

- `Find the broken links on https://www.example.edu/department/`
- `Check the links again now that I have fixed some`
- `I have a list of broken links from another tool. Which ones are real?`

## What happens

1. Claude makes two requests to see whether your start page loads for a visitor and whether
   the site's [robots.txt](../glossary.md) allows the check. If either is a problem, Claude
   tells you what it found and stops there.
2. Claude tells you the scan has started. It makes about one request a second, so a site of a
   hundred pages takes several minutes.
3. The scan reads your pages as a visitor who is not signed in, up to 150 pages unless you
   ask for more. A folder address like the one above checks that part of the site only.
4. Every link, image and embedded frame is asked for once. Each one that did not answer as
   working is asked for a second time.
5. Claude tells you how many pages and links were checked and what was found, starting with
   what you can fix in one place.

A link is called broken only when both answers said the same thing: the page is not there, no
site exists at that name, or the link redirects without end. A site that refuses automated
checks, a timeout and a server error are never called broken. Those links go in a list for
you to open yourself. The check needs Python only, with no browser. It does not sign in,
submit a form, or change anything on your site.

## What you get

A folder in your Documents folder, `site-optimization/links/<site>-<date>/`, with five files:

| File | What it is |
|---|---|
| `<site>-broken-links-<date>.html` | The report. Open it in your browser. |
| `<site>-broken-links-<date>.xlsx` | The same lists as sheets you can sort and filter. |
| `links.json` | The same content in the form Claude reads. |
| `<site>-crawl-<date>.csv` | Every link the scan found, one row for each page it is on. |
| `crawl-summary.json` | What the scan read and what it skipped. |

A second check of the same site on the same day goes in a new folder ending in `-2`, so the
first one's report is kept.

The report sorts links by what you can do. "Fix once" holds a broken link that sits in a
[menu](../glossary.md) or [widget](../glossary.md) on many pages, where one change fixes
every page. "Fix these" holds broken links in page content. "Check these yourself" holds
links the check got no clear answer for. "For your web team" holds broken links in the
header, footer or other parts you cannot edit. "Not checked" says what this run did not see.

Two rows from `links.json` for a small test site. The address was replaced with an example
one, the lines were wrapped and a few fields were left out. Nothing else was changed.

```
"pages_read": 11, "links_checked": 36
fix
  page:    https://www.example.edu/department/
  where:   Page content
  text:    our old handbook
  problem: The page was not found (404).
  fix:     Change the link to the right page, or remove it.

check_yourself
  text:    Our profile
  problem: The site refused the automated check (403). Some sites, LinkedIn among them,
           refuse every automated check; the link may work in a browser.
  fix:     Open the link yourself. If it loads, leave it. If it does not, change or remove
           the link.
```

## What to do next

Ask Claude to go through the fixes one at a time. It takes one link, says where to click in
WordPress, and waits until you say it is done. Links in a menu or a widget are edited under
**Appearance**. Many editors do not have **Appearance** in their WordPress menu. If you do
not, Claude helps you write a short note to whoever manages the site.

When you have fixed what you can, ask Claude to run the scan again. A fixed link disappears
from the report. If your site sits behind a cache, a page can keep showing the old link for a
while after you save it.

If you have a CSV of broken links from another tool, give it to Claude with your site's
address. Claude checks every link in it again, drops what works, and writes the same report.

## Common questions

### It says my site sends visitors to a sign-in page

The site is not public. This check reads only what a visitor can open, so there is nothing
for it to read until the site is public.

### It says robots.txt asks automated visitors to stay out, or to slow down

Claude asks whether the site is yours to check. If it is, Claude can run the scan anyway. If
it is not, the check stops. The same happens when the site's robots.txt cannot be read
because the server gave an error or no answer: the robots.txt standard says to stay out until
it can be read, so try again later. A scan also stops early when the site asks it to slow down three
times. The report then covers what was read, and you can ask Claude to try again later.

### A link is under "Check these yourself" but it works when I click it

Then it needs nothing done. The check could not tell what you would see, so it asked you to
look. If many links in that list say the site did not answer, the connection may have dropped
during the check. Ask Claude to run it again.

### It found no broken links. Does my site have none?

The report says what was checked, for example "42 pages and 310 links, and no broken ones".
It cannot see pages behind a sign-in, links that scripts add after a page loads, or pages
beyond the page limit. [What the checks cannot tell you](../what-the-checks-cannot-tell.md)
has more.

[Back to the overview](../../README.md)
