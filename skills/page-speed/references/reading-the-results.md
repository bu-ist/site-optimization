# Reading the results

A run writes three files into its results folder:

| File | What it is |
|---|---|
| `<site>-speed-<date>.html` | The report, for the person to open in a browser. |
| `<site>-speed-<date>.xlsx` | A workbook: one row per page, every item, and each page's fifteen largest files. |
| `speed.json` | The same results for you to read. |

## speed.json

| Field | Meaning |
|---|---|
| `conditions` | The screen, connection and processor each page was loaded under. |
| `limits` | What lab numbers can and cannot tell. Say it in your own words. |
| `runs` | How many times each page was loaded. With more than one, the middle result is shown. |
| `pages` | One entry per page. |
| `you_can_change` | Heavy things in content, menus, widgets and banners, grouped by kind, largest saving first. |
| `questions` | Things only the person can answer, such as whether an outside service is still used. |
| `web_team` | Things that come from the theme, plugins or the server. |
| `items` | Every single finding. |

Each entry in `pages`:

| Field | Meaning |
|---|---|
| `timing_ms.main_content` | When the largest thing on the first screen was drawn, in milliseconds. This is the number to lead with. Google calls it Largest Contentful Paint. |
| `main_content` | `Good` (2.5 s or less), `Needs work` (up to 4 s) or `Slow`. |
| `timing_ms.shift`, `while_loading` | How much the page moved while loading. `Steady` is 0.1 or less; over 0.25 is `Jumps a lot`. Google calls it Cumulative Layout Shift. |
| `timing_ms.first_byte` | When the first part of the page arrived from the server. |
| `timing_ms.first_paint` | When anything at all appeared. |
| `timing_ms.loaded` | When the browser finished loading what the page asked for up front. |
| `timing_ms.blocked` | How long scripts kept the browser too busy to answer a tap. |
| `bytes`, `requests` | How much was downloaded and in how many files, during loading and the three seconds after. |
| `bytes_by_type` | The same total split into images, scripts, fonts, style sheets, media and the rest. |
| `main_element` | What the largest thing on the first screen was: an image or a block of text, where it sits, and whether it was marked to load late. |
| `runs_ms` | The main-content time of each load, when there was more than one. |
| `error` | Why the page could not be measured, if it could not. |

Each entry in `you_can_change`, `questions` and `web_team` has a `title`, `why`, `fix`,
the number of `pages` and `places`, and `saves_bytes`: an estimate of how much need not be
downloaded if the fix is made. It is an estimate. For an oversized image it is the share of
the file that holds pixels the page never shows; for an embed it is everything the embed
downloaded.

Each entry in `items` names the `page`, the part of the page (`where`), the image or embed
(`text`), and a `detail` such as "hero.png is 2400 pixels wide and 1.8 MB; the page shows it
at most 800 pixels wide".

## What counts as the person's to change

An image, GIF, embed or video in the page content, a menu, a widget or a banner is the
editor's. The same thing in the header, footer or a generated listing belongs to the theme
or a plugin and goes to the web team.

An oversized image that the theme picked from a set of sizes (the page offers several
versions and the browser chose one) also goes to the web team, because the editor did not
choose the size.

## What the thresholds are

Main content within 2.5 seconds is good and over 4 seconds is poor. Layout shift of 0.1 or
less is good and over 0.25 is poor. These are the thresholds Google publishes for its Core
Web Vitals (https://web.dev/articles/vitals). Google applies them to what real visitors
experienced, at the 75th percentile. Here they are applied to a single lab load, so use them
as a guide to which pages need attention.

The other limits are this tool's own judgment of when something is worth mentioning: an
image file over 500 KB, an image with more than one and a half times the pixels it needs
that wastes at least 100 KB, an embed that downloads over 500 KB, outside services that add
up to over 300 KB.
