# Reading the broken-links report

A scan writes five files into one folder, `Documents/site-optimization/links/<site>-<date>/` unless
`--out` says otherwise.

| File | What it is |
|---|---|
| `<site>-broken-links-<date>.html` | The report a person reads. Open it in a browser. |
| `<site>-broken-links-<date>.xlsx` | The same lists as sheets that can be sorted and filtered. |
| `links.json` | The same content for other tools, and for you. |
| `<site>-crawl-<date>.csv` | Every link the crawl found, one row for each page it is on, with the first answer. |
| `crawl-summary.json` | What the crawl read and skipped. `reduce` reads it when it is beside the CSV. |

## How a link ends up in each list

The crawl asks for every link once. Anything that did not answer as working is asked for a
second time, and then the page it is on is read to find which part of the page holds it.

| List | What is in it |
|---|---|
| Fix these (`fix`) | Broken on both requests, in a part of the page an editor changes. One row for each page. |
| Fix once (`fix_once`) | The same broken link in the same part of many pages, usually a menu or a widget. One row, because one change fixes every page. |
| Check these yourself (`check_yourself`) | The check got no clear answer: the site refused it (403, 429, 999), answered with a server error, timed out, or its certificate could not be verified. These are not known to be broken. |
| For your web team (`web_team`) | Broken on both requests, in the header, footer, a generated listing or other markup the theme or a plugin writes. Editing a page does not change these. |
| Not checked (`not_checked_links`) | Links that lead to a sign-in page, and addresses the site's robots.txt asks robots to skip. |
| Dropped (`dropped`, in the JSON only) | Failed the first time and loaded the second, no longer on the page, or an empty link no visitor can see. Not shown to the person. |

"Broken" means one of four things, each seen twice: the address answered that the page is not
there (404 or 410), no site exists at that name, the link redirects in a loop or more than 20
times, or the address is not a valid web address. A WordPress draft preview link (an address
containing `preview=true`) that visitors cannot open is reported as a draft preview, whatever
code it answered with.

"Many pages" means the link is in the same part of at least 10 pages, or of at least 3 pages
that make up half or more of the pages read.

## Where a link sits

The part of the page comes from markup that is the same under any WordPress theme: menu items,
widgets and the post content area first, then the page's landmarks (main, nav, header, footer,
aside). An organization profile can add its own rules.

| Part of the page | Who changes it |
|---|---|
| Page content | The editor, in the page editor. |
| Navigation menu | Whoever can edit menus. In stock WordPress that is an Administrator, not an Editor. |
| Widget | Whoever can edit widgets, as for menus. |
| Page banner (when a profile defines one) | The editor, in the page's banner settings. |
| Site header, Site footer, Navigation outside a menu, Sidebar outside a widget, Page title or post details | The web team: the theme or a plugin writes these. |
| Generated listing | The web team, or fixed at the source: the listing is built from posts or events. |
| On the page | The check did not recognize the area. On one page it is listed to fix; on many pages it goes to the web team. |

## Fields in links.json

Top level: `site`, `date`, `source` (`crawl`, or `csv` when the links came from another tool's
file), `pages_read`, `links_checked`, `pages_not_read` (found but beyond the page limit),
`pages_skipped_by_robots`, `counts`, and `not_checked`, a list of plain sentences saying what
this run could not see. Pass those sentences on rather than rewriting them.

Each row of `fix` has `page`, `where` (the part of the page), `kind`, `thing` (page, file,
image or embed), `text` (the link text to look for), `url`, `problem`, `fix` and `recheck` (the
second answer, for the record).

Each row of `fix_once`, `check_yourself`, `web_team` and `not_checked_links` has `url`,
`where`, `text`, `problem`, `fix`, `recheck`, `pages` (how many) and `example_pages` (up to five). In
`web_team`, `what_is_wrong` says how the link is broken and `problem` says why it is the web
team's.

## What the check never sees

Every report lists what it did not check. The parts that are always true:

- Links that scripts add after a page loads. The check reads the HTML the server sends and
  does not run scripts, so a menu or a listing built in the browser is invisible to it.
- Pages reached only by signing in, searching or submitting a form.
- Whether a working link goes to the right place, and whether a link to a section of a page
  lands on a section that exists.
- Style sheets, scripts, background images and the alternative image sizes a browser picks
  from. Only links, images and embedded frames are checked.
- A page that is Private or a draft is broken for visitors even when it opens for the editor
  while they are signed in. The check sees what visitors see.

The parts that depend on the run are counted: pages left unread by the page limit, pages and
links robots.txt asked it to skip, pages that led to a sign-in, and addresses that differ only
in their query string beyond the first five for one page (calendar months and filters).
An address with a query string whose canonical link names another page (WordPress's
`?nb=1`) is read as that page, so its links are listed once.

Links to other sites are asked for without reading those sites' robots.txt. Each is one
request, at most one at a time to any site, a second apart.
