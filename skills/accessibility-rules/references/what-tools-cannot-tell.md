# What an automated check cannot tell

Every report this plugin writes says that automated checks find only part of the picture.
This page is the longer version, for when someone asks "the checker shows zero errors, so
are we done?"

## How much a tool finds

Estimates differ because they count different things.

- Deque, which maintains axe-core (the rule set this plugin uses), studied its own audits of
  more than 13,000 pages and reported that automated tests found about 57 percent of the
  issues its auditors recorded, counted by number of issues. That figure comes from the
  vendor of the tool and from its own customers' first audits.
  https://www.deque.com/blog/automated-testing-study-identifies-57-percent-of-digital-accessibility-issues/
- The United Kingdom's Government Digital Service built a page full of known failures, ran
  ten automated tools against it, and concluded that tools catch only some problems and have
  to be combined with manual checks.
  https://accessibility.blog.gov.uk/2017/02/24/what-we-found-when-we-tested-tools-on-the-worlds-least-accessible-webpage/

"Roughly half" is a fair way to say it. "A tool found nothing" never means "there is
nothing."

## What a machine can see and what it cannot

| A tool can see | A tool cannot see |
|---|---|
| An image has no alternative text | Whether the alternative text that is there is right, or names the person in the photograph |
| A video is on the page | Whether it has captions, and whether anyone corrected the automatic ones |
| Headings skip a level | Whether the headings describe the page, or whether bold text is standing in for a heading |
| A link has no text | Whether the link text makes sense when read on its own |
| A form field has no label | Whether the error messages help someone fix a mistake |
| Text contrast is too low | Whether the page still works at 400 percent zoom or with a larger text size |
| A button has no name | Whether every control can be reached and used with a keyboard, and whether you can see where you are |
| A PDF has no tags | Whether the tags put the content in the right reading order |

The right-hand column is where people get stuck most. It takes a person about ten minutes a
page to check, and the page-check skill walks through it: keyboard, zoom, headings, links,
captions and forms.

## Why "compliant" is not a result a tool gives

Conformance to WCAG is a claim that every page meets every criterion at the chosen level.
Many criteria need human judgment. An automated pass is evidence about the criteria a
machine can test on the pages it loaded, and nothing more.

So the honest sentences are:

- "The check found no problems of the kinds a tool can detect on the 40 pages it read."
- "These twelve things need fixing, and these six need a person to look."

And the sentences never to use:

- "Your site is accessible."
- "Your site is ADA compliant."
- "Your site passes WCAG."

People have been sold products on the promise of compliance in one step. The National
Federation of the Blind's Resolution 2021-04 condemns that claim, and the Federal Trade
Commission has acted against a vendor that made it. See `overlays.md`.

## What does establish that a site works

- The automated findings are fixed.
- Someone has done the manual checks on the pages people use most.
- People who use assistive technology have tried the main tasks, or at least a way to
  report a problem is published on the site and someone answers it.
- New content is checked before it is published, so the site does not slide back.

None of these is a certificate. Together they are what a careful organization does.
