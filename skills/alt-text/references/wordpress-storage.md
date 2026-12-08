# Where WordPress keeps alt text

Why one image can need its alt text set in two places, what each inventory can see, and what
the developer scripts change. The facts were read from WordPress source and exercised on
WordPress 5.8 (PHP 7.4) and 7.1 (PHP 8.3) test sites in November 2026. Paths are inside the
WordPress install.

## Contents

- [Two places, not one](#two-places-not-one)
- [What this means for the fix list](#what-this-means-for-the-fix-list)
- [What each inventory finds](#what-each-inventory-finds)
- [What the developer apply script writes, and how](#what-the-developer-apply-script-writes-and-how)
- [What no script here changes](#what-no-script-here-changes)
- [Caches](#caches)

## Two places, not one

The first place is the page's own markup. An image placed in a post or page carries its alt
inside the post's content. The block editor's image block reads `alt` from the `<img>` tag
itself (`wp-includes/blocks/image/block.json`: `"source": "attribute", "selector": "img",
"attribute": "alt"`), and the gallery and media-and-text blocks do the same. Classic-editor
images are plain HTML. Editing the Media Library afterwards does not change images already
placed: nothing copies the new text into existing posts. This surprises most editors, and it
is why a site can have every Media Library field filled in and still fail a checker.

The second place is the Media Library item (post meta `_wp_attachment_image_alt`). WordPress
uses it wherever an image is drawn from its attachment ID and not from saved markup:

- featured images, and anything else a theme or plugin draws with
  `wp_get_attachment_image()` (`wp-includes/media.php`, which reads the meta);
- `[gallery]` shortcodes;
- the default alt when someone inserts the image into a new page later;
- the site logo (`get_custom_logo()`, `wp-includes/general-template.php`).

The REST API's `alt_text` field is the same meta
(`class-wp-rest-attachments-controller.php`). wp-admin strips HTML tags from it on save.

## What this means for the fix list

One decision about an image can mean two changes: the alt on each placed copy, and the Media
Library alt so that featured images, galleries and later uses pick it up. The review page's
"Also use this text in the Media Library" box controls the second, and the fix list then gives
both sets of steps. Leave it off when the text only makes sense in one place: a linked image
named for where its link goes, or a photo described for one article's angle.

The fix list chooses its steps from where the image is:

| Where the image is | Steps |
|---|---|
| In the page's content, placed from the Media Library | the page editor's "Alternative text" box |
| In the page's content, drawn by a listing, gallery or featured image | try the editor, then the Media Library item |
| A featured, gallery or library-only image (developer inventory) | the Media Library item |
| In the header, footer, menu or sidebar | the web team, or Appearance if the editor manages widgets and menus |

## What each inventory finds

The public inventory (`alt.py inventory`) reads what any visitor can. Through the REST API it
gets each post's rendered content and the Media Library's records, then reads the home page
once for what the theme adds to every page. With `--urls` it also reads each named page, so
images that a theme, widget or plugin draws there are listed as kind `rendered`. With no REST
API it reads the pages themselves, and every image is `rendered`, with the part of the page it
sits in. It cannot see stored markup, drafts or private posts, and a later step cannot write
from it: `build-apply` refuses it.

The developer inventory (`alt-inventory.php`, run with WP-CLI) reads stored content. With
`scope=content`, the default, it lists:

| Kind | What | Written to |
|---|---|---|
| `content` | each `<img>` in a published post's stored markup, except inside an HTML comment | the tag in the post (and the library, if asked) |
| `featured` | a post's featured image | the library |
| `gallery` | each image of a `[gallery ids=...]` shortcode | the library |
| `library` | with `scope=library`: every image attachment | the library |

For each placed image it records the attachment ID (from the `wp-image-<ID>` class WordPress
adds on insert, or by looking up the file URL), the exact tag and its MD5, its position, the
caption, the heading above, 300 characters of text either side, the link it sits in and that
link's text, and the enclosing block. It does not see images that a theme, widget, menu, block
pattern or plugin outputs at render time. `alt.py page <url>` lists everything a visitor
receives on one page, marked `wp-image` (inserted from the Media Library) or `other`. `other`
is not proof of theme output: some blocks and hand-written HTML carry no such class.

## What the developer apply script writes, and how

`alt-apply.php` is a dry run unless given `apply=1`. Per post, it:

1. Refuses the whole run if the decisions do not name their site, or were made for another
   site (a `home_url()` check) or another site ID (`get_current_blog_id()`, when the decisions
   carry one), so a wrong `--url` changes nothing.
2. Finds the tag the inventory saw: same position and the same bytes, or else the only tag
   with those bytes. If the page was edited since, the tag is skipped with "changed since the
   inventory".
3. Skips an image whose enclosing block keeps alt in its block settings (JSON in the block
   comment): rewriting the HTML alone would be undone by the editor.
4. Replaces only the `alt` attribute of that tag, or inserts one after `src`. The tag's
   attributes are read in order as a browser reads them, so `alt=` or `src=` inside another
   attribute's quoted value is never taken for the attribute. A tag with two `alt` or two `src`
   attributes, or one that does not read cleanly, is skipped with a reason. Values are encoded
   the way the block editor encodes them (`&`, `"`, `<`, `>`).
5. Saves with `wp_update_post()`, so WordPress stores a revision and fires its usual save
   hooks. During the save it removes the `content_save_pre` filters. With no logged-in user,
   WP-CLI would otherwise run kses (`wp-includes/kses.php`, `kses_init()`), which strips
   iframes, scripts and other HTML the author was allowed to use. Removing the filters keeps
   the save to exactly the alt change. `remove_all_filters()` empties the hook object in place
   (`WP_Hook::remove_all_filters()`), so the script keeps a copy of the hook and puts it back
   after each save, also when the save fails.
6. Reads the content back and compares it, byte for byte, with what it meant to save. A
   mismatch is reported as `saved-with-differences` with the place it starts, and `report`
   exits 2.

Library updates happen only when the library still holds the value the inventory saw. For an
image placed in a page, the file on the page must also be the library item's own file. The two
are compared by name against `_wp_attached_file`, ignoring case, the size suffix, `-scaled`,
`-rotated`, the edit suffix and the extension. A `wp-image-N` class copied onto another image
names the wrong item, so `build-apply` stops when one ID is carried by more than one file, and
the apply skips a mismatch and gives the reason, in a dry run as well. The page's own alt is
written either way.

In apply mode the output carries each changed post's original content (base64), a SHA-256
hash of the content the apply left in the post (`applied_sha256`), and each library item's
previous alt. `alt.py report` writes them to files: the backup for anything a revision does not
cover.

To undo: `alt.py build-restore apply-result-<time>.json -o restore-run.php`, then run it like
the apply (dry run, then `apply=1`). It puts back each page from its backup and each library
alt the apply changed, with the same save, and leaves alone anything edited again since: a
page whose content no longer matches `applied_sha256` is reported as "changed since the apply,
not restored", and a result without that hash restores no page. It refuses a backup that does
not name its site or names another site ID, and skips a backup that is empty or not valid
base64 and a library item that is not an attachment.
Revisions in wp-admin are the fallback. Do not restore with a plain
`wp post update <ID> <file>`: with no user it runs kses and strips iframes and other HTML
from the page you are trying to restore.

## What no script here changes

Say so to the person, and route each to whoever owns it:

- images output by the theme, a plugin, a widget or a menu (changed in that component, or on
  its settings screen);
- blocks that keep alt in block settings (changed in the editor);
- images in custom fields, reusable blocks or post types that were not scanned;
- pages that are not WordPress at all;
- drafts and private posts, unless the developer inventory's `status=` includes them.

## Caches

A page cache or CDN in front of the site can keep serving the old HTML until it expires. Before
deciding a change did not save, look at the page with a cache-busting query
(`?nocache=<timestamp>`), and expect automated checkers and `alt.py count` to see the change
only after the cache turns over.
