#!/usr/bin/env bash
# The page-speed skill against two local pages: one built to be heavy in known ways, one
# plain. This pins that each planted problem is found and given to the right person, that
# the plain page gets no advice, and that the report has no accessibility violations of its
# own. Timings are not asserted beyond their order, because they vary by computer.
# No request leaves this computer.
#
# Needs Chrome, Edge or Chromium. SKIP_BROWSER=1 skips the whole test.
set -uo pipefail
# Keep every request on this computer: the test pages embed things from real hosts on purpose,
# and anything that is not a loopback address is sent to a closed port.
export SITE_OPTIMIZATION_CHROME_FLAGS="${SITE_OPTIMIZATION_CHROME_FLAGS:-} --proxy-server=http://127.0.0.1:9"
DIR="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$DIR/.." && pwd)"
PYTHON="${PYTHON:-python3}"
if [ "${SKIP_BROWSER:-}" = "1" ]; then echo "  SKIP page-speed (SKIP_BROWSER=1)"; exit 0; fi

"$PYTHON" - "$ROOT" "$PYTHON" <<'PY'
import glob, json, os, struct, subprocess, sys, tempfile, zlib
ROOT, PYTHON = sys.argv[1], sys.argv[2]
sys.path.insert(0, os.path.join(ROOT, "lib"))
sys.path.insert(0, os.path.join(ROOT, "tests"))
sys.dont_write_bytecode = True
import fixture_site
import axe_check

bad = 0
def check(cond, msg):
    global bad
    if not cond:
        print("  FAIL " + msg)
        bad += 1


def png(path, width, height, seed):
    """A PNG of noise, which does not compress, so its size on disk is known."""
    rows, state = bytearray(), seed
    for _ in range(height):
        rows.append(0)
        for _ in range(width * 3):
            state = (state * 1103515245 + 12345) & 0x7FFFFFFF
            rows.append(state >> 16 & 0xFF)
    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF)
    with open(path, "wb") as fh:
        fh.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
                 + chunk(b"IDAT", zlib.compress(bytes(rows), 1)) + chunk(b"IEND", b""))


SHELL = ("<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\"><meta name=\"viewport\" "
         "content=\"width=device-width, initial-scale=1\"><title>%s</title></head><body><header><nav>"
         "<ul class=\"menu\"><li class=\"menu-item\"><a href=\"/\">Home</a></li><li class=\"menu-item\">"
         "<a href=\"/plain/?nb=1\">Plain</a></li><li class=\"menu-item\"><a href=\"/plain/\">Plain again</a></li></ul></nav></header><main><article><div class=\"entry-content\">%s"
         "</div></article></main></body></html>")
HEAVY = ("<h1>Heavy page</h1>"
         "<p><img src=\"/hero.png\" loading=\"lazy\" alt=\"Students on the lawn\" style=\"width:100%\"></p>"
         "<p>Some text about the department.</p>"
         "<p><img src=\"/wide.png\" width=\"160\" height=\"60\" alt=\"A small picture from a large file\"></p>"
         # Phone width picks small.png; the desktop-width re-measure fetches large.png, which
         # must not be counted against the next page.
         "<p><img src=\"/small.png\" srcset=\"/small.png 400w, /large.png 1600w\" "
         "sizes=\"(min-width: 800px) 100vw, 10px\" alt=\"A picture that changes size\"></p>"
         "<script>setTimeout(function(){var d=document.createElement('div');d.style.height='320px';"
         "d.textContent='A notice that arrives late';document.querySelector('.entry-content').prepend(d)},900)</script>")
# The menu also links to "/plain/?nb=1", whose canonical link names "/plain/", as WordPress
# does: it is the same page and is measured once.
PLAIN = "<h1>Plain page</h1><p>Office hours are Monday to Friday, 9 to 5.</p><p>Write to us at the front desk.</p>"

