# Developer path: writing approved alt text with WP-CLI

The skill's main path hands an editor a fix list and changes nothing. This path is for someone
who can run WP-CLI where WordPress runs and wants the approved text written for them: a
developer, or a web team working from an editor's decisions. Everything in SKILL.md about
drafting and review still applies. The scripts write only what a person approved on the review
page, and a draft flagged `confirm_facts` is refused until that person confirmed it.

`S` below is `${CLAUDE_SKILL_DIR}/scripts`. `<wp>` is the WP-CLI prefix for the one site being
worked on.

## Contents

- [The shape of every command](#the-shape-of-every-command)
- [Where WordPress runs](#where-wordpress-runs)
- [Inventory](#inventory)
- [Draft and review](#draft-and-review)
- [Write](#write)
- [Undo](#undo)
- [Reading the output](#reading-the-output)
- [Large sites](#large-sites)

## The shape of every command

The PHP scripts run inside WordPress through `wp eval-file`. Nothing is installed on the
server: each script is sent on standard input (`wp eval-file -`, which WP-CLI documents as
"Use '-' to run code from STDIN"), so the same command works locally, over SSH or in a
container.

```bash
WP="wp --path=<install path> --url=<site URL>"
$WP eval-file - mode=fill < "$S/alt-inventory.php" > inventory-raw.txt 2>&1
python3 "$S/alt.py" parse inventory-raw.txt -o inventory.json
```

- Always pass `--url`. On multisite it decides which site's tables are read and written;
  without it WP-CLI uses the main site. The apply script checks that the decisions were made
  for the site it is running on and refuses otherwise, but the inventory cannot know what was
  meant.
- Arguments after `-` are the script's options (`mode=`, `ids=`, `urls=`, `apply=1`).
- Capture both streams to a file and parse it. Do not read the JSON off the terminal.
- One site at a time. Each run is checked against the site it was made for.

## Where WordPress runs

A local container (Docker, wp-env and similar):

```bash
docker exec -i <container> wp --allow-root eval-file - mode=fill --url=<site URL> < "$S/alt-inventory.php" > inventory-raw.txt 2>&1
```

`-i` keeps standard input open; without it the script never arrives. `--allow-root` is needed
where WP-CLI runs as root inside the container.

A local site often has a self-signed certificate, or a host name that points at another port.
The `alt.py` commands that read a site take `--insecure` and
`--connect-to HOST:PORT:ADDR:PORT` (as curl does: the host name stays in the request, only the
connection goes to ADDR:PORT; repeat it for ports 80 and 443). Map both ports, because
WordPress redirects between http and https and the redirect would otherwise reach whatever
answers on the unmapped port:

```bash
python3 "$S/alt.py" page https://site.localhost/about/ --insecure \
  --connect-to site.localhost:443:127.0.0.1:8443 --connect-to site.localhost:80:127.0.0.1:8080
```

A server reached over SSH: the person signs in, and their existing SSH session carries the
command. Never put a password, key or token on a command line or in a file.

```bash
ssh <host> "wp --path=<install path> --url=<site URL> eval-file - mode=fill" < "$S/alt-inventory.php" > inventory-raw.txt 2>&1
```

If SSH prompts for a password, the person runs the command in their own terminal and hands
back the output file. Check this once with a read-only command before planning on it.

A container service with no SSH: piping a local file into an interactive exec session has not
been tested. Plan on getting the script into the container another way, then
`wp eval-file <path>`.

On production, show the person the dry-run change log and let them run the `apply=1` command
themselves unless they have said otherwise.

## Inventory

```bash
<wp> eval-file - mode=fill < "$S/alt-inventory.php" > inventory-raw.txt 2>&1
<wp> eval-file - mode=fill urls=https://www.example.edu/marine/about/ < "$S/alt-inventory.php" > inventory-raw.txt 2>&1
python3 "$S/alt.py" parse inventory-raw.txt -o inventory.json
python3 "$S/alt.py" summary inventory.json
```

Options: `mode=fill|review|all`, `urls=`, `ids=`, `post_types=`, `status=`, `scope=library`
(every Media Library image, placed on a page or not), `limit=` and `offset=`.

This inventory reads stored markup, which the public one cannot, so it is the only one
`build-apply` accepts. For a password-protected post it lists the images with no text from the
post around them (heading, caption, link text, text before and after are empty), so draft
those from the image and ask the person. It does not see what a theme or plugin draws at render time;
`alt.py page <URL> --inv inventory.json` lists every image a page delivers and which
inventory record each belongs to. One marked "not in inventory" comes from the theme or a
plugin and is changed there.

## Draft and review

Exactly as in SKILL.md, with this inventory in place of the public one: `fetch-images`, look
at each image, ask the person what you cannot know, write `proposals.json`, `read-through`,
then `sheet` for the review page. Keys look like `p123-i0` here. `fix-list` also works with
this inventory when the person wants the list as well.

## Write

```bash
python3 "$S/alt.py" build-apply inventory.json alt-decisions.json -o apply-run.php
<wp> eval-file - < apply-run.php > dry-raw.txt 2>&1                 # dry run
python3 "$S/alt.py" parse dry-raw.txt -o dry.json
python3 "$S/alt.py" report dry.json --dir alt-run
```

Show the person the dry-run change log (`alt-run/dry-run-change-log-*.md`): pages, before and
after for each image, library changes, and anything skipped with its reason. Then, with their
go-ahead:

```bash
<wp> eval-file - apply=1 < apply-run.php > apply-raw.txt 2>&1
python3 "$S/alt.py" parse apply-raw.txt -o applied.json
python3 "$S/alt.py" report applied.json --dir alt-run
```

`build-apply` refuses input it cannot trust and lists every problem at once: keys not in this
inventory, an inventory read from the public site, empty approved text, text with `<` or `>`,
a flagged draft nobody confirmed, one library image given two different alts, and a library
write through a `wp-image-N` class that sits on more than one file.

What the apply does is in [wordpress-storage.md](wordpress-storage.md). In short: it changes
only the alt attribute of the exact tag the inventory saw, skips a tag that changed since,
saves through WordPress so each page gets a revision, reads every page back, and writes each
page's original content and each library item's old alt into `alt-run/`. `report` exits 2 if
any page failed or saved with differences. Stop and show the person; the backup and the
revision are both there.

Do not edit post content any other way (search-and-replace, SQL, `wp post update`). The tag
matching, the stale check, the save that keeps kses out and the read-back are what make this
safe.

## Undo

```bash
python3 "$S/alt.py" build-restore alt-run/apply-result-<time>.json -o restore-run.php
<wp> eval-file - < restore-run.php > restore-dry.txt 2>&1
<wp> eval-file - apply=1 < restore-run.php > restore-raw.txt 2>&1
```

## Reading the output

Each script prints its JSON on one line between `@@ALT-JSON-BEGIN@@` and `@@ALT-JSON-END@@`,
each marker on a line of its own. `alt.py parse` takes the last such block and ignores
everything else, because plugins on newer PHP versions often print deprecation notices into the
same stream. Page text that quotes a marker is inside the JSON line, never on a line of its
own, so it does not confuse `parse`. If `parse` says there is no
JSON, it shows the last lines of output: usually a fatal error, the wrong `--url`, or a
missing `-i`.

An output with an `error` key means the script refused to start (wrong site or site ID, no
site named, no decisions). Nothing was changed.

## Large sites

The inventory loads every published post of the scanned types. For sites with many thousands
of posts, page through with `limit=` and `offset=`, or narrow with `post_types=`, `ids=` or
`urls=`. Drafting is the slow part, not the inventory: work page by page.

Optional before and after scores from axe-core and Lighthouse are in
[developer-scores.md](developer-scores.md). The scorer takes page addresses as plain
arguments or `--urls-from FILE`:

```bash
node "$S/dev/alt-score.mjs" https://www.example.edu/marine/about/ -o scores-before.json
node "$S/dev/alt-score.mjs" --urls-from inventory.json -o scores-before.json
```
