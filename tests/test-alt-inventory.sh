#!/usr/bin/env bash
# The alt-text skill's inventory needs nothing but a site's public address. This pins what it
# lists and how, for the two ways it can read a site: the public WordPress REST API, and, for a
# site without one, the pages as a visitor gets them.
#
# What must hold either way: an image with no alt, empty alt or a file name as alt is listed
# with what a later step needs to find it again (page, position, the tag as served, Media
# Library item, every size on offer); an image that is already described is left out of fill
# mode; a theme image on every page is listed once; a tracking pixel is not an image to
# describe; and a page robots.txt closes is not read unless the owner says so.
# The before and after check is a count from two inventories, with no other tool.
#
# A small site is served on 127.0.0.1. No request leaves this computer.
set -uo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$DIR/.." && pwd)"
[ -f "$ROOT/skills/alt-text/scripts/alt.py" ] || { echo "  FAIL skills/alt-text/scripts/alt.py missing"; exit 1; }
PYTHON="${PYTHON:-python3}"

"$PYTHON" -I - "$ROOT" <<'PY'
import importlib.util, json, os, re, shutil, subprocess, sys, tempfile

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


def load(folder):
    doc = json.load(open(os.path.join(folder, "inventory.json"), encoding="utf-8"))
    return doc, {os.path.basename(r["src"]): r for r in doc["records"]}


