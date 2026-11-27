# Organization profiles

A profile teaches the checks about one organization: its own web standard, the words it uses
for a fix, where things are on its pages, and which problems belong to its theme and not to
the people who edit pages. A profile is data. The only code in one is an optional page
script, described at the end.

Each profile is a folder here with a `profile.json`:

```
profiles/
  bu/
    profile.json     Boston University
    alt-text.md      extra guidance the alt-text skill reads for this organization
```

`profiles/bu/` is a working example. Copy it, delete what does not apply, and change the
rest.

## How a profile is chosen

- By address. `match` lists host name endings. A profile with `"match": ["example.edu"]` is
  used for `www.example.edu` and `sites.example.edu`.
- By name: `--profile example`.
- By path: `--profile /path/to/profile.json`. A team can keep additions it does not want to
  publish in its own file and pass it after the public one. Later profiles add to list
  values and replace single values.
- `--profile none` turns profiles off.

## Rules for what goes in a public profile

- Quote the organization's standard from its public pages, word for word, and record the day
  you read it in `standard.read`. Do not paraphrase a policy into a requirement.
- Mark a check `required` only when the organization's text says "must", "required" or
  "cannot". Everything else stays good practice.
- Nothing internal: no staff names, ticket numbers, private host names or network details.
  The repository's purity test fails on them.
- Describe theme and plugin problems neutrally. "The theme's search button has transparent
  text over an icon" is a fact an editor can use. Blame is not.

## The keys

Every key is optional.

| Key | What it is |
|---|---|
| `name`, `about` | The organization and a sentence about the profile. Shown nowhere; for the next person who edits the file. |
| `match` | Host name endings the profile applies to. |
| `standard` | `name`, `short` (the abbreviation shown beside findings), `url`, `basis` (the WCAG version and level it is built on) and `read` (the date you read it, as YYYY-MM-DD). |
| `checkpoints` | The standard's numbered sections: `{"1": "Text Alternatives", ...}`. |
| `checks` | Changes to individual checks. See below. |
| `links` | The organization's own guidance, listed at the end of reports: `[{"label": ..., "url": ...}]`. |
| `team_name` | Who looks after the theme and plugins, as an editor should address them. Reports say "for" this name where they would say "your web team". |
| `required_link_text` | Link wordings the organization forbids, lower case: `["click here", "here"]`. Links with exactly this text become required fixes. |
| `policy` | `{"accessibility_contact": true}` makes the checkup look for a published way to report an accessibility barrier and report its absence. |
| `login_pattern` | A regular expression for the organization's sign-in addresses. A page that redirects to one is reported as not public. |
| `skip_path` | A regular expression for paths the crawl should not visit. Replaces the built-in list. |
| `page_gap` | The least number of seconds to wait between pages on this organization's sites. |
| `host_aliases` | Pairs of host names that are the same site, such as a staging host and its public host: `[["staging.example.edu", "www.example.edu"]]`. Links between them count as internal. |
| `listing_templates` | WordPress page template names (the part after `page-template-` in the page's body class) whose content is generated from other pages. A page using one is not reported as blank when its own content area is nearly empty. |
| `known_issues` | Theme and plugin problems to route to the team. See below. |
| `theme_rules` | axe rule ids that on this organization's sites are always the theme's, such as `"region"`. |
| `page` | Where things are on the organization's pages. See below. |
| `page_script` | A JavaScript file in the profile folder for checks only this organization needs. |

### `checks`

Keyed by check id. The ids are in `lib/sclib/catalog.py`, and each entry in a run's
`findings.json` carries its id in the `check` field.

```json
"checks": {
  "link-generic": {
    "checkpoint": 11,
    "requirement": "Do not use \"click here\" or \"here\" for link text."
  },
  "blank-page": {
    "required": true,
    "requirement": "Cannot have blank pages.",
    "requirement_from": "Example University's launch requirements",
    "fix": "Add the page's content, or remove the page and its menu link."
  }
}
```

| Field | Meaning |
|---|---|
| `checkpoint` | The number of the standard's section this check falls under. The report shows it beside the WCAG criterion. |
| `requirement` | The organization's own sentence, quoted. The report prints it under the finding. |
| `requirement_from` | Where the sentence is from, when it is not the main standard: a policy, a launch checklist. |
| `required` | `true` moves the finding into "Fix first". |
| `title`, `why`, `fix`, `ask` | Replace the built-in wording. Change `fix` when the organization has its own tool or contact for the job. |
| `harm` | 1, 2 or 3. Changes the ranking. Leave it alone unless the organization has evidence. |
| `note` | A short remark shown with the finding. |

### `known_issues`

Each entry sends matching findings to the team list with a note, so one theme problem is
reported once to the people who can fix it and not to every editor.

```json
{
  "rules": "color-contrast",
  "match": "search-submit",
  "owner": "The theme (search button)",
  "note": "The search button has transparent text over an icon, so checkers report no contrast. Look at the button once to confirm it is visible."
}
```

`rules` is a regular expression that must match the whole check or axe rule id. `match` is a
regular expression searched for in the element's HTML.

### `page`

| Field | Meaning |
|---|---|
| `locate` | A list of rules, first match wins, that name the part of the page an element is in. Each has `class` (a regular expression tested against the class names of the element and its ancestors), `where` (the words the report uses) and `kind`: `content`, `menu`, `widget` and `banner` are places an editor changes; `template` and `listing` are written by the theme or a plugin and go to the team. |
| `content_selectors` | CSS selectors for the areas editors write in. Content checks look only inside them. |
| `scope_selectors` | More areas to check as editor content, such as a banner. |
| `background_media` | A CSS selector for areas where video is decoration. Video inside is treated as background and asked about as motion, not as media needing captions. |
| `nav_target_min` | The smallest touch target, in pixels, the organization's standard allows for navigation controls. |

## Testing a profile

Run a checkup on a small site of the organization with and without the profile and compare:

```
python3 skills/site-checkup/scripts/checkup.py scan https://www.example.edu/department/ --max-pages 20 --profile example
python3 skills/site-checkup/scripts/checkup.py scan https://www.example.edu/department/ --max-pages 20 --profile none
```

Look for three things. Findings an editor cannot fix should have moved to the team list.
Nothing an editor can fix should have moved there with them. Every quoted requirement should
read exactly as the organization's page does.

`python3 skills/accessibility-rules/scripts/rules.py standard --profile example` prints the
standard as the skills will describe it.

`python3 tools/measure-accuracy.py --profile example` runs the built-in test site with the
profile applied and shows whether any check stopped finding what it should.

## Page scripts

`page_script` names a JavaScript file in the profile folder. It runs in each page after the
built-in checks and may define `scExtra()`, which returns extra findings in the same shape
the built-in checks use. It runs in a browser with no window, signed in to nothing, on pages
the public can already read. Keep it to reading the page. A script that changes the page or
contacts another server will be refused in review.
