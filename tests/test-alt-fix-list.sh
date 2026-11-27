#!/usr/bin/env bash
# The alt-text skill changes nothing on a site. What it hands over is a fix list: for each
# image a person decided on, the page, which image, the alt text it has, the alt text it
# should have and where to click, as a web page and a workbook, with decisions.json beside them.
#
# This pins that the list holds only what a person decided, that each kind of image gets steps
# that fit it (the page editor, the Media Library, or the web team for a theme image), that the
# page is plain accessible HTML, and that decisions.json is complete enough for a later step to
# act on: post id, image index, tag hash, attachment id, old alt and new alt.
#
# A small site is served on 127.0.0.1. No request leaves this computer.
set -uo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$DIR/.." && pwd)"
[ -f "$ROOT/skills/alt-text/scripts/alt.py" ] || { echo "  FAIL skills/alt-text/scripts/alt.py missing"; exit 1; }
PYTHON="${PYTHON:-python3}"

"$PYTHON" -I - "$ROOT" <<'PY'
import glob, html, json, os, re, shutil, subprocess, sys, tempfile, zipfile

ROOT = sys.argv[1]
sys.path.insert(0, os.path.join(ROOT, "tests"))
import alt_fixture

ALT = os.path.join(ROOT, "skills", "alt-text", "scripts", "alt.py")
bad = 0


def check(cond, msg):
    global bad
    if not cond:
        print("  FAIL " + msg)
        bad += 1


