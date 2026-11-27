# Site Optimization

Site Optimization helps the people who look after a website find what gets in their visitors' way
and fix it. You give Claude your site's address and ask in plain words. Claude reads your
public pages the way a visitor would and comes back with a short list: what is wrong, which
page it is on, why it matters, and where to click in WordPress to fix it.

It is written for people who edit a department, class or small organization site and are
not developers.

## What you can ask

| Say something like | What you get |
|---|---|
| "Check my site: https://www.example.edu/department/" | Every public page read and one ranked list of what to fix, most harmful first. Start here. |
| "Check this page before I publish it" | One page or a draft checked, then a ten-minute guided check of what no tool can see. |
| "Write alt text for the images on my site" | A description drafted for each image that lacks one, for you to accept or correct one at a time. |
| "Find the broken links on my site" | Every link checked, and each failure asked for a second time before it is called broken, with where it is and how to fix it. |
| "Why is this page slow?" | The page measured as a phone on a slow connection loads it, and the images and embeds you could shrink. |
| "Is this PDF accessible?" | Whether a screen reader can read the PDF and the quickest route to fixing it, starting with whether it should be a web page. |
| "What does the law require, and by when?" | What the United States web accessibility rules say, each date with its source. |

The site, link and speed checks save a report you can open in your browser and a workbook
you can sort and share. The alt-text skill gives you a review page and a fix list, and a
single page, a single PDF or a question about the rules is answered in the conversation.
Problems that live in the site's theme or a plugin, which you cannot fix by editing a page,
are set aside in their own list to pass to whoever maintains the site.

## What it does not do

- **It does not change your site.** It reads public pages and writes reports. You make the
  changes. The one exception is for developers: the alt-text skill includes a separate
  reference for writing text a person has approved with WP-CLI, on a server they control.
- **It does not sign in.** It sees what any visitor sees, and nothing else.
- **It does not say your site is "accessible" or "compliant."** Automated checks find about
  half of accessibility problems. Every report says what was checked and what still needs a
  person. See [what the checks cannot tell you](docs/what-the-checks-cannot-tell.md).

## What you need

- Claude with the ability to run programs on your own computer: the **Code** tab of the
  Claude desktop app, or Claude Code in a terminal. See
  [where it runs](docs/where-it-runs.md) for other places.
- **Python 3.9 or newer.** Macs and most Linux computers have it. On Windows, install it
  from https://www.python.org/downloads/ and tick "Add python.exe to PATH" in the installer.
- **Google Chrome or Microsoft Edge.** You almost certainly have one. The broken-link check
  and the PDF check work without a browser.

Nothing else is installed or downloaded. If something is missing, the first thing a check
does is tell you what and how to get it.

## Install

In the Claude desktop app:

1. Open **Customize**, then **Plugins**.
2. Choose **Add**, then **Add marketplace**, and enter `bu-ist/site-optimization`.
3. Find **site-optimization** in the list and install it.

In Claude Code in a terminal, run these two commands:

```
claude plugin marketplace add bu-ist/site-optimization
```

```
claude plugin install site-optimization@site-optimization
```

To get a newer version later, run `claude plugin update site-optimization@site-optimization`, or use
**Update now** on the plugin's page in the app.

If your organization manages Claude for you, the plugin may already be installed. Ask Claude
"do you have the site-optimization skills?" to find out.

## Your first checkup

1. Start a new session in the Code tab.
2. Type: `Check my site: ` followed by your site's address.
3. Claude checks that your computer is ready, then reads your pages. It takes about four
   seconds a page, so a site of a hundred pages takes six or seven minutes. Some sites ask
   automated visitors to go slowly, and Claude will tell you if yours does.
4. Claude tells you what it found and where the report is. Ask it to walk you through the
   first fix.

A report's first section looks like this:

> **Fix first**
>
> **Images with no alternative text.** 10 places on 9 pages. WCAG 1.1.1.
> A screen reader announces the file name or skips the image, so whatever the image says is
> lost. *Select the image in the editor and fill in Alternative Text with what the image
> tells a sighted reader. If it is only decoration, leave the field empty so screen readers
> skip it.*
>
> **Links with no text.** 9 places on 9 pages. WCAG 2.4.4.
> The link is announced as just "link", and keyboard users land on something they cannot
> identify. *Give the link words that say where it goes.*

Then questions only you can answer ("Does this image tell the reader something?"), good
practice worth doing, advice on easier reading, and the list for your web team.

## Guides

- [Checking a whole site](docs/guides/site-checkup.md)
- [Checking one page or a draft](docs/guides/page-check.md)
- [Image descriptions](docs/guides/alt-text.md)
- [Broken links](docs/guides/broken-links.md)
- [Slow pages](docs/guides/page-speed.md)
- [PDFs](docs/guides/pdf-check.md)
- [What the rules require](docs/guides/accessibility-rules.md)
- [Words used in the reports](docs/glossary.md)
- [Privacy and safety](docs/privacy-and-safety.md)
- [What the checks cannot tell you](docs/what-the-checks-cannot-tell.md)
- [The evidence behind the design](docs/evidence.md)

## For organizations

An organization can add its own web standard, fix wording and page layout as a
[profile](profiles/README.md), so reports cite the organization's checkpoints beside WCAG
and send theme problems to the right team. Boston University's profile is included as a
working example.

## Why it is built this way

The order of the reports follows what screen reader users say blocks them most. The limits
on what the tools claim follow what disabled people's organizations have said about products
that promise compliance in one step. [The evidence notes](docs/evidence.md) give the sources
for each design decision.

## Contributing

Reports of wrong or confusing results are the most useful contribution. See
[CONTRIBUTING.md](CONTRIBUTING.md).

## License and credits

GPL-3.0-or-later. See [LICENSE](LICENSE).

Maintained by the Boston University IS&T Web Team. The PDF skill's advanced tools come from
Jonathan Williams's pdf-accessibility project; see
[skills/pdf-check/CREDITS.md](skills/pdf-check/CREDITS.md). Page checks use
[axe-core](https://github.com/dequelabs/axe-core) by Deque Systems, bundled under its own
license in `lib/third-party/`.
