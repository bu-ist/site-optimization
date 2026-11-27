# Alt text on Boston University sites

Read this after the general writing guide when the site is on bu.edu. Where the two differ,
this file is the one to follow for a BU site.

## What the BU standard requires

BU's Minimum Web Accessibility Standards (MWAS), Checkpoint 1: Text Alternatives, read at
https://www.bu.edu/mwas/ on 2026-11-27, says:

- "Required: Use the alt attribute of the HTML image tag to provide a description of images
  when the image presents additional content that is not fully represented by surrounding
  text in the page."
- "Required: Use a blank alt attribute for graphics/images that are purely decorative."
- "Required: When using a graphic as a link, use the alt attribute to indicate the link
  target."

The same checkpoint tells BU WordPress editors that the "Alt Text" box for an image in the
Media Library is where the alt attribute is set, and points to the W3C alt text decision tree
(https://www.w3.org/WAI/tutorials/images/decision-tree/), which the general guide follows.

## Conventions used on BU sites

- A headshot's alt text is "Headshot of First Last", with the name taken from the page, never
  from the face. The exception is a headshot inside a link whose text already gives the name,
  as in a staff or profile listing. That image takes empty alt text, because with alt text a
  screen reader says the name twice. When drafting empty alt text for that reason, say why in
  the draft's reason and give the "Headshot of" wording as the alternative, so the person
  reviewing can choose.
- Keep alt text under 150 characters. Longer content goes in the page text or a caption.
- Leave out "image of" and file names, and do not add the page's or the site's name to alt text.
- An image used as a link names where the link goes. MWAS requires this, and describing the
  picture is the usual mistake.
- An image that carries information needs that information in its alt text or in the page:
  what, when and where for a flyer or poster; title and author for a book cover; the words
  for text set on an image.
- Empty alt text on a purely decorative image is correct. It is not a defect to fix.

## Where to send what an editor cannot change

Images drawn by the site's theme (the header, the footer, banners, profile listings) are
changed by BU IS&T. The IT Help Center takes those requests: ithelp@bu.edu.
