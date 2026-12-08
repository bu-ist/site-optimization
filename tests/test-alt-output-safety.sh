#!/usr/bin/env bash
# What the alt-text files a person opens or keeps do with text taken from a site:
#
#   - the fix list links only http and https addresses: a javascript: page address or image
#     address is shown as text, and the page carries a policy that runs no script;
#   - the review page's data cannot end its script or open a comment in it, so text such as
#     <!--<script> still gives one card per image, and the page's policy allows its own script
#     (by hash) and its local image copies, and nothing from the network;
#   - a lone surrogate (JSON "\ud800") and U+FFFE or U+FFFF in page text do not stop the
#     inventory, decisions or workbook being written, and the workbook is well-formed XML;
#   - `parse` finds the JSON in WP-CLI output when page text quotes the marker lines.
#
# Everything is local files; the browser part skips when no Chrome, Edge or Chromium is found.
set -uo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$DIR/.." && pwd)"
PYTHON="${PYTHON:-python3}"

"$PYTHON" -I - "$ROOT" <<'PY'
import base64, glob, hashlib, json, os, pathlib, re, shutil, subprocess, sys, tempfile, zipfile
import xml.dom.minidom

ROOT = sys.argv[1]
sys.path.insert(0, os.path.join(ROOT, "lib"))
sys.path.insert(0, os.path.join(ROOT, "tests"))
from sclib import chrome as browser
from sclib.xlsx import Link, write_xlsx
import alt_fixture

ALT = os.path.join(ROOT, "skills", "alt-text", "scripts", "alt.py")
bad = 0


def check(cond, msg):
    global bad
    if not cond:
        print("  FAIL " + msg)
        bad += 1


