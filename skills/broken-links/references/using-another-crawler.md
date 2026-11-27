# Using a list of links from another crawler

Many tools crawl a site and export a list of broken links: desktop crawlers such as Screaming
Frog, and hosted services such as Siteimprove. Their lists tend to be long and
full of links that are not broken: timeouts, sites that refuse crawlers, links behind a
sign-in. The `reduce` command takes such a list and does the rest of the work: it asks for
every link again, drops what loads, finds where each remaining link sits on its page, and
writes the same report a scan writes.

```
python3 "${CLAUDE_SKILL_DIR}/scripts/linkcheck.py" reduce "path/to/bad-links.csv" --url https://www.example.edu/department/
```

`--url` is the address of the site the list is about. It is needed for any file that did not
come from this tool's own `crawl` command. The results are written beside the CSV unless
`--out` names another folder.

## What the file needs

A CSV with a heading row. Two columns are needed and two more help.

| Column | Heading | Other headings that are read the same way |
|---|---|---|
| The link | `url` | `link`, `link url`, `destination`, `broken link`, `target`, `address` |
| The page the link is on | `On page` | `page`, `page url`, `source`, `source url`, `found on`, `from`, `referrer` |
| The link text (optional) | `link text` | `anchor`, `anchor text`, `text` |
| The result (optional) | `status` | `status code`, `result` |

Headings are matched without regard to capitals. If the person's export uses other headings,
ask them to open it in a spreadsheet program, rename the columns to the four in the Heading
column, and save it as CSV again.

A row whose status starts with a code below 400 is treated as working and skipped, so a file
of every link works as well as a file of broken ones. A row with no status is treated as
flagged. One row for each page a link is on gives the best report; when the link text is
missing it is read from the page.

Scrutiny's `bad-links.csv` already has these headings. Screaming Frog's inlinks exports head
the page column `Source` and the link column `Destination`, which are read as they are.

## What to tell the person about a report made this way

- The list of links is the other tool's. This check does not know which pages that tool read
  or what it skipped, and the report says so. A link the other tool missed is missed here too.
- Some crawlers remove the part of an address after the question mark. When the page holds
  the full address and the full address loads, the row is dropped as a shortened address. A
  link that fails only with its query string, which a crawler that removes query strings
  never flags, cannot be found from such a list. This tool's own scan keeps query strings.
- Without a page count the check cannot tell "half the site" from "a few pages", so a link is
  called site-wide only when it sits in the same part of 10 or more pages.

## Running the two stages yourself

`scan` is `crawl` followed by `reduce`. To crawl now and reduce later, or to look at the raw
list first:

```
python3 "${CLAUDE_SKILL_DIR}/scripts/linkcheck.py" crawl https://www.example.edu/department/
python3 "${CLAUDE_SKILL_DIR}/scripts/linkcheck.py" reduce "path/to/<site>-crawl-<date>.csv"
```

`crawl` prints the path of the CSV it wrote. `reduce` on that file needs no `--url`, because
the crawl saved the site's address beside it.
