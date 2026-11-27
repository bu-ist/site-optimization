"""Every finding the checks can report, in words a site editor can act on.

Each entry: category, title, wcag (the success criterion, or "" when it is good practice and
not a WCAG A/AA failure), why (who it affects and how), fix (what to do, naming the editor
control where there is one), harm, and optionally ask (the question a person has to answer,
for findings a tool cannot decide).

harm ranks what the finding does to a visitor, and orders the report:
  1  stops some people from getting the content or finishing a task
  2  makes the page hard to use or easy to misread
  3  friction, or a habit worth changing

The ranking follows what screen reader users report as most troublesome (WebAIM Screen Reader
User Survey #10: unlabeled or confusing links and buttons, images without alternative text,
missing headings, keyboard problems) and what blocks a task outright (forms, PDFs, captions).
See docs/evidence.md.

An organization profile can replace any field of any entry and add its own standard's
checkpoint and wording (profiles/README.md).
"""

A11Y, CONTENT, POLICY, READING = "Accessibility", "Content", "Policy", "Easier reading"

CATALOG = {
    # ---- found by axe-core
    "image-alt": dict(
        category=A11Y, title="Images with no alternative text", wcag="1.1.1", harm=1,
        why="A screen reader announces the file name or skips the image, so whatever the image says is lost.",
        fix="Select the image in the editor and fill in Alternative Text with what the image tells a sighted "
            "reader. If it is only decoration, leave the field empty so screen readers skip it."),
    "link-name": dict(
        category=A11Y, title="Links with no text", wcag="2.4.4", harm=1,
        why="The link is announced as just \"link\", and keyboard users land on something they cannot identify.",
        fix="Give the link words that say where it goes. If it wraps an image, give the image alternative text "
            "that names the destination. Delete links left empty by accident."),
    "button-name": dict(
        category=A11Y, title="Buttons with no name", wcag="4.1.2", harm=1,
        why="Screen reader and voice-control users cannot tell what the button does or ask for it by name.",
        fix="Give the button visible text, or a label if it shows only an icon."),
    "label": dict(
        category=A11Y, title="Form fields with no label", wcag="4.1.2", harm=1,
        why="A screen reader user hears \"edit text\" with no idea what to type.",
        fix="In the form builder, give every field a label. Placeholder text inside the field is not a label."),
    "empty-heading": dict(
        category=A11Y, title="Empty headings", wcag="1.3.1", harm=2,
        why="People who move through a page by its headings stop on a heading that says nothing.",
        fix="Delete the empty heading. To add space, use the block's spacing settings or a Spacer block."),
    "heading-order": dict(
        category=A11Y, title="Skipped heading levels", wcag="", harm=2,
        why="Most screen reader users find their way by headings. A skipped level makes a section look like "
            "it belongs to something that is not there.",
        fix="Use heading levels in order: the page title is Heading 1, sections are Heading 2, parts of a "
            "section are Heading 3. Pick the level for the outline, not for its size."),
    "page-has-heading-one": dict(
        category=A11Y, title="Pages with no main heading", wcag="", harm=2,
        why="The first-level heading tells people what page they are on.",
        fix="Show the page title, or make the page's first heading a Heading 1."),
    "color-contrast": dict(
        category=A11Y, title="Text that is hard to read against its background", wcag="1.4.3", harm=2,
        why="Pale text on a pale background is hard or impossible to read for people with low vision, and for "
            "anyone on a phone outdoors.",
        fix="Use the theme's own text and background colors. If you set a color yourself, darken the text or "
            "lighten the background until a contrast checker reports at least 4.5 to 1 (3 to 1 for large text)."),
    "link-in-text-block": dict(
        category=A11Y, title="Links that only color tells apart from the text", wcag="1.4.1", harm=2,
        why="People who cannot tell the two colors apart cannot find the link.",
        fix="Keep links in body text underlined."),
    "frame-title": dict(
        category=A11Y, title="Embedded content with no title", wcag="4.1.2", harm=2,
        why="A screen reader announces \"frame\" and nothing else, so people cannot tell whether to go in.",
        fix="Add a title to the embed that says what it is, for example \"Video: Welcome from the Dean\"."),
    "meta-refresh": dict(
        category=A11Y, title="Pages that reload or redirect on a timer", wcag="2.2.1", harm=1,
        why="The page changes before people have had time to read it.",
        fix="Remove the timed refresh. Ask your web team for a proper redirect."),
    "html-has-lang": dict(
        category=A11Y, title="Page language not set", wcag="3.1.1", harm=2,
        why="A screen reader may read the page in the wrong language's pronunciation.",
        fix="This is set by the theme. Pass it to your web team."),
    "image-redundant-alt": dict(
        category=A11Y, title="Alternative text that repeats the words next to it", wcag="", harm=3,
        why="A screen reader says the same words twice.",
        fix="Shorten the alternative text, or leave it empty when the caption or link text already says it."),
    "aria": dict(
        category=A11Y, title="ARIA attributes that are wrong", wcag="4.1.2", harm=2,
        why="Wrong ARIA tells a screen reader an element is something it is not.",
        fix="Remove ARIA attributes that came in with pasted content. No ARIA is better than wrong ARIA."),
    "table": dict(
        category=A11Y, title="Table headers set up wrongly", wcag="1.3.1", harm=2,
        why="A screen reader cannot tell which header a cell belongs to.",
        fix="In the Table block's settings turn on Header section, and keep one header row."),
    "list": dict(
        category=A11Y, title="Lists with broken markup", wcag="1.3.1", harm=2,
        why="A screen reader miscounts or misreads the list.",
        fix="Rebuild the list with the editor's List block instead of pasted markup."),
    "duplicate-id": dict(
        category=A11Y, title="Two elements with the same ID", wcag="4.1.2", harm=2,
        why="A label or description can attach to the wrong element.",
        fix="Give each HTML Anchor on the page a different name."),
    "target-size": dict(
        category=A11Y, title="Links or buttons too small or too close to tap", wcag="2.5.8", harm=2,
        why="Small targets close together are hard to hit for people with tremor or limited dexterity, and "
            "for anyone on a phone.",
        fix="Give small links more room: put them on separate lines or in a list, or use buttons."),
    "axe-other": dict(
        category=A11Y, title="Other automated accessibility errors", wcag="", harm=2,
        why="Assistive technology cannot read the element correctly.",
        fix="See the detail for each element."),
    # ---- found by page-checks.js
    "link-generic": dict(
        category=A11Y, title="Link text that does not say where the link goes", wcag="", harm=2,
        why="Many screen reader users pull up a list of the page's links. In that list \"click here\" and "
            "\"read more\" say nothing, and sighted readers who scan for links get no help either.",
        fix="Rewrite the link so its words name the destination: \"Apply for housing\" rather than \"click here\"."),
    "link-url": dict(
        category=A11Y, title="Web addresses used as link text", wcag="", harm=3,
        why="A screen reader reads the whole address aloud, character by character in places, and nobody can "
            "tell from it what the page is.",
        fix="Select the link and replace the address with words that name the page it opens."),
    "link-new-tab": dict(
        category=A11Y, title="Links that open a new tab without saying so", wcag="", harm=3,
        why="The Back button stops working with no warning. People using screen magnification or a screen "
            "reader may not notice that a new tab opened and cannot find their way back.",
        fix="Edit the link and turn off \"Open in new tab\" unless there is a reason to keep it, such as a form "
            "the reader would lose. Where you keep it, add \"(opens in a new tab)\" to the link text."),
    "fake-heading": dict(
        category=A11Y, title="Bold lines that may be standing in for headings", wcag="1.3.1", harm=2,
        ask="Is this bold line the title of the section under it?",
        why="A bold line looks like a heading but is not one, so people who move through a page by its headings "
            "never find the section.",
        fix="Change the paragraph to a heading: select the block, choose Heading, and pick the level that fits "
            "the outline."),
    "headings-many": dict(
        category=A11Y, title="More headings than the page has sections", wcag="", harm=3,
        ask="Does each of these headings start a section a reader might want to jump to?",
        why="Headings are how many screen reader users skim a page. When nearly every line is a heading, the "
            "list of headings is as long as the page and no longer helps.",
        fix="Keep headings for the start of sections and set the rest as ordinary paragraphs. Use bold for "
            "emphasis inside a paragraph."),
    "unlinked-instruction": dict(
        category=A11Y, title="Directions to a page that do not link to it", wcag="", harm=3,
        ask="Could this sentence link to the page it names?",
        why="Telling people to go somewhere without a link leaves them to search for it, which is slowest for "
            "people who navigate by keyboard or screen reader.",
        fix="Make the name of the page a link to it."),
    "on-request": dict(
        category=A11Y, title="An accessible version offered only on request", wcag="", harm=2,
        ask="Can the accessible version be published here, so nobody has to ask for it?",
        why="Having to ask, and wait, for what everyone else can read immediately is a separate and slower route.",
        fix="Publish the accessible version beside the original, or put the content on the page itself. If a "
            "request route has to stay, name the person to contact and say how long it takes."),
    "motion-background": dict(
        category=A11Y, title="Background video that plays by itself", wcag="2.2.2", harm=2,
        ask="Is there a visible button that pauses this video, and can a keyboard reach it?",
        why="Movement that cannot be stopped pulls attention from the text beside it, and makes some people "
            "dizzy or unwell.",
        fix="Add a pause control, or replace the video with a still image."),
    "motion-parallax": dict(
        category=A11Y, title="Backgrounds fixed in place while the page scrolls", wcag="", harm=3,
        why="Text sliding over a background that stays still can cause dizziness and nausea for people with "
            "vestibular conditions.",
        fix="Select the Cover block and turn off \"Fixed background\"."),
    "overlay": dict(
        category=POLICY, title="An accessibility overlay is loaded on this site", wcag="", harm=2,
        why="An overlay is a script that claims to make a site accessible in the visitor's browser. It does not "
            "repair the page, and blind people's organizations report that overlays get in the way of their own "
            "assistive technology and have asked sites not to rely on them.",
        fix="This is a decision for whoever owns the site. The skill accessibility-rules has the sources to "
            "pass on."),
    "text-for-ai": dict(
        category=POLICY, title="Text written as an instruction to an AI assistant", wcag="", harm=1,
        why="The page holds text addressed to AI tools and not to visitors. This check did not act on it. If "
            "nobody who edits the site wrote it, something may have been added to the page without their "
            "knowledge.",
        fix="", ask="Did someone who edits this site write this text? If not, pass it to whoever maintains the "
                    "site."),
    # ---- easier reading: what readers with dyslexia and cognitive disabilities ask for. None of
    # these is a WCAG failure and none is ever reported as one.
    "read-long-paragraph": dict(
        category=READING, title="Very long paragraphs", wcag="", harm=3,
        why="A wall of text is hard to keep your place in, on a phone and for readers with dyslexia.",
        fix="Break it where the subject changes. A paragraph of three to five sentences is easier to follow."),
    "read-long-sentence": dict(
        category=READING, title="Many long sentences", wcag="", harm=3,
        why="A sentence of more than about 25 words asks the reader to hold a lot in mind before reaching the point.",
        fix="Split long sentences at \"and\", \"which\" or a semicolon. Put the main point first."),
    "read-justified": dict(
        category=READING, title="Justified text", wcag="", harm=3,
        why="Stretching each line to both margins leaves uneven gaps between words, which many readers with "
            "dyslexia find hard to track.",
        fix="Select the paragraphs and set the alignment to left."),
    "read-centered": dict(
        category=READING, title="Long passages of centered text", wcag="", harm=3,
        why="Each line starts in a different place, so the eye has to hunt for the start of the next one. It "
            "is worse at high zoom.",
        fix="Center headings and short captions only. Set body text to left alignment."),
    "read-capitals": dict(
        category=READING, title="Long passages in capital letters", wcag="", harm=3,
        why="Words in capitals lose their shape and are slower to read, and some screen readers spell them out.",
        fix="Retype it in sentence case. Use bold for the few words that need emphasis."),
    "read-italics": dict(
        category=READING, title="Long passages in italics", wcag="", harm=3,
        why="Slanted letters are harder to tell apart, for readers with dyslexia and low vision especially.",
        fix="Keep italics for a title or a few words. Set the passage in ordinary type."),
    "link-doc-type": dict(
        category=A11Y, title="Links to files that do not say they are files", wcag="", harm=3,
        why="People expect a web page and get a download, which matters on a phone or with a screen reader.",
        fix="Add the file type to the link text, for example \"2026 Handbook (PDF)\"."),
    "link-title-redundant": dict(
        category=A11Y, title="Link titles that repeat the link text", wcag="", harm=3,
        why="Some screen readers read the same words twice.",
        fix="Remove the link's title attribute. The visible text is enough."),
    "alt-long": dict(
        category=A11Y, title="Very long alternative text", wcag="", harm=3,
        why="A screen reader reads alternative text in one go, with no way to pause or skim.",
        fix="Keep alternative text to a sentence or two. Put a longer description in the page text, near the "
            "image, where everyone can read it."),
    "alt-filename": dict(
        category=A11Y, title="Alternative text that is a file name", wcag="1.1.1", harm=1,
        why="\"IMG_2041.jpg\" tells a screen reader user nothing about the image.",
        fix="Replace it with what the image shows or does."),
    "alt-image-of": dict(
        category=A11Y, title="Alternative text that starts with \"image of\"", wcag="", harm=3,
        why="A screen reader already says \"image\" before reading the text.",
        fix="Drop \"image of\" and start with what matters."),
    "alt-empty-informational": dict(
        category=A11Y, title="Images marked as decoration that may carry information", wcag="1.1.1", harm=1,
        ask="Does this image tell the reader something (who a person is, whose logo it is)?",
        why="An image with empty alternative text is skipped by screen readers.",
        fix="If it does, add alternative text, for example \"Headshot of First Last\". If the name is right "
            "beside it, leaving it empty is fine."),
    "heading-h1-in-content": dict(
        category=A11Y, title="More than one main heading on the page", wcag="", harm=2,
        why="The theme already makes the page title the Heading 1. A second one splits the outline in two.",
        fix="Start the headings in your content at Heading 2."),
    "heading-text-block": dict(
        category=A11Y, title="Whole sentences or paragraphs set as headings", wcag="1.3.1", harm=2,
        why="People who navigate by headings hear a paragraph read out as a heading, and the real outline "
            "is buried.",
        fix="Change it to a Paragraph. Use bold if it needs emphasis."),
    "table-layout": dict(
        category=A11Y, title="Tables used to lay out the page", wcag="1.3.1", harm=2,
        why="A screen reader announces rows and columns that mean nothing, and the layout breaks on a phone.",
        fix="Use the Columns block or a list instead of a table."),
    "table-no-headers": dict(
        category=A11Y, title="Data tables with no header cells", wcag="1.3.1", harm=2,
        why="Without headers, a screen reader reads a grid of values with nothing to say what each one is.",
        fix="In the Table block's settings turn on Header section so the first row becomes headers."),
    "table-pairs": dict(
        category=A11Y, title="Two-column tables that may be lists of pairs", wcag="1.3.1", harm=2,
        ask="Is this a grid with a heading for each column, or a list of pairs such as a term and its "
            "explanation, or a question and its answer?",
        why="A screen reader announces a table as rows and columns and reads each cell with its column "
            "heading. A list of pairs has no column headings to read, so the listener hears a grid that "
            "means nothing.",
        fix="If it is a grid, turn on Header section in the Table block's settings and name each column. If "
            "it is a list of pairs, take it out of the table: give each term a heading with a paragraph "
            "under it, or use a list with each term in bold."),
    "table-no-caption": dict(
        category=A11Y, title="Tables with no caption", wcag="", harm=3,
        why="On a page with several tables, a screen reader user moving from one to the next hears only "
            "\"table\" each time, with nothing to say which is which.",
        fix="Select the Table block and add a caption that says what the table shows."),
    "th-no-scope": dict(
        category=A11Y, title="Tables whose headings do not say whether they are for a row or a column",
        wcag="", harm=3,
        why="When a table has headings across the top and down the side, some screen readers cannot tell "
            "which heading goes with a cell unless each heading says which way it points.",
        fix="Edit the table as HTML. Add scope=\"col\" to each heading cell in the top row and scope=\"row\" "
            "to each heading cell that starts a row. If HTML is unfamiliar, pass this to whoever maintains "
            "the site."),
    "color-only-instruction": dict(
        category=A11Y, title="Instructions that point to something by its color", wcag="1.4.1", harm=2,
        ask="Would someone who cannot see the color know which thing this sentence means?",
        why="\"Click the green button\" tells a screen reader user nothing, and tells little to someone who "
            "is color blind.",
        fix="Name the thing by its words as well: \"select the green Apply button\" works for everyone."),
    "long-unbroken-text": dict(
        category=A11Y, title="Long unbroken text that may not fit a phone screen", wcag="1.4.10", harm=2,
        ask="In the preview, with the window as narrow as a phone, does this line make the page scroll sideways?",
        why="A string with no spaces cannot wrap. On a phone, or zoomed in, it pushes the page wider than "
            "the screen and everything needs scrolling in two directions.",
        fix="Shorten it, or put it in a Code or Preformatted block, which scrolls by itself without moving "
            "the page."),
    "underline-emphasis": dict(
        category=A11Y, title="Underlined text that is not a link", wcag="", harm=3,
        why="On the web, underlined text looks like a link. People click it and nothing happens.",
        fix="Use bold or italic for emphasis."),
    "fake-list": dict(
        category=A11Y, title="Lists typed with dashes or numbers instead of list formatting", wcag="1.3.1", harm=2,
        why="A screen reader does not say it is a list or how many items there are, and the lines do not "
            "indent properly on a phone.",
        fix="Select the lines and choose the List block (bulleted or numbered)."),
    "blockquote-style": dict(
        category=A11Y, title="Quote blocks used for something that is not a quotation", wcag="", harm=3,
        ask="Is this a quotation from a person or a source?",
        why="A screen reader announces a block quote, so listeners expect someone else's words.",
        fix="If it is not a quotation, use a Paragraph or Group block and style that instead."),
    "aria-in-content": dict(
        category=A11Y, title="ARIA attributes in the page content", wcag="", harm=2,
        ask="Was this markup written on purpose, by someone who tested it with a screen reader?",
        why="ARIA changes what a screen reader announces. Copied in with pasted content, it usually makes "
            "the page worse.",
        fix="If nobody chose it, remove the role and aria- attributes (edit the block as HTML)."),
    "media-autoplay": dict(
        category=A11Y, title="Video or audio that starts by itself", wcag="1.4.2", harm=1,
        why="Sound that starts on its own talks over a screen reader, and motion that starts on its own can "
            "make people with vestibular conditions ill.",
        fix="Turn off autoplay in the video or audio block's settings."),
    "media-captions": dict(
        category=A11Y, title="Videos and audio to check for captions or a transcript", wcag="1.2.2", harm=1,
        ask="Has a person read and corrected the captions, and is there a transcript?",
        why="Deaf and hard-of-hearing people rely on captions. Automatic captions are a first draft: they get "
            "names, numbers and technical words wrong and leave out punctuation and who is speaking. A "
            "transcript serves people who cannot follow video at all, including Deafblind readers using braille.",
        fix="Play it with captions on. In the video service, correct names and terms, add punctuation, label "
            "who is speaking and note sounds that matter. Publish a transcript on the page that also says "
            "what is shown on screen."),
    "motion-gif": dict(
        category=A11Y, title="Animated images to check", wcag="2.2.2", harm=2,
        ask="Does this image move, and does the movement go on for more than five seconds?",
        why="Movement that will not stop pulls attention away from the text for people with attention or "
            "reading disabilities, and can trigger dizziness.",
        fix="If it does, replace it with a still image or a video that has a pause button."),
    "motion-carousel": dict(
        category=A11Y, title="Slideshows and carousels to check", wcag="2.2.2", harm=2,
        ask="Does this advance by itself, and if so is there a visible pause button a keyboard can reach?",
        why="Slides that change on a timer take content away before slower readers and screen reader users "
            "reach it.",
        fix="Turn off auto-advance in the slideshow's settings, or make sure it has a pause control."),
    "target-nav": dict(
        category=A11Y, title="Navigation buttons that are too small", wcag="", harm=2,
        why="Small targets are hard to tap.", fix="This comes from the theme. Pass it to your web team."),
    "mobile-overflow": dict(
        category=A11Y, title="Pages that scroll sideways on a phone", wcag="1.4.10", harm=2,
        why="On a small phone, or on a desktop zoomed to 400 percent as many people with low vision use it, "
            "content wider than the screen is cut off or needs scrolling in two directions.",
        fix="Remove fixed widths from the element named here: a wide table, or an image or embed with a set width."),
    "pdf-untagged": dict(
        category=A11Y, title="PDFs with no tags", wcag="1.3.1", harm=1,
        why="Without tags a screen reader gets no headings, lists or reading order, and often no text at all.",
        fix="Ask first whether this could be a web page: that is nearly always easier to read and to keep "
            "accessible. If it must stay a PDF, export it again from Word or Google Docs with tags turned "
            "on, or tag it in Acrobat, then replace the file."),
    "pdf-no-title": dict(
        category=A11Y, title="PDFs with no document title", wcag="2.4.2", harm=3,
        why="A screen reader announces the file name instead of what the document is.",
        fix="Set the title in the document's properties before exporting, then replace the file."),
    # ---- content that is not finished
    "placeholder": dict(
        category=CONTENT, title="Placeholder or unfinished content", wcag="", harm=2,
        why="Visitors and search engines find unfinished pages.",
        fix="Replace it with the final content, or set the page to Draft and take it out of the menus until "
            "it is ready."),
    "blank-page": dict(
        category=CONTENT, title="Blank pages", wcag="", harm=2,
        why="Visitors and search engines find empty pages.",
        fix="Add the content, or set the page to Draft and take it out of the menus."),
    "page-title-old": dict(
        category=CONTENT, title="Pages that look like old, test or sample pages", wcag="", harm=3,
        ask="Should this page be public?",
        why="Taking a page out of the menu does not stop visitors or search engines finding it.",
        fix="If not, set it to Draft or Private."),
    "inline-style": dict(
        category=CONTENT, title="Colors or fonts set by hand in the content", wcag="", harm=3,
        why="Hand-set colors and fonts override the theme's tested ones, and are a common cause of "
            "low-contrast text.",
        fix="Select the text and choose Clear formatting, then let the theme style it."),
    "pasted-word": dict(
        category=CONTENT, title="Formatting pasted in from Word", wcag="", harm=3,
        why="Word's hidden formatting breaks the theme's styles and often its headings and lists.",
        fix="Paste as plain text (Ctrl+Shift+V, or Cmd+Shift+V on a Mac), then reapply headings and lists "
            "in the editor."),
    # ---- only when a profile asks for it
    "a11y-contact": dict(
        category=POLICY, title="No way to report an accessibility barrier", wcag="", harm=2,
        why="Someone who cannot use part of the site has nobody to tell.",
        fix="Add a line to the footer or contact page that says who to contact about a barrier, with an "
            "email address or phone number."),
}

