# Fixing a broken link in WordPress

Take one link at a time. Tell the person where to click, then wait until they say what they
see. WordPress looks different from one version and one site to the next, so when their screen
does not match these steps, go by what they describe.

Before any of this, the person signs in to WordPress and opens the page the report names. The
quickest way: open the page in the browser from the report's link, then choose "Edit Page" in
the dark bar across the top of the window.

## A link in the page content

1. In the editor, find the link text the report gives. The browser's find box (Ctrl+F, or
   Cmd+F on a Mac) helps on a long page.
2. Click once on the linked words. A small box appears showing the address.
3. To change the address, choose the pencil (Edit) in that box, replace the address, and
   press Enter. To remove the link and keep the words, choose the Unlink button, which looks
   like a broken chain.
4. Save the page with the Save or Update button at the top right.

In the older Classic editor the steps are the same, and the pencil and the broken chain sit in
the toolbar above the text.

## A broken image

1. Click the image's block. A broken image usually shows as an empty frame or a small icon.
2. Choose Replace in the toolbar above the block and pick the right image from the Media
   Library, or upload it. To take the image out, select the block and press Delete.
3. Save the page.

## An embedded frame that no longer loads

Select the block that holds the embed. Replace its address with one that works, or delete the
block. Save the page.

## A link to a file that is gone

If the file belongs on this site, upload it: Media, then Add New, and copy the file's address
from its details. Then change the link in the page to that address as in the first section.

## A link to a draft preview

The address in the link contains `preview=true`. It opens for a signed-in editor and for no
one else. If the page is ready, publish it, open it, copy its address from the browser, and
put that address in the link. If it is not ready, remove the link until it is.

## A link in a menu or a widget ("Fix once")

These sit under Appearance in the WordPress menu on the left: Menus for a navigation menu,
Widgets for a widget. On a site with a block theme, menus are under Appearance, then Editor,
then Navigation.

Many editors do not have Appearance in their menu at all, because in WordPress changing menus
and widgets is normally reserved for administrators. If the person does not see it, they
cannot make this change. Help them write a short note to whoever manages the site with the
row from the report: where the link is, its text, its address and what is wrong.

In Menus: open the menu, find the item by its label, open it with the small arrow, change the
address or choose Remove, then Save Menu.

## Links for the web team

These are in the theme or in a listing the site builds. Nothing the person does in the page
editor changes them. Offer to draft a message they can send, listing each link, where it is,
and one page it appears on. Use the rows from the "For your web team" list as they are.

## After fixing

Offer to run the scan again. A fixed link disappears from the report. If the site sits behind
a cache, a page can keep showing the old link for a while after it is saved.
