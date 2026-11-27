# The guided manual pass

Seven short checks a person does with their own browser. Together they take about ten
minutes on one page. They cover what automated checks cannot see and what disabled people
report most: whether the page works without a mouse, whether it survives zoom, and whether
its headings, links, image text and captions say the right thing.

## How to run it

Offer it after every check, including one that found nothing. Say how long it takes and that
they can stop after any step.

Give one step at a time. Say what to do, then wait for the person to tell you what happened
before you say anything about the next step. People doing this for the first time need to
describe what they saw in their own words, and what they describe is often not what you
expected.

When they report a problem, say whether it is theirs to fix (content) or the theme's (menus,
header, footer, focus outlines, pop-ups). Keep a short list as you go. At the end, read the
list back: which checks were done, what each found, which were skipped.

For a draft that is not published yet, steps 3 to 6 can be done on the draft's text. Steps 1,
2 and 7 need the page in a browser, so the person does them on the WordPress preview.

Do not tell the person a step passed because the automated check found nothing there. The
automated check and these steps look at different things.

## 1. Keyboard only

What to do: click once in the browser's address bar, then put the mouse aside. Press Tab to
move forward through the page and Shift+Tab to move back. Press Enter on a link or button to
use it. Go through the whole page, top to bottom.

A good result:
- Every link, button, menu and form field is reached, in an order that follows the page.
- At every stop there is a visible outline or highlight showing where they are.
- Menus that open on hover with a mouse also open with Enter, Space or the arrow keys.
- Anything that pops up (a menu, a cookie notice, a dialog) closes with Escape, and Tab does
  not get stuck inside it.
- The first Tab press shows a "Skip to content" link.

A bad result:
- They lose track of where they are, because nothing shows which item has focus.
- Something they can click with a mouse is never reached by Tab.
- Tab goes into a pop-up, a map or a video player and cannot get out.
- Focus jumps around the page in an order that makes no sense.

Whose it is: nearly always the theme or a plugin, so it goes in the note to whoever maintains
the site. The exception is something the editor added, such as an embedded map or a custom
HTML block. Ask them to write down the exact place where it went wrong, because "the menu
does not work with a keyboard" is hard to act on and "Tab skips the Programs submenu" is not.

## 2. Zoom to 400%

What to do: make the browser window as wide as the screen. Hold Ctrl (Cmd on a Mac) and press
the plus key until the browser shows 400%. Scroll down through the page. Press Ctrl or Cmd
with 0 afterward to go back to normal.

Why 400%: a window 1,280 pixels wide at 400% zoom has the same room as a screen 320 pixels
wide, which is the size WCAG uses for its reflow requirement (1.4.10). Many people with low
vision read at this size all day. It is also what a small phone shows.

A good result:
- The page becomes one narrow column. Menus collapse into a menu button.
- Everything is still there and readable by scrolling down only.
- Nothing overlaps anything else.

A bad result:
- They have to scroll sideways to read a line of text.
- Text is cut off at the edge, or one thing sits on top of another.
- A wide table or an image with a fixed width pushes the whole page wider than the window.
- A banner or menu that stays fixed at the top covers most of the screen.

Whose it is: a wide table, a fixed-width image or an embed in the content is the editor's. A
data table is allowed to scroll sideways inside its own box; the page around it is not. The
menu, the header and a fixed banner are the theme's.

## 3. Read the headings alone

What to do: read out only the headings of the page, in order, skipping everything else. In a
draft, the block editor's Document Overview (the list icon in the top bar) shows the same
outline.

A good result:
- The headings read like a table of contents. Someone could find the section they need from
  them.
- Sections are Heading 2, parts of a section are Heading 3. No level is skipped.
- Each heading has text under it.

A bad result:
- A heading was chosen for its size: a whole sentence, a greeting, a caption.
- A bold line that is really a section title is not a heading at all.
- Two or three headings in a row with nothing between them.
- Headings like "More" or "Information" that say nothing by themselves.

