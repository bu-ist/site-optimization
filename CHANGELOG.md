# Changelog

## 0.1.0 (2026-12-08)

First version.

- `site-checkup`: reads every public page of a site and writes a ranked report, a workbook
  and a findings file. Findings are ordered by harm to visitors and by how many pages they
  are on, split into what an editor can fix, questions for a person, and problems for the
  web team.
- `page-check`: one page or a draft, with a guided manual check.
- `alt-text`: finds images with missing or weak alternative text, drafts text for a person
  to review one image at a time, and writes a fix list.
- `broken-links`: checks every link, asks twice before calling one broken, and says where
  each one is.
- `page-speed`: measures a page as a phone on a slow connection would load it and lists
  what an editor can change.
- `pdf-check`: checks whether a PDF can be read with a screen reader and which route fixes
  it, starting with whether it should be a web page.
- `accessibility-rules`: what the United States web accessibility rules require and by
  when, from a dated data file with sources.
- Organization profiles, with Boston University's as the worked example.

No check in this version changes a website. Every skill reports and lists, and a person
makes the changes. A developer reference in the alt-text skill covers writing approved text
with WP-CLI.
