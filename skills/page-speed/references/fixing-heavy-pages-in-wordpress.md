# Fixing heavy pages in WordPress

These steps cover what an editor can change. WordPress looks different from version to
version and from site to site, so go by what the person sees on their screen. If a control
named here is not there, ask them what they do see.

## An image with far more pixels than the page shows

Block editor: select the image. In the settings panel on the right, find the size control.
It is called Resolution in current versions and Image size in older ones. Choose Large or
Medium where it now says Full Size. Update the page.

Classic editor: click the image, then the pencil icon. Under Size, choose Large or Medium.

If the smallest size offered is still far too big, the original is very large. Resize it on
the computer to about 2,000 pixels on its long side, upload the new file, and choose it in
place of the old one.

## A very large image file

Photographs should be JPEG or WebP. Saving at about 80 percent quality gives a file a
fraction of the size with no difference most people can see. PNG is for logos, icons and
diagrams with flat color; a photograph saved as PNG can be ten times larger than it needs
to be.

Every computer can do this without extra software. On a Mac, open the image in Preview and
use File, Export, choose JPEG and move the quality slider. On Windows, open it in Photos or
Paint and use Save as, JPEG; Photos also offers Resize. Then upload the new file and choose
it in place of the old one.

WordPress has no built-in way to swap the file behind an existing image. Either the site
has a plugin that adds a Replace option in the Media Library, or the person uploads the new
file and selects it in each place the old one was used.

## An animated GIF

Ask what the GIF is for. If one frame says it all, use a still image. If the movement
matters, a short video with a play button is far smaller and lets the visitor decide. A GIF
that loops with no way to stop it is also a problem for people who are distracted or made
unwell by motion, which the page-check skill explains.

## Embedded video players and widgets

Each embed downloads its player as the page loads. Ways to lighten a page, cheapest first:

1. Keep one embed and replace the others with links to the videos.
2. Move embeds below the first screen of the page.
3. If the site has a "lite" or "click to load" embed option (some themes and plugins add
   one), use it. Stock WordPress does not have one.

Maps, social media feeds and calendars are embeds too. A link to the map, or the address in
text, is lighter and works better with a screen reader.

## Video that starts by itself

In the Video block or the Cover block, turn off Autoplay. A still image with a play button
does the same job for a fraction of the download. If the video is a background, a still
image is usually enough.

## The page jumps while it loads

Something above the content arrives late and pushes it down. What an editor can do:

- If the report names an image in the content, remove it and insert it again from the Media
  Library. WordPress then records its width and height, and the browser keeps the space for
  it.
- If it names an embed, move the embed lower on the page.
- If it names something in the header or a banner the person did not place, it belongs to
  the web team.

## The main image is told to load late

WordPress marks most images to load only when the visitor scrolls near them, which is right
for images further down. For the large image at the top of the page it is wrong. If the
block or plugin that shows the image has a lazy-load setting, turn it off for that image.
If there is no such setting, pass the note to the web team; it is a small change in the
theme.

## Code loaded from other companies

Analytics, chat widgets, advertising and social media feeds each add downloads for every
visitor. An editor usually cannot remove them, but the person can find out whether the
department still uses each one. Services nobody uses any more are the easiest speed gain
there is. Give the web team the list of what can go.