tmp = tempfile.mkdtemp(prefix="alt-inv-")
d = lambda name: os.path.join(tmp, name)
try:
    # ------------------------------------------------------------------ through the REST API
    with alt_fixture.serve() as (base, log):
        code, out = run("check", base)
        check(code == 0 and "public WordPress REST API" in out and "Reports:" in out, "check says the site loads and how its images will be listed: %s" % out)
        del log[:]
        code, out = run("inventory", base, "--out", d("rest"), "--delay", "0")
        check(code == 0, "the inventory ran: %s" % out)
        doc, f = load(d("rest"))
        check(doc["source"] == "rest" and doc["options"]["mode"] == "fill", "the inventory records how it was read and in which mode")
        check(sorted(f) == ["IMG_2041-300x225.png", "badge.png", "dana-150x150.png", "flyer-150x150.png", "logo.png", "reef-300x200.png", "scan.png", "staff-150x150.png"],
              "every image without usable alt text is listed, and nothing else: %r" % sorted(f))
        check("boat.png" not in f, "an image that is already described is left out of fill mode")
        check(not any("pixel" in name for name in f), "a tracking pixel is not an image to describe")
        states = {name: r["alt_state"] for name, r in f.items()}
        check(states["reef-300x200.png"] == "missing" and states["staff-150x150.png"] == "empty"
              and states["IMG_2041-300x225.png"] == "placeholder" and states["logo.png"] == "placeholder",
              "no alt, empty alt and a file name as alt are told apart: %r" % states)
        reef = f["reef-300x200.png"]
        check((reef["kind"], reef["post_id"], reef["index"], reef["attachment_id"]) == ("content", 2, 0, 11),
              "a content image carries its post, its position in the post and its Media Library item: %r" % ((reef["kind"], reef["post_id"], reef["index"], reef["attachment_id"]),))
        check(re.fullmatch(r"[0-9a-f]{32}", reef["tag_hash"] or "") is not None, "and a hash of the tag as served, to find the same tag again")
        check(reef["caption"] == "Our study site." and reef["post_title"] == "Home" and reef["permalink"] == base + "/", "with its caption, page title and page address")
        check(sorted(max(s["w"] or 0, s["h"] or 0) for s in reef["sizes"]) == [300, 1024, 2400], "and every size the page and the Media Library offer")
        staff = f["staff-150x150.png"]
        check(staff["link_href"] == "/people/" and staff["link_text"] == "", "an image that is the only thing in a link is recorded as such: %r" % ((staff["link_href"], staff["link_text"]),))
        img = f["IMG_2041-300x225.png"]
        check(img["heading"] == "Faculty" and "The lab in spring" in img["text_after"], "the heading above and the text after an image are kept as context")
        check("Dana Okafor, Director" in f["dana-150x150.png"]["text_after"], "the text beside a headshot is there to name the person from")
        logo, badge = f["logo.png"], f["badge.png"]
        check((logo["kind"], logo["region"]) == ("rendered", "header") and (badge["kind"], badge["region"]) == ("rendered", "footer"),
              "the home page is read once for the theme's images, and each says which part of the page it is in")
        check(logo["link_href"] == "/", "a logo in a link carries the link")
        check(not any("/private/" in p or "/calendar/" in p for p in log), "pages robots.txt closes and listing pages are not requested: %r" % [p for p in log if "private" in p or "calendar" in p])
        asked = [p for p in log if p != "/robots.txt"]
        check(doc["counts"]["requests"] == len(asked), "the inventory counts the requests it made: %s against %r" % (doc["counts"]["requests"], asked))

        code, out = run("inventory", base, "--out", d("all"), "--delay", "0", "--mode", "all")
        _, fa = load(d("all"))
        check("boat.png" in fa and fa["boat.png"]["alt_state"] == "filled", "mode all also lists described images")
        code, out = run("inventory", base, "--out", d("review"), "--delay", "0", "--mode", "review")
        _, fr = load(d("review"))
        check(sorted(fr) == ["IMG_2041-300x225.png", "boat.png", "logo.png"], "review mode lists images that have alt text, good or not: %r" % sorted(fr))

        # A few named pages: the page's own images and what the theme adds to it.
        code, out = run("inventory", base, "--out", d("urls"), "--delay", "0", "--urls", base + "/people/")
        doc_u, fu = load(d("urls"))
        check(sorted(fu) == ["IMG_2041-300x225.png", "badge.png", "dana-150x150.png", "logo.png"], "--urls reads the named page only: %r" % sorted(fu))
        check(fu["dana-150x150.png"]["attachment_id"] == 17, "an image with no wp-image class is matched to its Media Library item by file name")
        listing = os.path.join(tmp, "pages.txt")
        with open(listing, "w", encoding="utf-8") as fh:
            fh.write("Page address\n%s/outreach/\n\n%s/people/\n" % (base, base))
        code, out = run("inventory", base, "--out", d("listed"), "--delay", "0", "--pages", listing)
        doc_l, _ = load(d("listed"))
        check(doc_l["options"]["urls"] == [base + "/outreach/", base + "/people/"], "--pages takes a file of addresses, one per line, and skips its heading row")
        # A file name chosen by the caller, as the developer path does.
        code, out = run("rest-inventory", base, "-o", d("named.json"), "--delay", "0")
        check(code == 0 and os.path.isfile(d("named.json")), "-o with a .json name writes the inventory there")

        code, out = run("summary", os.path.join(d("rest"), "inventory.json"))
        check(code == 0 and "pages with images to decide: 3" in out, "summary gives the scope: %s" % out)

    # ------------------------------------------------------------------ from the pages, with no REST API
    with alt_fixture.serve(rest=False) as (base, log):
        code, out = run("check", base)
        check(code == 0 and "read from the pages themselves" in out, "check says a site without the REST API will be read from its pages: %s" % out)
        code, out = run("inventory", base, "--source", "rest", "--out", d("no"), "--delay", "0")
        check(code != 0 and "does not offer the public WordPress REST API" in out, "asking for the REST API on a site without one stops with the reason: %s" % out)
        del log[:]
        code, out = run("inventory", base, "--out", d("pages"), "--delay", "0")
        check(code == 0 and "Reading the pages themselves instead" in out, "with no REST API the inventory reads the pages and says so: %s" % out)
        doc, f = load(d("pages"))
        check(doc["source"] == "pages", "the inventory records that it was read from pages")
        check(sorted(f) == ["IMG_2041-300x225.png", "badge.png", "dana-150x150.png", "flyer-150x150.png", "logo.png", "reef-300x200.png", "scan.png", "staff-150x150.png"],
              "the same images are found from the pages: %r" % sorted(f))
        check(f["logo.png"].get("on_pages") == 3 and f["badge.png"].get("on_pages") == 3 and len(doc["records"]) == 8,
              "a theme image on every page is listed once, with the number of pages it is on")
        check(f["reef-300x200.png"]["region"] == "content" and f["logo.png"]["region"] == "header", "each image says which part of the page it is in")
        check((f["reef-300x200.png"]["post_id"], f["flyer-150x150.png"]["post_id"]) == (2, 4), "the post is read from the page-id class on the body")
        check(f["flyer-150x150.png"]["post_title"] == "Outreach", "the page title drops the site name")
        check(f["reef-300x200.png"]["attachment_id"] == 11 and re.fullmatch(r"[0-9a-f]{32}", f["reef-300x200.png"]["tag_hash"]), "the Media Library item and tag hash are kept")
        check(sorted(max(s["w"] or 0, s["h"] or 0) for s in f["reef-300x200.png"]["sizes"]) == [300, 1024, 2400], "sizes come from the srcset")
        check("/private/" not in log and doc["closed_by_robots"] == [base + "/private/"] and "robots.txt asks automated visitors to stay out" in out,
              "a page robots.txt closes is not read, and the run says so: %s" % out)
        check("/calendar/" not in log and doc["counts"]["listing_pages_not_read"] == 1 and "1 listing page was not read" in out,
              "a calendar is not followed, and the run says so")
        del log[:]
        code, out = run("inventory", base, "--out", d("owner"), "--delay", "0", "--ignore-robots")
        check("/private/" in log and "/robots.txt" not in log, "--ignore-robots reads what robots.txt closes, for the person's own site")

        before = os.path.join(d("pages"), "inventory.json")
        code, out = run("count", before)
        counts = {m.group(1).strip(): int(m.group(2)) for m in re.finditer(r"^  (\S.*?)\s+(\d+)$", out, re.M)}
        check(counts == {"No alt text at all": 5, "Empty alt text": 1, "A file name or placeholder word as alt text": 2}, "count gives the three numbers: %r" % counts)

    # ------------------------------------------------------------------ after an editor's changes
    edited = {"reef": "Divers over a coral reef", "staff": "Meet the people", "IMG_2041": "Sample jars on the lab bench",
              "dana": "", "logo": "Department of Marine Biology home"}
    with alt_fixture.serve(rest=False, alts=edited) as (base2, log):
        code, out = run("inventory", base2, "--out", d("after"), "--delay", "0")
        after = os.path.join(d("after"), "inventory.json")
        code, out = run("count", before, after)
        rows = {m.group(1).strip(): (int(m.group(2)), int(m.group(3))) for m in re.finditer(r"^  (\S.*?)\s+(\d+)\s+(\d+)$", out, re.M)}
        check(rows == {"No alt text at all": (5, 3), "Empty alt text": (1, 1), "A file name or placeholder word as alt text": (2, 0)},
              "count with two inventories gives before and after: %r\n%s" % (rows, out))
        check("whether alt text exists" in out, "and says the count is about presence, not quality")
        dec = os.path.join(tmp, "decisions.json")
        json.dump({"decisions": [{"key": "x", "action": "decorative", "permalink": base2 + "/people/", "src": base2 + "/wp-content/uploads/dana-150x150.png"},
                                 {"key": "y", "action": "set", "permalink": base2 + "/", "src": base2 + "/wp-content/uploads/reef-300x200.png"}]},
                  open(dec, "w", encoding="utf-8"))
        code, out = run("count", before, after, "--decisions", dec)
        check("Of the 1 image still empty, 1 was decided as decoration" in out, "an empty alt a person chose is named as decided, not as a gap: %s" % out)
        code, out = run("inventory", base2, "--out", d("after-all"), "--delay", "0", "--mode", "all")
        code, out = run("count", before, os.path.join(d("after-all"), "inventory.json"))
        check(code != 0 and "different modes" in out, "two inventories made in different modes are not compared: %s" % out)

    # ------------------------------------------------------------------ organization guidance
    sys.dont_write_bytecode = True  # keeps a __pycache__ folder out of the skill's scripts folder
    spec = importlib.util.spec_from_file_location("alt_cli", ALT)
    cli = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cli)
    check(cli.guidance("https://www.example.edu/marine/") == [], "a site no profile covers gets the general guide only")
    found = cli.guidance("https://www.bu.edu/marine/")
    check([name for name, _ in found] == ["bu"] and os.path.isfile(found[0][1]) if found else False,
          "a bu.edu site is pointed at profiles/bu/alt-text.md: %r" % (found,))
finally:
    shutil.rmtree(tmp, ignore_errors=True)

if bad:
    sys.exit(1)
print("  PASS alt-text inventory")
PY
