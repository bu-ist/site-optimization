# Which standard

## WCAG in plain words

The Web Content Accessibility Guidelines (WCAG) are published by the World Wide Web
Consortium (W3C). They are a list of testable statements called success criteria, such as
"images have a text alternative" and "text has enough contrast with its background."

Each criterion has a level:

- **A**: the basics. Without these some people cannot use the page at all.
- **AA**: what laws and policies usually ask for. It includes everything in A.
- **AAA**: stricter still. No rule in this plugin's data file asks for it across a whole
  site, and W3C itself does not recommend requiring it everywhere.

There are three versions in use. Each one keeps the earlier criteria and adds to them.

| Version | What it added | Who names it |
|---|---|---|
| 2.0 | The original set | Older organization policies. Some still cite it. |
| 2.1 | Phones and tablets, low vision, zoom and reflow | Both United States rules in this plugin's data file |
| 2.2 | Nine more criteria, among them focus that stays visible, larger touch targets, an alternative to dragging, help in a consistent place, not asking for the same information twice, and sign-in without a memory test | Some organizations' own policies. Not the rules in the data file. |

W3C's summary of what version 2.2 added: https://www.w3.org/WAI/standards-guidelines/wcag/new-in-22/

A page that meets 2.2 AA also meets 2.1 AA, with one technical footnote: version 2.2 dropped
a criterion about HTML parsing that W3C now treats as obsolete.

## What this plugin checks against

WCAG 2.1 Level AA. A finding is marked required when it fails a 2.0 or 2.1 criterion at
level A or AA, or a rule the organization's profile marks as required. Findings from WCAG
2.2 and from general good practice are reported separately and never called failures of the
rules.

If the person's organization cites WCAG 2.0 AA, meeting 2.1 AA covers it.

## Exceptions in the Title II rule

The Justice Department's rule lists five limited exceptions (28 CFR 35.201):

- archived web content, under several conditions that must all be met;
- conventional electronic documents such as PDFs and word processing files posted before the
  compliance date, unless they are still used to apply for or take part in a service;
- content posted by a third party, unless it is posted under a contract or similar
  arrangement with the organization;
- individualized documents about a specific person or account that are password protected;
- social media posts made before the compliance date.

The Justice Department's fact sheet explains each one:
https://www.ada.gov/resources/2024-03-08-web-rule/

Tell the person these are narrow. Labeling a page "archive" does not make it archived
content, and a PDF that people still need in order to apply for something is not covered.
Whether an exception fits a particular page is a question for the organization's counsel.
An exception also does not remove the older duty: if someone asks for the content in a form
they can use, the organization still has to provide it.

This list was read from the Justice Department's published materials for the 2024 rule. The
2026 change in the data file moved the dates. If the person will rely on an exception, they
should read the current regulation text.

## Other things people ask

**"Does this cover PDFs and documents?"** Yes. The rules cover web content, and documents
posted on the site are web content. See the pdf-check skill; the first question it asks is
whether the document should be a web page instead.

**"Does it cover videos?"** Yes. WCAG 2.1 AA asks for captions on video with sound, and
audio description where the pictures carry information the soundtrack does not.

**"Does it cover things we embed from other companies?"** Generally yes, when the
organization chose to put it on the page. The third-party exception is about content other
people post, such as public comments, not about tools the organization picked.

**"We are a private company. Does any of this apply?"** The two rules in the data file are
about governments and about organizations that receive money from the Department of Health
and Human Services. Other laws apply to businesses, and this plugin does not track them. Say
so and suggest they ask counsel.

**"We are not in the United States."** The data file holds United States rules only. Many
countries have their own, most of them built on WCAG at level AA, so the checks are still
useful. Do not state another country's requirements or dates from memory.
