# What the rules require

Use this when you have been told your site has to be "accessible" or "compliant" by some date
and you want to know what that means for you. Claude answers from published sources, says
where each answer comes from, and says plainly what it does not know.

## What to say

- `What does the law require for our website, and by when?`
- `Did the accessibility deadline move?`
- `Should we buy an accessibility overlay for our site?`

## What happens

1. For a question about dates, Claude reads them from a dated data file that ships with the
   plugin. It does not quote dates from memory, because these dates have already moved once.
2. Claude tells you which rule it means. The file holds two United States rules. One is the
   Justice Department's rule for state and local governments, which includes public schools
   and public universities. The other is the Department of Health and Human Services rule
   for organizations that receive its funding, which reaches many private colleges,
   hospitals and clinics. An organization can fall under both, under one, or under neither.
3. Claude gives each date together with its source: the Federal Register document the date
   was read from, the sentence that states it, and the day the sources were last checked. If
   that check is more than six months old, Claude says so and suggests you open the source
   link before acting on the date.
4. For a question about which standard applies, Claude tells you that both rules name
   [WCAG](../glossary.md) 2.1 Level AA. If the plugin has a
   [profile](../../profiles/README.md) for your organization, Claude uses your site's address
   to find it and shows the organization's own standard, quoted as published. If none
   applies, the checks report against WCAG 2.1 Level AA.
5. Claude says once that it is not your lawyer. Whether a rule applies to your organization,
   and what follows if the site falls short, is a question for your counsel or compliance
   office.

## What you get

An answer in the conversation, with a source for each statement. No files are written.

An answer about a date has this shape. The date itself comes from the data file, so it is not
printed here.

```
Rule:        the Justice Department's rule for state and local governments (28 CFR 35.200)
Applies to:  state and local governments, including public schools and public universities
Standard:    WCAG 2.1 Level AA
Comply by:   the date for your size of government, and the date it replaced
Source:      the Federal Register document, its link, and the sentence that states the date
Checked:     the day the sources were last read
```

An answer about an organization's own standard quotes that standard. Boston University's
profile ships with the plugin as the worked example. These lines are from its output, with
the lines between them left out. Nothing else was changed.

```
Boston University Minimum Web Accessibility Standards (MWAS)
  Published at: https://www.bu.edu/mwas/
  Built on: WCAG 2.0 Level AA

Checkpoints:
  1. Text Alternatives
  2. Multimedia Captions and Transcripts

What the organization says, in its own words:
  MWAS 7, HTML Tables: "Identify row and column headers with the th tag."
  MWAS 11, Navigation and Wayfinding: "Do not use "click here" or "here" for link text."
```

## What to do next

The useful step after any of these answers is to work on the pages. Run
[Checking a whole site](site-checkup.md) and fix what it ranks first. Then do the manual
check in [Checking one page or a draft](page-check.md) on the pages people use most.

[What the checks cannot tell you](../what-the-checks-cannot-tell.md) explains what a clean
report means, and [the evidence notes](../evidence.md) link to the positions on overlays.

## Common questions

### Is my site compliant?

No tool can answer that, and neither can Claude. Automated checks find some of the problems.
Conformance to WCAG is a claim about every page and every criterion, and it takes people to
establish. Claude tells you what was checked and what was not.

### Will an overlay make our site compliant? We already have one

No. An [overlay](../glossary.md) does not make a site conform to WCAG, and it does not
replace fixing the pages. Claude gives you the sources: the positions of the two largest
organizations of blind people in the United States, research with blind and low-vision
users, and the Federal Trade Commission's order against a vendor that claimed its product
made sites compliant. If your site already has one, overlays are not illegal and keeping it
is your organization's decision. The work that helps visitors is fixing the pages.

### The date moved. Does that give us more time?

The date by which the technical standard must be met changed. The older duties did not. The
Americans with Disabilities Act and Section 504 required equal access before these rules
set a technical standard, and still do. A person who cannot use a page today can ask for it
to be fixed today. The agencies have said they may look at the requirements again, so the
dates can change.

### We are a private company, or we are not in the United States

The data file covers the two United States rules above and nothing else. Other laws exist,
and Claude does not guess at them. Many countries' rules are built on WCAG at level AA, so
the checks are still useful.

[Back to the overview](../../README.md)