# axe rules reported under one catalog entry.
AXE_GROUP = {
    "input-image-alt": "image-alt", "area-alt": "image-alt", "object-alt": "image-alt", "role-img-alt": "image-alt",
    "svg-img-alt": "image-alt", "input-button-name": "button-name", "select-name": "label",
    "form-field-multiple-labels": "label", "td-headers-attr": "table", "th-has-data-cells": "table",
    "td-has-header": "table", "table-duplicate-name": "table", "listitem": "list", "definition-list": "list",
    "dlitem": "list", "duplicate-id-aria": "duplicate-id", "duplicate-id-active": "duplicate-id",
    "html-lang-valid": "html-has-lang", "valid-lang": "html-has-lang",
}

# axe rules about page structure a theme renders (landmarks, regions, skip link, page title). An
# editor cannot change them, so they go to the web team once, never page by page to the editor.
THEME_RULES = {"region", "landmark-unique", "landmark-one-main", "landmark-no-duplicate-banner",
               "landmark-no-duplicate-contentinfo", "landmark-no-duplicate-main", "landmark-complementary-is-top-level",
               "landmark-banner-is-top-level", "landmark-contentinfo-is-top-level", "landmark-main-is-top-level",
               "bypass", "skip-link", "html-has-lang", "document-title", "meta-viewport",
               "scrollable-region-focusable", "aria-allowed-role"}

# Markup that well-known WordPress plugins write and an editor cannot change. Each: axe rule or
# check (a regular expression), a pattern in the element's HTML, who owns it, and a note.
KNOWN_ISSUES = [
    {"rules": "empty-heading", "match": "recaptcha", "owner": "Gravity Forms (plugin)",
     "note": "An empty heading written by Gravity Forms' reCAPTCHA field. It cannot be changed from the page."},
]

# Link text an organization's own standard forbids outright. Empty here: WCAG 2.1 AA lets a
# link's purpose come from its context, so "click here" is poor practice everywhere but a
# failure only where a profile says so (profile key: required_link_text).
REQUIRED_LINK_TEXT = set()


def merged(profile):
    """The catalog with a profile's overrides applied: {check: entry dict}."""
    out = {k: dict(v) for k, v in CATALOG.items()}
    for check, over in ((profile or {}).get("checks") or {}).items():
        out.setdefault(check, dict(category=A11Y, title=check, wcag="", harm=2, why="", fix="")).update(over)
    return out


def axe_check_id(rule, catalog=CATALOG):
    if rule in catalog:
        return rule
    if rule in AXE_GROUP:
        return AXE_GROUP[rule]
    if rule.startswith("aria-"):
        return "aria"
    return "axe-other"
