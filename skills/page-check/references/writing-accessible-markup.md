# Writing accessible markup

Rules for the HTML you write or rewrite for the person: a table, a list, an accordion, a
block of pasted content cleaned up. The target is WCAG 2.1 at levels A and AA.

Two things come before any markup.

Prefer a block to HTML. The person maintains this page after you are gone. A Table block, a
List block or a Details block can be edited with the mouse; a Custom HTML block cannot. Write
raw HTML only when no block does the job, and say that it will need editing as HTML.

Markup you wrote is not accessible because you followed these rules. Run `draft` on it, tell
the person what the check found, and tell them it still needs a try with the keyboard once it
is on the page. Say that every time.

When you are asked to match the pattern of an existing page, check the pattern before copying
it. A convention that is already published can carry the defect you were asked to avoid.

## Native elements first

HTML elements come with their meaning, their keyboard behavior and their focus handling
built in. ARIA adds none of that. It only changes what a screen reader announces, and when it
is wrong it tells the listener something false, which is worse than saying nothing. So:

- Use the element that means the thing: `<button>` for an action, `<a href>` for a link,
  `<h2>` to `<h6>` for headings, `<ul>` and `<ol>` for lists, `<table>` for a data grid,
  `<details>` for something that opens and closes.
- Do not add ARIA where the element already does the job. No `role="button"` on a
  `<button>`, no `role="list"` on a `<ul>`, no `aria-label` on a link whose text already says
  where it goes.
- Do not build a control from a `<div>` or a `<span>` with a click handler. It has no role,
  no keyboard support and no focus. Page content in WordPress cannot carry the script it
  would need anyway.
- If something needs a role you would have to script (tabs, a menu button, a modal dialog, a
  combobox), it does not belong in page content. Say so, and offer the plain version: headed
  sections in place of tabs, a list of links in place of a menu, text on the page in place of
  a dialog.

## Headings

One Heading 1 per page, and the theme writes it from the page title. Content starts at
`<h2>`. Do not skip a level going down. Pick the level for the outline, never for its size.
A heading is short and names the section under it; a sentence that needs emphasis is a
paragraph with `<strong>`.

## Links

The link text says where the link goes, and still makes sense read alone: "Apply for
housing", not "click here" and not the bare address. Say when a link is a file: "2026
handbook (PDF)". Do not set links to open a new tab unless the person asks; if one does, add
"(opens in a new tab)" to its text. Leave links underlined.

## Images

Every `<img>` has an `alt` attribute. What goes in it depends on what the image is for:

- It tells the reader something: say that, in a sentence or less. Do not start with "image
  of".
- It is the only thing inside a link: say where the link goes.
- It is decoration: `alt=""`, present and empty, so screen readers skip it.
- It is a chart or a diagram: a short `alt` with the point, and the data in text nearby.
- It shows words: the words. Better, use real text.

Write `alt` text only for an image you have seen. For one you have not, leave a visible
note to the person where the text goes and ask them.

## Lists

```html
<ul>
  <li>Photo ID</li>
  <li>Signed course plan</li>
</ul>
```

Use `<ol>` when the order matters. Lines that start with a dash or a number are not a list
until they are marked up as one.

For terms and explanations, or questions and answers:

```html
<dl>
  <dt>Application fee</dt>
  <dd>$50, paid with the form.</dd>
  <dt>Late registration</dt>
  <dd>$25 after the first week of term.</dd>
</dl>
```

## Tables

Only for a grid. `drafts-in-wordpress.md` has the test for whether something is one. When it
is:

```html
<table>
  <caption>Fees for the current year</caption>
  <thead>
    <tr>
      <th scope="col">Service</th>
      <th scope="col">Fee</th>
      <th scope="col">When it is due</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <th scope="row">Application</th>
      <td>$50</td>
      <td>With the form</td>
    </tr>
    <tr>
      <th scope="row">Transcript</th>
      <td>$10</td>
      <td>On request</td>
    </tr>
  </tbody>
</table>
```

Header cells are `<th>`. `scope` says whether a header is for its column or its row; it is
needed when a table has both. One header row, no merged cells, no empty cells used for
spacing, no fixed widths in pixels. Never a table to line things up.

## Something that opens and closes

For an accordion or a list of questions, use `<details>`. The browser supplies the button,
the keyboard behavior and the open or closed state. In the block editor this is the Details
block.

```html
<h2>Questions about booking</h2>

<details>
  <summary>Who can book the flume?</summary>
  <p>Any member of the department who has done the training session.</p>
</details>

<details>
  <summary>How far ahead can I book?</summary>
  <p>Up to four weeks.</p>
</details>
```

Keep the `<summary>` to plain text. Do not put a heading or a link inside it. Give the group
a heading above it so it can be found.

## Forms

A form in page content should come from the site's form plugin, which handles labels, errors
and where the answers go. If you are asked to write form markup anyway: every field has a
`<label>` tied to it with `for` and `id`; placeholder text is not a label; say "(required)" in
the label, not by color alone; group radio buttons and checkboxes in a `<fieldset>` with a
`<legend>`; use a real `<button>` to submit.

```html
<label for="email">Email address (required)</label>
<input id="email" name="email" type="email" autocomplete="email" required>
```

## Color

Do not set colors, fonts or sizes with inline styles. The theme's own have been chosen
together; hand-set ones are the usual source of low-contrast text. If a color must be set,
text needs a contrast of at least 4.5 to 1 against its background, or 3 to 1 for large text
(WCAG 1.4.3). Never let color be the only thing that carries a meaning: a required field, a
status, which item to click.

## Embeds and media

Every `<iframe>` has a `title` that says what it is: `title="Map of the north campus"`. Do
not add `autoplay` to video or audio. The rule for sound and movement that start by
themselves is in `drafts-in-wordpress.md`, under that heading. Video needs captions and audio
needs a transcript; markup cannot supply either, so say so when you write an embed.

## If ARIA is already there

When reviewing markup someone else wrote, these are the mistakes to name:

- `aria-role="..."`. There is no such attribute. It is `role`.
- A role on an element that already has it: `<nav role="navigation">`.
- `role="menu"` on a list of ordinary links. That role promises arrow-key behavior that a
  list of links does not have.
- `aria-hidden="true"` on, or around, something that can take keyboard focus. The control is
  hidden from screen readers and still reachable by Tab.
- `aria-label` that says something different from the visible text. Voice-control users say
  the words they see.
- `title` used as the only name for a control. It is not shown on touch screens or to
  keyboard users.
- `tabindex` with a number above 0. It pulls the element out of the page's order.
- A role that promises behavior nothing delivers: `role="tab"` without arrow keys,
  `role="button"` on a `<div>` that Enter does not activate.

In page content the fix is almost always to take the ARIA out and use the plain element. The
W3C ARIA Authoring Practices Guide (https://www.w3.org/WAI/ARIA/apg/) describes what each
role requires, for the cases where a developer does build one.
