# Organization profiles

Many organizations have their own web standard on top of WCAG: a list of checkpoints, rules
about unfinished pages, a required accessibility contact. A profile adds those to the
checkup as data. Nothing in a profile is code the checkup runs, apart from an optional page
script the profile's author supplies.

Profiles live in the plugin's `profiles/` folder, one folder each. `profiles/README.md`
explains how to write one.

## What a profile changes

- The rule named beside each finding. With a profile the report says, for example, the
  organization's checkpoint number as well as the WCAG criterion, and can quote the
  organization's own sentence under "What the standard says".
- Which findings count as required. An organization may require things WCAG leaves to
  judgment, such as never using "click here".
- Fix wording, where the organization has its own tool or contact for something.
- Where things are on its pages. An organization's theme has its own banner, listing and
  profile markup, and the profile tells the checkup which parts an editor can change.
- Known theme and plugin problems, so they go to the web team once and are not handed to
  every editor.
- Links to the organization's own guidance, listed at the end of the report.
- The name of the team that looks after the theme.

## How a profile is chosen

A profile lists the addresses it applies to. When the site's address matches, the profile is
used and the first lines of the run say so. To choose one yourself, pass `--profile NAME`. To
use none, pass `--profile none`. Several `--profile` options layer in the order given, so a
team can keep private additions in its own file and pass it after the public one:

```
python3 "${CLAUDE_SKILL_DIR}/scripts/checkup.py" scan https://www.example.edu/department/ --profile example --profile /path/to/team-additions.json
```

## What to tell the person

If a profile was used, say which one, in passing: "I checked this against your
organization's web standard as well as WCAG." If the person's organization has a standard
and no profile exists for it, the checkup still reports against WCAG 2.1 AA, which is what
most organizations' standards are built on.