def run(*args):
    r = subprocess.run([sys.executable, "-I", ALT] + list(args), capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.returncode, r.stdout + r.stderr


tmp = tempfile.mkdtemp(prefix="alt-safety-")
site = "http://127.0.0.1:9/marine/"  # a closed local port: nothing answers, nothing leaves
TRICKY = "Notes <!--<script> and </script> & \u2028 here"


def rec(n, **more):
    return dict({"key": "p7-r%d" % n, "kind": "content", "source": "rest", "post_id": 7, "post_title": "Field work",
                 "permalink": site + "field-work/", "index": n, "tag_hash": "%032x" % (n + 1), "src": site + "files/i%d.png" % n,
                 "alt": None, "alt_state": "missing", "attachment_id": 40 + n, "wp_image": True, "library_alt": "",
                 "heading": "Spring", "caption": "", "link_href": None, "link_text": "",
                 "text_before": "Before.", "text_after": "After."}, **more)


def prop(n, text, **more):
    return dict({"key": "p7-r%d" % n, "proposed_alt": text, "decorative": False, "reason": "From the image.",
                 "confidence": "high", "decision": "accept", "viewed": True}, **more)


chrome = None
try:
    inv = os.path.join(tmp, "inventory.json")
    records = [
        rec(0, permalink="javascript:alert(1)//", post_title="Script page"),
        rec(1, src="javascript:alert(2)"),
        rec(2, kind="rendered", region="header", src="javascript:alert(3)", permalink="javascript:alert(4)//", on_pages=3),
        rec(3, heading=TRICKY, text_before=TRICKY),
    ]
    json.dump({"site": site, "generated_gmt": "2026-12-08T12:00:00Z", "options": {"mode": "fill"}, "records": records},
              open(inv, "w", encoding="utf-8"))
    os.makedirs(os.path.join(tmp, "images"))
    with open(os.path.join(tmp, "images", "i3.png"), "wb") as fh:
        fh.write(alt_fixture.png(320, 200))
    json.dump({"p7-r3": {"file": "i3.png", "width": 320, "height": 200}}, open(os.path.join(tmp, "images", "manifest.json"), "w"))
    pfile = os.path.join(tmp, "proposals.json")
    json.dump({"site": site, "mode": "fill", "proposals": [prop(0, "Sea star"), prop(1, "Boat"), prop(2, "Department logo"),
                                                         prop(3, "Field notes")]}, open(pfile, "w", encoding="utf-8"))

    # ---------------------------------------------------------------- fix list links (finding 7)
    code, out = run("fix-list", inv, pfile)
    check(code == 0, "the fix list is written: %s" % out[-400:])
    pages = glob.glob(os.path.join(tmp, "*-alt-text-fix-list-*.html"))
    if pages:
        page = open(pages[0], encoding="utf-8").read()
        check(not re.search(r"""(?:href|src)\s*=\s*["']?\s*javascript:""", page, re.I), "the fix list links no javascript: address")
        check("javascript:alert(4)//" in page, "a javascript: page address is still shown, as text")
        check(re.search(r"""<meta http-equiv="Content-Security-Policy" content="[^"]*script-src 'none'""", page),
              "the fix list carries a policy that runs no script")
    else:
        check(False, "the fix list page exists")

    # ---------------------------------------------------------------- text that cannot be UTF-8 or XML (finding 16)
    # json.dump writes the lone surrogate as the escape \ud800, as a REST answer can carry it.
    bdir = os.path.join(tmp, "bad")
    os.makedirs(bdir)
    binv, bprops = os.path.join(bdir, "inventory.json"), os.path.join(bdir, "proposals.json")
    json.dump({"site": site, "generated_gmt": "2026-12-08T12:00:00Z", "options": {"mode": "fill"},
               "records": [rec(0, caption="Bad \ud800 surrogate and \ufffe\uffff marks", text_before="x \ud800 y")]},
              open(binv, "w", encoding="utf-8"))
    json.dump({"site": site, "mode": "fill", "proposals": [prop(0, "Field notes \ud800 page")]}, open(bprops, "w", encoding="utf-8"))
    code, out = run("fix-list", binv, bprops)
    check(code == 0, "the fix list is written from text with a lone surrogate: %s" % out[-400:])
    books = glob.glob(os.path.join(bdir, "*-alt-text-fix-list-*.xlsx"))
    if books:
        with zipfile.ZipFile(books[0]) as z:
            for name in z.namelist():
                if name.endswith(".xml") or name.endswith(".rels"):
                    raw = z.read(name).decode("utf-8")
                    check("\ufffe" not in raw and "\uffff" not in raw, "%s holds no U+FFFE or U+FFFF" % name)
                    try:
                        xml.dom.minidom.parseString(z.read(name))
                    except Exception as e:  # noqa: BLE001
                        check(False, "%s is well-formed XML: %s" % (name, e))
    else:
        check(False, "the fix list workbook exists")
    check(os.path.isfile(os.path.join(bdir, "decisions.json")), "decisions.json is written from text with a lone surrogate")
    code, out = run("sheet", binv, bprops)
    check(code == 0 and os.path.isfile(os.path.join(bdir, "alt-review.html")), "the review page is written from text with a lone surrogate: %s" % out[-300:])

    # The workbook writer on its own: a lone surrogate in a cell, a link and a sheet name.
    book = os.path.join(tmp, "plain.xlsx")
    try:
        write_xlsx(book, [("Notes \ud800", ["Text", "Link"], [["a \ud800 b \ufffe c \uffff", Link("https://example.edu/\ud800", "x")]], [20, 20])],
                   title="T \ud800")
        with zipfile.ZipFile(book) as z:
            for name in z.namelist():
                xml.dom.minidom.parseString(z.read(name))
            sheet = z.read("xl/worksheets/sheet1.xml").decode("utf-8")
        check("a \ufffd b  c " in sheet, "the surrogate becomes U+FFFD and U+FFFE and U+FFFF are dropped: %r" % sheet[-300:])
    except Exception as e:  # noqa: BLE001
        check(False, "write_xlsx takes a lone surrogate and U+FFFE/U+FFFF: %r" % e)

    # ---------------------------------------------------------------- parse (finding 16, 18)
    doc = {"tool": "alt-text inventory 1", "site": site, "records": [{"key": "p1-i0", "text_before":
           "quoted @@ALT-JSON-END@@ then @@ALT-JSON-BEGIN@@ {\"x\": 1} and\n@@ALT-JSON-END@@\n", "caption": "\ud800"}]}
    raw = os.path.join(tmp, "raw.txt")
    with open(raw, "w", encoding="utf-8") as fh:
        fh.write("PHP Deprecated: something in plugin.php\n\n@@ALT-JSON-BEGIN@@\n%s\n@@ALT-JSON-END@@\n"
                 % json.dumps(doc, separators=(",", ":"), ensure_ascii=True))
    parsed = os.path.join(tmp, "parsed.json")
    code, out = run("parse", raw, "-o", parsed)
    check(code == 0, "parse reads output whose page text quotes the markers: %s" % out[-300:])
    if code == 0:
        got = json.load(open(parsed, encoding="utf-8"))
        check(got["records"][0]["text_before"] == doc["records"][0]["text_before"], "parse keeps the quoted marker text as text")
        check(got["records"][0]["caption"] == "\ufffd", "parse saves a lone surrogate as U+FFFD")

    # ---------------------------------------------------------------- review page (finding 7, 8)
    code, out = run("sheet", inv, pfile)
    review = os.path.join(tmp, "alt-review.html")
    check(code == 0 and os.path.isfile(review), "the review page is written: %s" % out[-300:])
    if os.path.isfile(review):
        text = open(review, encoding="utf-8").read()
        start = text.index("<script>") + len("<script>")
        body = text[start:text.index("</script>", start)]
        check(text.count("<script") == 1 and "<!--" not in body and "\u2028" not in body,
              "the data cannot open a script, a comment or end a line in the script")
        digest = base64.b64encode(hashlib.sha256(body.encode("utf-8")).digest()).decode()
        m = re.search(r'<meta http-equiv="Content-Security-Policy" content="([^"]*)"', text)
        policy = m.group(1) if m else ""
        check("script-src 'sha256-%s'" % digest in policy and "'unsafe-inline'" not in (policy + "script-src").split("script-src", 1)[1].split(";")[0]
              and "connect-src 'none'" in policy, "the review page allows its own script by hash and connects nowhere: %r" % policy)

    if not browser.find_chrome():
        print("  skip: no Chrome, Edge or Chromium browser found, so the pages were not opened")
    elif os.path.isfile(review):
        chrome = browser.open_browser()
        check(chrome.navigate(pathlib.Path(review).resolve().as_uri()) == "", "the review page loads")
        ev = chrome.evaluate
        check(ev("document.querySelectorAll('article.card').length") == 4, "the review page shows one card per image, tricky text included")
        check(ev("[...document.querySelectorAll('a[href]')].filter(a => /^\\s*javascript:/i.test(a.getAttribute('href'))).length") == 0,
              "the review page links no javascript: address")
        ev("document.querySelector('article.card[data-key=\"p7-r3\"] h2 button').click()")
        chrome.evaluate("new Promise(r => setTimeout(r, 500))")
        check("<!--<script> and </script> &" in (ev("document.body.innerText") or ""), "the tricky text is shown as text")
        check((ev("(() => { const i = document.querySelector('article.card[data-key=\"p7-r3\"] img'); return i && i.complete ? i.naturalWidth : -1; })()") or 0) > 0,
              "the saved local copy of an image loads under the page's policy")
finally:
    if chrome:
        chrome.close()
    shutil.rmtree(tmp, ignore_errors=True)

if bad:
    sys.exit(1)
print("  PASS alt-text output safety")
PY
