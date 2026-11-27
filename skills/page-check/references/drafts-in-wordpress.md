# Drafts in WordPress

How to get a draft out of the editor to check it, where the controls are that fix what the
check finds, and how to put a corrected version back. WordPress has two editors: the block
editor, where every paragraph, image and table is a block, and the classic editor, which
looks like a word processor with a toolbar. Button names shift a little between WordPress
versions and some sites rename or hide controls, so if the person cannot find one, ask what
they see instead of repeating the name.

## Getting the draft out

Block editor: open the Options menu (three dots, top right) and choose Code editor. The whole
page appears as markup with comments such as `<!-- wp:paragraph -->`. Select all of it, copy,
and paste it into the conversation. Choose Exit code editor afterward. For one block only,
select the block, open its three-dot menu and choose Copy.

Classic editor: click the Text tab at the top right of the editing box (next to Visual),
select everything and copy it.

Paste it exactly as copied. The comments in block markup tell the check which block each
finding is in, so leave them in.

A preview link cannot be checked, because a preview is shown only to someone signed in. Once
the page is published, check its address with `page` as well: that is the only way to see it
inside the theme.

## Putting a corrected version back

Most fixes are quicker with the editor's own controls than by pasting markup, and they are
safer. When pasting markup is the better route (a table rebuilt as a list, for example):

1. Before replacing anything, copy the current content out and keep it in a text file.
   WordPress keeps revisions of a page, and they are the fallback. Do not make them the plan.
2. Paste the new markup in the Code editor or the Text tab, replacing only the part that
   changed.
3. Click Save draft, then reload the editor and confirm the change is still there. A "saved"
   message can come from the automatic save, which is not the same as the saved draft.
4. Open the preview and look at the part that changed.

## A table, a list, or neither

Decide whether the element is the right one before making it well formed. A table is for a
grid: values that have a heading for their column, and usually one for their row. Fees by
term, a schedule by day, results by year.

These are not grids, and a table makes them worse for a screen reader user, who hears row and
column numbers that mean nothing:

- One column of items. That is a list. Use the List block, or the bulleted list button in the
  classic editor.
- Terms and their explanations, or questions and their answers, set side by side in two
  columns with no heading row. That is a list of pairs. Give each term a heading with a
  paragraph under it, or use a list with the term in bold at the start of each item. For
  questions and answers, the Details block (a line that opens to show more) also fits.
- Pictures and text arranged side by side. That is layout. Use the Columns block, or the
  Media & Text block for one picture beside one passage.

HTML also has a description list (`<dl>`, with `<dt>` for each term and `<dd>` for each
explanation), which is the exact element for pairs. Neither editor has a button for it. It
can go in a Custom HTML block or the Text tab; `writing-accessible-markup.md` has the markup.
Offer it only when the person is comfortable with HTML, because they will have to maintain
it.

Do not tell someone to add header cells to a table that should not be a table. It makes the
wrong element look finished.

## Header cells

In a real data table, the cells that label a column or a row have to be marked as headers, or
a screen reader reads a grid of values with nothing to say what each one is.

Block editor: select the Table block, open the block settings in the sidebar, and turn on
Header section. The first row becomes the header row. Type the column headings there.

Classic editor: there is no button for header cells. Switch to the Text tab and change the
first row's `<td>` and `</td>` to `<th>` and `</th>`, or paste a corrected table. When a
table has headings down the side as well as across the top, the cells need `scope="col"` or
`scope="row"` too; `writing-accessible-markup.md` shows the pattern.

Caption: in the block editor, select the table and use Add caption in the block toolbar, or
type in the caption line under the table. A caption matters most when a page has more than
one table, because it tells them apart.

Keep tables simple: one header row, no merged cells, no table inside a table. A table too
complicated for that is usually two tables.

## Heading levels

The page title is the Heading 1. Headings in the content start at Heading 2 for sections and
go to Heading 3 for parts of a section. Choose the level for the outline. If a heading looks
too big or too small at the right level, that is the theme's styling to change, not a reason
to pick another level.

Block editor: select the heading. The block toolbar shows its level (H2, H3 and so on); click
it to change the level. To turn a bold paragraph into a heading, select the paragraph, click
the block's icon at the left of the toolbar and choose Heading. Document Overview (the list
icon in the top bar) shows the page's outline.

Classic editor: put the cursor in the line and choose the level from the format menu that
shows "Paragraph". If the menu is not visible, the Toolbar Toggle button shows the second
row of buttons.

Empty headings come from pressing Enter in a heading or from using a heading to add space.
Delete them. For space, use the Spacer block.

## Where the Alternative Text field is

Block editor: select the image. In the block settings sidebar, under Settings, fill in
Alternative Text. Leave it empty only for decoration.

Classic editor: click the image, click the pencil (Edit), and fill in Alternative Text in the
Image Details window.

Media Library: each image has an Alternative Text field there too. It is used as the starting
value when the image is next inserted. Changing it does not change pages where the image is
already placed, so fix the page as well.

Before a screenshot goes on a public page, look at the whole picture and everything around
the part that matters. Screenshots of an admin screen or a desktop often show names, email addresses,
other browser tabs or an open file window. Crop them out, or take the screenshot again.

Never write alternative text from a file name. If you have not seen the image, ask the person
what it shows and what it is there for, or ask them to share it. The alt-text skill handles a
whole site's images.

## Captions and transcripts

A video with speech needs captions that match what is said. Audio with no picture needs a
transcript on the page.

Videos hosted on a video service (YouTube, Vimeo and similar): captions belong to the video,
not to the WordPress page. Whoever owns the video opens it in the service, turns on or
uploads captions, and corrects them. Automatic captions are a first draft. Names, numbers and
specialist terms come out wrong, punctuation is missing, and nothing says who is speaking.
Someone has to read them through and fix them before they count.

Videos uploaded to the Media Library: select the Video block and use Text tracks in the block
toolbar to add a caption file (a .vtt file). The classic editor has no control for this.

Transcript: put it on the page under the player, or link to it right beside the player. A
good transcript also says what is shown on screen when that matters, so it serves people who
cannot follow video at all.

## Sound and movement that start by themselves

Sound or motion that starts by itself and lasts more than five seconds needs a way to pause
or stop it. For sound, WCAG sets the limit at three seconds (1.4.2 Audio Control); for
movement it is five (2.2.2 Pause, Stop, Hide). A silent, decorative background video is not
an exception: it still needs a pause control under 2.2.2. The same goes for a slideshow that
advances on a timer and an animated image that loops.

In the editor: turn off Autoplay in the Video or Audio block's settings. For a Cover block
with a video background, check the published page for a pause button; if the theme does not
supply one, use a still image. For a slideshow, turn off auto-advance in its settings.