with tempfile.TemporaryDirectory() as tmp:
    site = os.path.join(tmp, "site")
    os.makedirs(os.path.join(site, "plain"))
    with open(os.path.join(site, "index.html"), "w", encoding="utf-8") as fh:
        fh.write(SHELL % ("Heavy page", HEAVY))
    with open(os.path.join(site, "plain", "index.html"), "w", encoding="utf-8") as fh:
        fh.write((SHELL % ("Plain page", PLAIN)).replace("</title>", "</title><link rel=\"canonical\" href=\"/plain/\">"))
    png(os.path.join(site, "hero.png"), 500, 380, 7)      # about 570 KB, shown full width
    png(os.path.join(site, "wide.png"), 1200, 120, 11)    # about 430 KB, shown 160 pixels wide
    png(os.path.join(site, "small.png"), 400, 40, 3)
    png(os.path.join(site, "large.png"), 1600, 40, 5)
    script = os.path.join(ROOT, "skills", "page-speed", "scripts", "speed.py")
    with fixture_site.serve(site) as (base, requests):
        out = os.path.join(tmp, "out")
        run = subprocess.run([PYTHON, script, "site", base, "--pages", "3", "--delay", "0", "--out", out, "--quiet"],
                             capture_output=True, text=True, timeout=400)
        check(run.returncode == 0, "speed.py site exited %d: %s" % (run.returncode, (run.stderr or run.stdout)[-400:]))
        agents = {ua for _path, ua in requests}
    found = glob.glob(os.path.join(out, "**", "speed.json"), recursive=True)
    check(found, "no speed.json was written")
    if found:
        d = json.load(open(found[0], encoding="utf-8"))
        pages = {p["url"].replace(base, "/"): p for p in d["pages"]}
        check(set(pages) == {"/", "/plain/"} and len(d["pages"]) == 2,
              "pages measured: %s" % [p["url"].replace(base, "/") for p in d["pages"]])
        check(not any(p["error"] for p in d["pages"]), "a page failed to load: %s" % [p["error"] for p in d["pages"]])
        by_page = {}
        for i in d["items"]:
            by_page.setdefault(i["page"].replace(base, "/"), {}).setdefault(i["check"], []).append(i)
        heavy, plain = by_page.get("/", {}), by_page.get("/plain/", {})
        for want in ("lcp-lazy", "image-heavy", "image-oversized", "layout-shift"):
            check(want in heavy, "the heavy page's %s was not found (found %s)" % (want, sorted(heavy)))
        check(not plain, "the plain page was given advice: %s" % sorted(plain))
        if len(pages) == 2 and not pages["/plain/"]["error"]:
            check(pages["/plain/"]["bytes_by_type"].get("Image", 0) == 0,
                  "the plain page was charged for the previous page's images: %r" % pages["/plain/"]["bytes_by_type"])
        for i in d["items"]:
            check(i["bucket"] == "fix", "%s in page content went to '%s', not to the editor" % (i["check"], i["bucket"]))
            check(i["fix"], "%s has no fix" % i["check"])
        over = (heavy.get("image-oversized") or [{}])[0]
        check("wide.png" in over.get("detail", "") and over.get("saves", 0) > 100000,
              "the oversized image is not named with its saving: %r" % over.get("detail"))
        if not any(p["error"] for p in d["pages"]) and len(pages) == 2:
            check(pages["/"]["timing_ms"]["main_content"] > pages["/plain/"]["timing_ms"]["main_content"],
                  "the heavy page's main content did not take longer than the plain page's")
            check(pages["/"]["main_element"]["lazy"] is True, "the heavy page's main element is not reported as lazy")
            check(pages["/"]["bytes"] > 900000 > pages["/plain/"]["bytes"], "page weights are wrong: %d and %d"
                  % (pages["/"]["bytes"], pages["/plain/"]["bytes"]))
        check(d["conditions"] and d["limits"], "speed.json does not state the conditions or the limits")
        text = json.dumps(d).lower()
        check("score out of" not in text and "/100" not in text, "the result carries a score out of 100")
        check(d["you_can_change"] and d["you_can_change"][0]["saves_bytes"] >= d["you_can_change"][-1]["saves_bytes"],
              "what the editor can change is not ordered by saving")
    reports = glob.glob(os.path.join(out, "**", "*-speed-*.html"), recursive=True)
    check(reports, "no HTML report was written")
    check(glob.glob(os.path.join(out, "**", "*-speed-*.xlsx"), recursive=True), "no workbook was written")
    if reports:
        v = axe_check.violations(reports[0])
        check(v == [], "the speed report has accessibility violations: %s" % v)
        html = open(reports[0], encoding="utf-8").read()
        check("lab" in html.lower(), "the report does not say these are lab measurements")
    check(agents and all("site-optimization/" in (ua or "") for ua in agents), "a request did not say who it was: %s" % agents)

print("  PASS page-speed: planted problems found, plain page clean, report accessible" if not bad else "  %d failure(s)" % bad)
sys.exit(1 if bad else 0)
PY