Why it matters: most screen reader users move through a page by its headings, the way a
sighted reader skims. The outline is their view of the page.

## 4. Read the links alone

What to do: read out only the link text, one link at a time, as if each were the only thing
on the page.

A good result: each one says where it goes or what it does. "Apply for housing", "2026
handbook (PDF)", "Email the registrar".

A bad result:
- "Click here", "read more", "learn more", "this page", or a bare web address.
- Several links with the same words that go to different places.
- A link to a file that does not say it is a file.
- A link that opens a new tab without saying so.

Why it matters: screen reader users often pull up a list of all the links on a page. In that
list, the words around a link are gone. Voice-control users say a link's words to click it,
and ten links called "read more" cannot be told apart.

## 5. Check the alternative text

What to do: for each image, read its alternative text and look at the image. In the block
editor, select the image and read the Alternative Text field in the block settings. On a live
page, right-click the image, choose Inspect, and read what follows `alt=`, or ask for the list
from the check result.

The question for each image is: what is this image here to tell the reader, and does the text
say that?

A good result:
- A photo of a person next to their name: the name, or empty if the name is right beside it.
- An image that is the only thing in a link: where the link goes.
- A chart: one sentence with the point of the chart, and the numbers in the text nearby.
- An image with words in it: the words.
- A border, a divider, a background flourish: empty, so screen readers skip it.

A bad result:
- A file name, or "image", "photo", "graphic".
- A description of how the picture looks when the point is who or what it is.
- A long paragraph. Alternative text is read in one go with no way to pause.
- Empty text on an image that carries information, such as a poster with the date and place
  of an event.
- The same words as the caption directly under it.

A tool can see that the text exists. Only a person who looks at the image can say whether it
is right. Do not propose text for an image you have not been shown.

## 6. Play the video with captions on

What to do: play each video for a minute or two with captions turned on (the CC button). Pick
a stretch with names, numbers or technical terms in it. For audio with no picture, look for a
transcript on the page.

A good result:
- Captions are there and match what is said, word for word.
- Names, numbers and specialist terms are spelled correctly.
- There is punctuation, and it is clear who is speaking when more than one person talks.
- Sounds that matter are noted, such as [applause] or [alarm sounds].
- A transcript is on the page or linked next to the player.

A bad result:
- No captions at all.
- Automatic captions nobody has corrected. They are a first draft: they get names and
  numbers wrong, leave out punctuation, and do not say who is speaking. Uncorrected, they do
  not meet the requirement.
- Captions that fall behind or run ahead of the speech.
- A video that shows something important without saying it aloud, with nothing describing it.

Whose it is: whoever owns the video in the video service can correct the captions there. If
the video belongs to someone else, the editor can choose a different video or publish a
transcript beside it.

## 7. Submit a form with a mistake in it

What to do: if the page has a form, leave a required field empty, or type an email address
with no @ sign, and submit it. Do this on a form where a test entry does no harm, and do not
enter real personal details.

A good result:
- The page says in words what went wrong and which field it is: "Enter your email address".
- The message is next to the field, or a summary at the top links to it.
- What they already typed is still there.
- With the keyboard only, focus lands on the message or the first field with a problem.

A bad result:
- The field turns red and nothing says why.
- A message appears at the top of a long form with no hint of which field it means.
- The form clears everything they typed.
- Nothing visible happens at all.

Whose it is: the form plugin's settings or the theme. Labels and required-field wording are
often editable in the form builder; how errors are shown usually is not.

## What to say at the end

List the seven checks and say for each: done and fine, done and found something (what, and
whose it is), or not done. Then state the whole picture in one or two sentences, for example:
"The automated check found three problems in your content and all three are fixed. You did
the keyboard, zoom, heading and link checks; the keyboard check found that the menu cannot be
opened without a mouse, which is in the note for your web team. Captions and the form are
still to check."

That is the claim the evidence supports. It is not a statement that the page conforms to a
standard, and the person should not be left thinking it is.