def run(*args):
    r = subprocess.run([sys.executable, "-I", ALT] + list(args), capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def text_of(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", markup)).split())


tmp = tempfile.mkdtemp(prefix="alt-fix-")
try:
    with alt_fixture.serve() as (base, log):
        code, out = run("inventory", base, "--out", tmp, "--delay", "0")
    inv_path = os.path.join(tmp, "inventory.json")
    inv = json.load(open(inv_path, encoding="utf-8"))
    key = {os.path.basename(r["src"]).split("-")[0].split(".")[0]: r["key"] for r in inv["records"]}

    def prop(name, text, decision="accept", **more):
        return dict({"key": key[name], "proposed_alt": text, "decorative": False, "decision": decision,
                     "reason": "Drafted from the image and the page.", "confidence": "high"}, **more)

    proposals = [
        prop("reef", "Divers swimming over a coral reef", update_library=True),
        prop("staff", "People", decision="edit", final_alt="Meet the people & their work"),
        prop("IMG_2041", "Sample jars on the lab bench"),
        prop("dana", "Dana Okafor", decision="decorative", confirm_facts=True, reason="Her name is in the text beside the photo."),
        prop("flyer", "Tide Talk lecture, April 3 at 4 pm in Room 101. Scan to register", confirm_facts=True, facts_confirmed=True,
             text_in_image="Tide Talk, April 3, 4 pm, Room 101", instructions_in_image="Scan to register",
             page_text_needed="Put the lecture's date, time and place in the page text."),
        prop("scan", "Handwritten field notes", decision="skip"),
        prop("logo", "Department of Marine Biology home", confirm_facts=True, facts_confirmed=True),
        prop("badge", "Member of the coastal research network", decision="pending"),
    ]
    dfile = os.path.join(tmp, "alt-decisions.json")

    def save(props):
        json.dump({"site": inv["site"], "mode": "fill", "proposals": props}, open(dfile, "w", encoding="utf-8"))

    save(proposals)
    code, out = run("fix-list", inv_path, dfile)
    check(code == 0, "the fix list was written: %s" % out)
    check("6 images on 3 pages, 1 of them for the web team" in out and "2 not decided or skipped" in out, "the run reports what the list holds: %s" % out)
    pages = glob.glob(os.path.join(tmp, "*-alt-text-fix-list-*.html"))
    books = glob.glob(os.path.join(tmp, "*-alt-text-fix-list-*.xlsx"))
    check(len(pages) == 1 and len(books) == 1 and os.path.isfile(os.path.join(tmp, "decisions.json")), "a page, a workbook and decisions.json are written beside the inventory")

    # ------------------------------------------------------------------ the page
    page = open(pages[0], encoding="utf-8").read() if pages else ""
    words = text_of(page)
    check(page.startswith("<!doctype html>") and '<html lang="en">' in page and "<main>" in page and page.count("<h1>") == 1, "the page is a whole HTML document with a language, a main region and one h1")
    check('<a class="skip" href="#fixes">' in page and 'id="fixes"' in page, "it starts with a skip link to the list")
    levels = [int(n) for n in re.findall(r"<h([1-6])", page)]
    check(all(b - a <= 1 for a, b in zip(levels, levels[1:])), "headings go down one level at a time: %r" % levels)
    check('alt="Divers swimming over a coral reef"' in page, "each image is shown with its new alt text as its own alt")
    check("Meet the people &amp; their work" in page and "Meet the people & their work" in words, "text a person typed is escaped, and reads as typed")
    check("People" != "" and ">People<" not in page.split("New alt text")[2][:400], "an edited decision lists the person's text, not the draft")
    check("Alternative text" in words and "Block tab" in words and "pencil icon" in words, "the steps say where the alt text box is in the block editor and the classic editor")
    check("/wp-admin/post.php?post=2&amp;action=edit" in page, "each page has a link that opens it for editing")
    check("/wp-admin/post.php?post=11&amp;action=edit" in page and "Then set the same text in the Media Library" in words, "an image whose text also goes in the Media Library gets those steps and a link to the item")
    check("The image is a link It goes to /people/" in words, "an image that is a link says where the link goes")
    check("Leave the box empty" in words, "an image decided as decoration says to leave the box empty")
    check("No alt text at all" not in words and "(no alt attribute)" in words, "the alt text an image has now is given, and none is told apart from empty")
    check("Empty (alt=&quot;&quot;)" in page, "empty alt text now is named as empty")
    check("The page also needs" in words and "Put the lecture's date, time and place in the page text." in words and "Scan to register" in words,
          "what belongs in the page text, and an instruction printed in the image, go to the person as a change to the page")
    check("Handwritten field notes" not in words and "coastal research network" not in words, "a skipped image and an undecided one are not in the list")
    check("2 images are not in this list" in words, "the page says how many images are undecided or skipped")
    team = page.split('<h2>For your web team</h2>')[1] if '<h2>For your web team</h2>' in page else ""
    check("<caption>" in team and 'th scope="col"' in team and "Department of Marine Biology home" in team and "Header" in team,
          "a theme image goes to the web team in a table with a caption and column headers")
    check("logo.png" not in page.split('<h2>For your web team</h2>')[0].split('id="fixes"')[1], "a theme image is not among the editor's own changes")
    check("\u2014" not in page and "Nothing here was changed on the site" in words, "the page says nothing was changed on the site")
    order = [words.find(n) for n in ("Page: Home", "Page: People", "Page: Outreach")]
    check(all(i >= 0 for i in order) and order == sorted(order), "entries are grouped by page, in the order the pages were read: %r" % order)

    # ------------------------------------------------------------------ the workbook
    if books:
        z = zipfile.ZipFile(books[0])
        check(z.testzip() is None, "the workbook is a sound zip file")
        xml = "".join(z.read(n).decode("utf-8") for n in z.namelist() if n.endswith(".xml"))
        sheets = re.findall(r'<sheet [^>]*name="([^"]+)"', z.read("xl/workbook.xml").decode("utf-8"))
        check(sheets == ["Start here", "Fix list", "For your web team", "No change or not decided"], "the workbook has a start sheet, the list, the web team's rows and the rest: %r" % sheets)
        flat = html.unescape(xml)
        check("Divers swimming over a coral reef" in flat and "Meet the people & their work" in flat and "Alternative text" in flat, "the list sheet has the new alt text and the steps")
        check("Handwritten field notes" in flat and "Skipped" in flat and "Not decided" in flat, "skipped and undecided images are on the last sheet, marked as such")

    # ------------------------------------------------------------------ decisions.json
    doc = json.load(open(os.path.join(tmp, "decisions.json"), encoding="utf-8"))
    dec = {x["key"]: x for x in doc["decisions"]}
    check(len(dec) == 8 and doc["site"] == inv["site"] and doc["draft"] is False, "decisions.json holds every proposal, decided or not")
    need = ("key", "kind", "source", "permalink", "post_id", "index", "tag_hash", "attachment_id", "src", "old_alt", "old_alt_state",
            "library_alt", "decision", "action", "new_alt", "update_library", "confirm_facts", "facts_confirmed", "viewed", "reason")
    check(all(all(k in x for k in need) for x in dec.values()), "each decision has every field a later step needs: missing %r" % sorted({k for x in dec.values() for k in need if k not in x}))
    reef = dec[key["reef"]]
    check((reef["post_id"], reef["index"], reef["attachment_id"], reef["old_alt"], reef["new_alt"], reef["action"], reef["update_library"])
          == (2, 0, 11, None, "Divers swimming over a coral reef", "set", True) and re.fullmatch(r"[0-9a-f]{32}", reef["tag_hash"] or ""),
          "post id, image index, tag hash, attachment id, old alt and new alt are all there: %r" % (reef,))
    check(reef["src"].startswith("http") and reef["edit_url"].endswith("post=2&action=edit") and reef["library_url"].endswith("post=11&action=edit"), "with whole addresses for the image, the page editor and the Media Library item")
    check((dec[key["staff"]]["decision"], dec[key["staff"]]["new_alt"], dec[key["staff"]]["old_alt"]) == ("edit", "Meet the people & their work", ""), "an edit records the person's text and the empty alt it replaces")
    check((dec[key["dana"]]["action"], dec[key["dana"]]["new_alt"]) == ("decorative", ""), "a decoration decision records an empty new alt")
    check((dec[key["scan"]]["action"], dec[key["scan"]]["new_alt"]) == ("none", None) and (dec[key["badge"]]["decision"], dec[key["badge"]]["new_alt"]) == ("pending", None),
          "skipped and undecided images record no new alt")
    check(dec[key["logo"]]["place"] == "template" and dec[key["reef"]]["place"] == "page", "each decision says where the change is made")
    check(dec[key["flyer"]]["confirm_facts"] and dec[key["flyer"]]["facts_confirmed"] and dec[key["flyer"]]["instructions_in_image"] == "Scan to register", "what was flagged, confirmed and printed in the image is kept")

    # ------------------------------------------------------------------ what the list will not take
    def refused(change, label, expect):
        props = json.loads(json.dumps(proposals))
        change(props)
        save(props)
        out_dir = os.path.join(tmp, "no-" + label)
        code, out = run("fix-list", inv_path, dfile, "--out", out_dir)
        check(code != 0 and expect in out, "%s stops the list: %s" % (label, out))
        check(not os.path.exists(os.path.join(out_dir, "decisions.json")), "%s: nothing is written" % label)

    refused(lambda p: p[1].update(final_alt="People <b>and</b> work"), "text with markup", "contains < or >")
    refused(lambda p: p[2].update(proposed_alt="  "), "empty approved text", "approved text is empty")
    refused(lambda p: p[4].update(facts_confirmed=False), "an unconfirmed date", "nobody has confirmed it")
    refused(lambda p: p[0].update(key="p999-r0"), "a key from another inventory", "not in this inventory")
    refused(lambda p: [x.update(decision="pending") for x in p], "nothing decided", "Nothing is decided yet")

    # Nobody has decided: a draft, marked as one.
    props = json.loads(json.dumps(proposals))
    for x in props:
        x["decision"] = "pending"
        x.pop("facts_confirmed", None)
    save(props)
    draft_dir = os.path.join(tmp, "draft")
    code, out = run("fix-list", inv_path, dfile, "--out", draft_dir, "--draft")
    drafts = glob.glob(os.path.join(draft_dir, "*-alt-text-fix-list-draft-*.html"))
    check(code == 0 and len(drafts) == 1, "--draft writes a list of recommendations, named as a draft: %s" % out)
    dwords = text_of(open(drafts[0], encoding="utf-8").read()) if drafts else ""
    check("This is a draft." in dwords and dwords.count("Recommended, not yet approved") >= 6, "every entry in a draft is marked as not yet approved")
    check("Check the names, numbers and wording against the image" in dwords, "and a draft with a name or date says to check it")
    ddoc = json.load(open(os.path.join(draft_dir, "decisions.json"), encoding="utf-8"))
    check(ddoc["draft"] is True and all(x["decision"] == "pending" for x in ddoc["decisions"]), "a draft's decisions.json records that nothing was decided")
finally:
    shutil.rmtree(tmp, ignore_errors=True)

if bad:
    sys.exit(1)
print("  PASS alt-text fix list")
PY
