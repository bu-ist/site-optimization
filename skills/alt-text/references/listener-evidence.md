# Alt text as it is heard: what the evidence supports

The writing guide's "Write for the listener" rules, and how much each one rests on. The search
was made on 2026-11-20 and covered W3C and WHATWG standards, peer-reviewed studies with blind and low-vision
participants, WebAIM survey data, tested screen reader matrices, practitioner and government
style guides, and accessibility checkers. Each claim is tagged: `[HIGH]` stated in a standard or tested;
`[MEDIUM]` consistent across guides or derived from a standard; `[LOW]` a policy or a single
source; `[UNVERIFIED]` not checked against a primary source.
The practitioner and government guides were read through a page summarizer, so their wording is
`[MEDIUM]` at best.

## Contents

- [Stated in the standards and confirmed by testing](#stated-in-the-standards-and-confirmed-by-testing)
- [Policy choices](#policy-choices)
- [Not supported by the evidence](#not-supported-by-the-evidence)
- [What no one has measured](#what-no-one-has-measured)
- [Sources](#sources)

## Stated in the standards and confirmed by testing

- An image that is the only content of a link supplies the link's name `[HIGH]`. WCAG 2.2
  1.1.1 and 2.4.4, techniques H30 and F89, and the accessible-name specifications say so. The
  PowerMapper matrix (December 2025) shows NVDA 2025.3, JAWS 2025 and VoiceOver on macOS 15.7
  speak the alt as the link's name, and an empty alt there leaves the link nameless or speaks
  its address, a failure in 180 tested combinations.
- An icon beside text for the same destination takes `alt=""` inside one link `[HIGH]`.
  Technique H2, Understanding 2.4.4, the W3C image tutorials and the HTML Standard agree, and
  so do the GOV.UK Design System, WebAIM and most university guides. The exception is an icon
  that adds information, such as file type or "opens in a new window".
- The accessible name of a link with an image and text is the alt followed by the text
  `[HIGH]`. A local Playwright run gave "Annual report Annual report" for alt "Annual
  report" beside the text "Annual report". Whether a space separates the two is not fixed by
  the specification (Accname issue 225) `[LOW]`.
- Words printed on a linked image stay in its accessible name `[HIGH]`. WCAG 2.5.3 Label in
  Name, whose Understanding page recommends putting the printed words first. Guides split
  between copying the printed text and naming the destination for a linked image of text; this
  rule satisfies both, and extending a terse label follows Canada.ca's style guide and UNC's
  guide `[MEDIUM]`. No guide gives a worked example of the combined case.
- An unlinked image of text carries the same words, and a decorative effect is not
  described `[HIGH]`. W3C Images of Text, technique H37, HTML Standard 4.8.4.4.5.
- Role words are noise `[HIGH]`. The role is announced separately ("graphic", "link"), and
  the W3C tips page, F30/F39, and the HTML Standard's rule that a logo's alt "must not contain
  text like the word 'logo'" say to leave them out. A ban on the phrase "link to" in particular
  rests on tested role announcements and WebAIM's and BOIA's guidance `[MEDIUM]`: no W3C text
  names it.
- Page titles as link alt `[MEDIUM]`. The HTML Standard tells tools that generate markup to
  take the target page's title as the alt for an image that is the sole content of a link.
- Consistency `[HIGH]`. WCAG 3.2.4 asks for the same function to be identified the same
  way, and says alternatives need not be identical.

## Policy choices

- A photo beside a printed name `[LOW]`. WebAIM and Washington Post Build say empty alt;
  Toronto Metropolitan, South Carolina, UC Berkeley ("Headshot of Oski the Bear") and UNC say
  the name; GOV.UK's publishing tool has no alt field and uses a caption. A 2022 W3C WAI-IG
  thread asking the question did not resolve it. No study measures the cost of hearing a name
  twice. When the photo sits in the same link as the printed name, an empty alt reads once and
  matches the W3C pattern for an image beside adjacent text in a link.
- A group label for a row of image links `[LOW]`. Only the W3C Groups tutorial and
  snippet-level sources address it. The label belongs in a heading or a labeled navigation.
- A length flag `[MEDIUM]`. Guides range from 10 to 15 words (Indiana) through about 100,
  125, 140 and 150 characters (Toronto Metropolitan, Canada.ca, UNC, Berkeley). WAVE calls its
  own 100-character alert "rough and somewhat arbitrary". No standard sets a limit.

## Not supported by the evidence

- A hard length cap, and the claim that screen readers stop reading at 125 characters
  `[UNVERIFIED]`; no primary source shows truncation.
- A required "Photo of" or "Image of" prefix. WebAIM's 2008 and 2009 respondents preferred
  "Photo of the White House" (80%), but WebAIM warned against generalizing the result, the
  question was not repeated, and every current standard and most guides say to omit it `[LOW]`.
- The claim that most listeners reach image links through a list of links. WebAIM Survey #11
  (July to August 2026, 1,780 responses): headings first for 67.8%, Find 12.5%, reading
  through 9.7%, links 6.7%, landmarks 3.4%. No edition of the survey asks about links-list use
  `[HIGH for the absence]`, and no tested source shows what NVDA's Elements List, the JAWS list
  of links or the VoiceOver rotor displays for an image link `[UNVERIFIED]`.
- A summary-first structure for photos. The only order finding, type then summary then detail
  with a cue that detail follows, comes from studies of chart alt text.
- `aria-label` as the fix for weak image-link alt: it replaces both the alt and the link text
  (ARIA6, ARIA8) and must start with the visible words (2.5.3).
- Treating an axe or Lighthouse score change as proof of better alt. axe 4.14.0 passed
  `alt="image of IMG_2041.jpg"` in a local run, and Lighthouse 13.6.0 gives `image-redundant-alt`
  and `identical-links-same-purpose` weight 0.
- Alt text drafted by software and published without a person's review. Context improved descriptions in every study
  that tested it (Concadia, Mohanbabu and Pavel 2024 with 12 participants), and the same
  studies and a 2026 diary study of 20 users record verbatim copying, details that are not in
  the image, and wrong answers in 22.2% of cases. Authors who started from automatic alt wrote
  lower-quality alt than those who started blank (Mack et al. 2021).

## What no one has measured

No study tests an alt-writing rule against comprehension or task performance for blind users.
The five studies found (6 to 28 participants each) measure what people say they want or how
they rate descriptions, and show that wanted content depends on the page and the reader's goal.
None covers image links, icons, headshot grids or images of text. Two cheap checks would settle
the largest unknowns: read a test page with an image-only link, an icon-plus-text link and an
empty-alt image link in NVDA's Elements List, JAWS's list of links and the VoiceOver rotor; and
watch screen reader users on a headshot grid, with a heading per person against flat links.

Checkers compare strings or test proximity. axe `image-redundant-alt` fails an image only when
its alt equals the whole text of the nearest link, button or block, and axe does not report an
image link beside a text link to the same address. WAVE `alt_redundant` and IBM
`img_alt_redundant` test proximity or neighboring links. None judges whether alt fits its
context, which is what `alt.py read-through` is for. It prints the order a listener meets and
runs those comparisons. Whether seeing alt in context helps authors write better alt is
untested `[SPECULATIVE]`.

## Sources

- WCAG 2.2: Understanding 1.1.1, 2.4.4, 2.4.9, 2.5.3, 3.2.4; Techniques H2, H30, H37, F30, F39,
  F89, G196, ARIA6, ARIA8: https://www.w3.org/WAI/WCAG22/Understanding/ and
  https://www.w3.org/WAI/WCAG22/Techniques/
- W3C WAI Images tutorial (decision tree, functional images, images of text, groups, tips):
  https://www.w3.org/WAI/tutorials/images/
- HTML Standard 4.8.4.4: https://html.spec.whatwg.org/multipage/images.html#alt
- PowerMapper screen reader tests, link labeling:
  https://www.powermapper.com/tests/screen-readers/labelling/a-img-alt/ and `.../a-img-null-alt/`
- WebAIM Screen Reader User Survey #11: https://webaim.org/projects/screenreadersurvey11/
- Borodin et al., "More than meets the eye: a survey of screen-reader browsing strategies"
  (W4A 2010): https://cs.rochester.edu/hci/pubs/pdfs/browsing-strategies-w4a10.pdf
- Stangl et al., ASSETS 2021: https://doi.org/10.1145/3441852.3471233; Kreiss et al., "Concadia"
  and context-dependent descriptions: https://arxiv.org/abs/2104.08376 and
  https://arxiv.org/abs/2205.10646; Mohanbabu and Pavel, ASSETS 2024:
  https://arxiv.org/abs/2409.03054; Mack et al., ASSETS 2021: https://doi.org/10.1145/3441852.3471207
- axe-core `image-redundant-alt`: https://dequeuniversity.com/rules/axe/ ; Lighthouse default
  config: https://github.com/GoogleChrome/lighthouse/blob/main/core/config/default-config.js
