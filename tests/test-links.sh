#!/usr/bin/env bash
# The broken-links skill decides what an editor is told is broken, so its decisions are what
# this pins.
#
# The rule that matters: a link is reported as broken only when it is. One that loads on the
# second request, asks for a sign-in, refuses automated checks or sits behind robots.txt must
# never be in "Fix these"; one that is broken in page content, a menu or a widget must be,
# with where it is. Where a link sits comes from WordPress core and landmark markup, never
# one theme's class names.
#
# Part one runs offline against a fake checker. Part two builds a small site, serves it on
# 127.0.0.1 with a second local server standing in for other sites, and runs the real crawl.
# No request leaves this computer.
set -uo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$DIR/.." && pwd)"
[ -f "$ROOT/lib/sclib/links.py" ] || { echo "  FAIL lib/sclib/links.py missing"; exit 1; }
PYTHON="${PYTHON:-python3}"

"$PYTHON" - "$ROOT" <<'PY'
import collections, contextlib, csv, http.server, io, json, os, re, shutil, socket, subprocess, sys, tempfile
import threading, time, urllib.error, urllib.parse, zipfile
import xml.etree.ElementTree as ET

ROOT = sys.argv[1]
sys.path.insert(0, os.path.join(ROOT, "lib"))
from sclib import links as L
from sclib import crawl as web

bad = 0


def check(cond, msg):
    global bad
    if not cond:
        print("  FAIL " + msg)
        bad += 1


# ------------------------------------------------------------------ part one: decisions, offline

S = "https://www-staging.example.edu/site/"
PAGE = S + "about/"
PROFILE = {"host_aliases": [["-staging.", "."]],
           "page": {"locate": [{"class": r"\bhero\b", "where": "Page banner", "kind": "banner"}]}}
HTML = """<html><head><!--[if gt IE 8]><!--><link rel="stylesheet" href="/a.css"><![endif]-->
</head><body>
<header role="banner"><a href="https://www-staging.example.edu/site/theme-logo-target/">Logo</a></header>
<nav class="primary-nav"><ul><li class="menu-item"><a href="https://example.org/menu-gone">Menu link</a></li></ul></nav>
<div class="hero"><a href="https://example.org/banner-gone">Apply now</a></div>
<main><article class="content-area">
  <p><a href="https://example.org/gone">Gone page</a>
     <a href="https://example.org/nested"><span>Nested words</span></a>
     <a href="https://example.org/empty"></a>
     <a href="https://example.org/picture"><img src="/site/files/ok.png"></a>
     <a href="https://example.org/labeled" aria-label="Annual report"></a>
     <a href="https://www.example.edu/site/?page_id=5&amp;preview=true">Draft</a>
     <a href="https://www-staging.example.edu/site/?page_id=7&amp;preview=true">Draft two</a>
     <a href="https://example.org/search?q=maps">Search with a query</a>
     <img src="/site/files/Screenshot-2026-10-17-at-2.00.23 PM.png" alt="shot">
     <img src="/site/files/ok.png" srcset="/site/files/ok-300x300.png 300w">
     <a href="https://www-staging.example.edu/old/files/report.pdf">Old report</a>
     <a href="https://example.org/hotel">Hotel</a> <a href="https://example.org/busy">Busy</a>
     <a href="https://example.org/down">Down</a> <a href="https://example.org/typo">Typo</a>
     <a href="mailto:someone@example.org">Write to us</a> <a href="tel:+15555550100">Call</a></p>
  <div class="wp-block-query"><a href="https://example.org/listing-gone">A post</a></div>
</article></main>
<aside class="sidebar"><div class="widget widget_text"><a href="https://example.org/widget-gone">Widget link</a></div></aside>
<footer role="contentinfo"><div class="site-info"><a href="https://example.org/footer-gone">Theme credit</a></div></footer>
</body></html>"""


class FakeChecker(L.Checker):
    RECHECK = {
        "https://example.org/works-now": L.Result("ok", 200),
        "https://example.org/form": L.Result("login", 401, "asks for a sign-in (401)"),
        "https://example.org/hotel": L.Result("blocked", 403),
        "https://example.org/busy": L.Result("blocked", 429),
        "https://example.org/down": L.Result("unreachable", 0, "timed out"),
        "https://example.org/typo": L.Result("dns", 0),
        "https://example.org/disallowed": L.Result("robots", 0),
        "https://www-staging.example.edu/site/files/Screenshot-2026-10-17-at-2.00.23 PM.png": L.Result("ok", 200),
        "https://www-staging.example.edu/site/exists/": L.Result("ok", 200),
        "https://www.example.edu/old/files/report.pdf": L.Result("ok", 200),
        "https://example.org/search?q=maps": L.Result("ok", 200),
    }

    def recheck(self, url):
        return self.RECHECK.get(url, L.Result("gone", 404))

    def fetch_page(self, page):
        return HTML if page == PAGE else "<html></html>"


ctx = L.Context(PROFILE)
site = L.Site(S, PROFILE)


# A second run the same day gets its own folder, and the PDF check its own files, so the
# first run's report survives for comparison.
import sclib, datetime as _dt
from sclib import pdf as P
_home = tempfile.mkdtemp()
_old_home = os.environ.get("HOME")
os.environ["HOME"] = _home
try:
    first = sclib.run_folder("checkups", "dept-2026-12-08")
    os.makedirs(first)
    check(sclib.run_folder("checkups", "dept-2026-12-08") == first, "an empty folder was not reused")
    open(os.path.join(first, "findings.json"), "w").close()
    second = sclib.run_folder("checkups", "dept-2026-12-08")
    check(second == first + "-2", "a second run the same day would write into the first run's folder: %s" % second)
    os.makedirs(second)
    open(os.path.join(second, "findings.json"), "w").close()
    check(sclib.run_folder("checkups", "dept-2026-12-08") == first + "-3", "a third run did not get -3")
    _pdfs = os.path.join(_home, "pdfs")
    _two = [P.triage(b"%PDF-1.4\nnot really a pdf", n, n) for n in ("a.pdf", "b.pdf")]
    r1 = P.write_reports(_two, _pdfs, date=_dt.date(2026, 12, 8))
    r2 = P.write_reports(_two, _pdfs, date=_dt.date(2026, 12, 8))
    check(r1["report"] != r2["report"] and os.path.exists(r1["report"]),
          "a second PDF check the same day overwrote the first one's report")
finally:
    os.environ["HOME"] = _old_home
    shutil.rmtree(_home, ignore_errors=True)

# Link results come one at a time: the second link on a host is not reached until the caller
# has seen the first, so a long list on one host never freezes the progress count.
import threading as _th
_seen_first = _th.Event()
_waited = []
def _slow(u):
    if u.endswith("/two"):
        _waited.append(_seen_first.wait(3))
    return u
_got = []
for _u, _r in L.by_host(["https://a.example/one", "https://a.example/two", "https://b.example/x"], _slow):
    _got.append(_u)
    if _u.endswith("/one"):
        _seen_first.set()
check(_waited == [True] and sorted(_got) == ["https://a.example/one", "https://a.example/two", "https://b.example/x"],
      "a host's link results were held back until its whole list was checked")
def _boom(u):
    raise RuntimeError("check failed")
try:
    list(L.by_host(["https://a.example/one"], _boom))
    check(False, "a link check that raised was not passed on")
except RuntimeError:
    pass


def decide(url, text="link", status="404 not found"):
    item = {"url": url, "page": PAGE, "text": text, "status": status, "redirect": ""}
    return L.decide(item, site, FakeChecker(site, None, ctx.tables))


def first(url, **kw):
    return decide(url, **kw)[0]


# --- what is not broken is never reported as broken
r = first("https://example.org/works-now", status="The request timed out.")
check(r["bucket"] == L.DROP and r["problem"].startswith("Works on a second check"),
      "a link that works on the second check was not dropped as such: %r" % r["problem"])
r = first("https://example.org/form", status="401 unauthorized")
check(r["bucket"] == L.SKIP and "Could not check (sign-in)" in r["problem"],
      "a sign-in link was not reported as could not check (sign-in): %s %r" % (r["bucket"], r["problem"]))
r = first("https://example.org/disallowed")
check(r["bucket"] == L.SKIP and "robots.txt" in r["problem"], "a robots.txt address was not set aside")
cut = first("https://www-staging.example.edu/site/files/Screenshot-2026-10-17-at-2.00.23", text="[alt]: shot")
check(cut["bucket"] == L.DROP and "shortened" in cut["problem"],
      "an address a crawler cut at U+202F was not recognized: %r" % cut["problem"])
stripped = first("https://example.org/search")
check(stripped["bucket"] == L.DROP and "shortened" in stripped["problem"],
      "a link a crawler reported without its query string was not matched to the working link on the page")
check(first("https://example.org/empty", text="")["bucket"] == L.DROP, "an empty link was not dropped")
check(first("https://example.org/not-on-the-page")["bucket"] == L.DROP, "a link no longer on the page was not dropped")
check(first("https://www.example.edu/site/exists/")["bucket"] == L.DROP,
      "a link to the site's published address whose page exists on the copy was not dropped")
for url, why in (("https://example.org/hotel", "refused"), ("https://example.org/busy", "too often"),
                 ("https://example.org/down", "did not answer in time")):
    r = first(url)
    check(r["bucket"] == L.CHECK and why in r["problem"],
          "%s went to %s (%r), not to check yourself" % (url, r["bucket"], r["problem"]))

# --- theme output goes to the web team, not the editor
for url, what in (("https://example.org/footer-gone", "footer outside a menu"),
                  ("https://www-staging.example.edu/site/theme-logo-target/", "header"),
                  ("https://example.org/listing-gone", "generated listing"),
                  ("https://www-staging.example.edu/a.css", "style sheet link")):
    r = first(url)
    check(r["bucket"] == L.TEAM, "a broken link in the %s went to %s, not the web team" % (what, r["bucket"]))
check(first("https://www-staging.example.edu/site/files/ok-300x300.png", text="[alt]: ")["bucket"] == L.TEAM,
      "a srcset-only image size was not sent to the web team")

# --- real problems reach the editor, with where they are
for url, where in (("https://example.org/gone", "Page content"), ("https://example.org/menu-gone", "Navigation menu"),
                   ("https://example.org/widget-gone", "Widget"), ("https://example.org/banner-gone", "Page banner")):
    r = first(url)
    check(r["bucket"] == L.FIX and r["where"] == where,
          "%s: expected a fix row in %r, got %s in %r" % (url, where, r["bucket"], r["where"]))
r = first("https://example.org/gone")
check(r["problem"] == "The page was not found (404)." and "HTTP" not in r["problem"] + r["fix"],
      "a 404 is not described in plain words: %r" % r["problem"])
check("menu" in first("https://example.org/menu-gone")["fix"].lower(), "a menu link's fix does not say where menus are edited")
nested = first("https://example.org/nested", text="")
check(nested["bucket"] == L.FIX and nested["text"] == "Nested words",
      "link text inside a span was not read from the page: %r" % nested.get("text"))
pic = first("https://example.org/picture", text="")
check(pic["bucket"] == L.FIX and pic["text"] == "A linked image with no text",
      "a link around an image with no alt text was treated as invisible: %s %r" % (pic["bucket"], pic["text"]))
check(first("https://example.org/labeled", text="")["text"] == "Annual report", "an aria-label was not used as link text")
typo = first("https://example.org/typo")
check(typo["bucket"] == L.FIX and "does not exist" in typo["problem"] and "typo" in typo["fix"],
      "a host that does not exist was not reported with the typo hint")
draft = first("https://www.example.edu/site/?page_id=5&preview=true")
check(draft["bucket"] == L.FIX and draft["problem"] == L.DRAFT_PROBLEM, "a draft preview link was misread")
draft2 = first("https://www-staging.example.edu/site/?page_id=7&preview=true")
check(draft2["bucket"] == L.FIX and draft2["problem"] == L.DRAFT_PROBLEM,
      "a draft preview on the checked copy was misread: %r" % draft2["problem"])
old = first("https://www-staging.example.edu/old/files/report.pdf")
check(old["bucket"] == L.FIX and "https://www.example.edu/old/files/report.pdf" in old["problem"]
      and old["fix"].startswith("Change the link to the live address"),
      "a link to another site's working copy was not pointed at the live address: %r" % old["problem"])

# --- the page is read past a bare <![endif]--> (HTMLParser.feed() stops there on Python 3.9)
found = FakeChecker(site, None, ctx.tables).page_links(PAGE)
check(any(f.url == "https://example.org/footer-gone" for f in found),
      "page reading stopped at <![endif]--> and missed the rest of the page")
check(not any(f.url.startswith(("mailto:", "tel:")) for f in found), "a mailto or tel address was collected as a link")

# --- addresses: which pages to read, and what a draft preview is
START = "https://www.example.edu/dept/"
check(L.page_address(START + "a/?utm_source=x&fbclid=1&gclid=2&mc_cid=3&mc_eid=4#top", START) == START + "a/",
      "tracking parameters were not removed from a page address")
check(L.page_address(START + "a/?month=3&utm_medium=email", START) == START + "a/?month=3",
      "a query string that selects a page was not kept")
check(L.page_address("https://www.example.edu/other/", START) is None and
      L.page_address("https://elsewhere.example.org/dept/", START) is None, "a page outside the start path would be read")
check(L.page_address(START + "files/handbook.pdf", START) is None, "a file would be read as a page")
P = urllib.parse.urlsplit
check(L.is_draft_preview(P("https://x.example/?page_id=5&preview=true")) and
      L.is_draft_preview(P("https://x.example/?preview=true")) and
      not L.is_draft_preview(P("https://x.example/preview/?page=2")), "draft preview detection is wrong")
check(L.on_many_pages(10, 0) and L.on_many_pages(3, 6) and not L.on_many_pages(2, 3) and not L.on_many_pages(3, 40),
      "the many-pages rule changed")

# --- failures are classified without leaving this computer
F = L.Fetcher._failure
check(F(urllib.error.URLError(socket.gaierror(8, "unknown")), [], "u").state == "dns", "a failed name lookup is not dns")
check(F(urllib.error.URLError(socket.timeout("timed out")), [], "u") == L.Result("unreachable", 0, "timed out", (), "u"),
      "a timeout is not unreachable")
check(F(ConnectionRefusedError(61, "refused"), [], "u").state == "unreachable", "a refused connection is not unreachable")
check([L.http_state(c) for c in (200, 301, 404, 410, 403, 429, 999, 500, 405)] ==
      ["ok", "ok", "gone", "gone", "blocked", "blocked", "blocked", "error", "error"], "status codes are classified wrongly")
for state in ("blocked", "error", "unreachable", "tls"):
    check(state in L.UNSURE and state not in L.BROKEN, "%s would be reported as broken" % state)

# --- lost connection: many "no such site" answers are not evidence of broken links
chk = L.Checker(L.Site("http://127.0.0.1/"))
chk._urls = {"https://h%d.example/x" % n: L.Result("dns", 0) for n in range(6)}
check(chk.network_down(), "six hosts failing name lookup at once was not seen as a lost connection")
chk.distrust_dns()
check(all(r.state == "unreachable" for r in chk._urls.values()), "name-lookup failures were kept as broken after a lost connection")
chk._urls = dict({"https://h%d.example/x" % n: L.Result("ok", 200) for n in range(20)}, **{"https://typo.example/": L.Result("dns", 0)})
check(not chk.network_down(), "one misspelled host among many working ones was taken for a lost connection")

# --- a CSV from another crawler: its headings are read, working rows and mail links skipped
tmp = tempfile.mkdtemp()
other = os.path.join(tmp, "other.csv")
with open(other, "w", newline="", encoding="utf-8") as fh:
    w = csv.writer(fh)
    w.writerow(["Source", "Destination", "Anchor", "Status Code", "Status"])
    w.writerow([PAGE, "https://example.org/gone", "", "404", "Not Found"])
    w.writerow([PAGE, "https://example.org/gone", "Gone page", "404", "Not Found"])
    w.writerow([PAGE, "https://example.org/fine", "Fine", "200", "OK"])
    w.writerow([PAGE, "mailto:someone@example.org", "Write", "0", "Unknown"])
rows = L.read_csv(other)
items = L.flagged_items(rows)
check(len(items) == 1 and items[0]["url"] == "https://example.org/gone" and items[0]["page"] == PAGE
      and items[0]["text"] == "Gone page" and items[0]["status"] == "404 Not Found",
      "another crawler's CSV was not read: %r" % items)

# --- end to end on a crawler's bad-links CSV: the outputs open, sections as expected, nothing dropped leaks
bad_csv = os.path.join(tmp, "bad-links.csv")
flagged = [("404 not found", "https://example.org/gone", "Gone page"),
           ("The request timed out.", "https://example.org/works-now", "Slow"),
           ("401 unauthorized", "https://example.org/form", "Form"),
           ("403 forbidden", "https://example.org/hotel", "Hotel"),
           ("404 not found", "https://example.org/footer-gone", "Theme credit")]
with open(bad_csv, "w", encoding="utf-8") as fh:
    fh.write('"status","url","link text","redirect","On page"\n')
    for st, u, t in flagged:
        fh.write('"%s","%s","%s","","%s"\n' % (st, u, t, PAGE))
items = L.reduce_items(L.flagged_items(L.read_csv(bad_csv)), site, FakeChecker(site, None, ctx.tables))
import datetime
summary = {"date": datetime.date(2026, 11, 27), "source": "csv", "flagged": 5}
with contextlib.redirect_stdout(io.StringIO()):
    paths, org = L.write_reports(ctx, site, items, summary, os.path.join(tmp, "out"), print)
book = zipfile.ZipFile(paths["workbook"])
names = re.findall(r'<sheet name="([^"]+)"', book.read("xl/workbook.xml").decode())
check(names == ["Start here", "Fix these", "Check yourself", "For your web team", "Not checked"],
      "workbook sheets wrong: %r" % names)
sheet = {n: book.read("xl/worksheets/sheet%d.xml" % (i + 1)).decode() for i, n in enumerate(names)}
check("example.org/gone" in sheet["Fix these"], "the real broken link is missing from the Fix these sheet")
for leaked in ("works-now", "example.org/form", "footer-gone", "example.org/hotel"):
    check(leaked not in sheet["Fix these"], "%s reached the Fix these sheet" % leaked)
check("works-now" not in " ".join(sheet.values()), "a link that works on the second check is in the workbook")
check("example.org/hotel" in sheet["Check yourself"] and "footer-gone" in sheet["For your web team"]
      and "example.org/form" in sheet["Not checked"], "a link is on the wrong sheet")
for n in book.namelist():
    if n.endswith(".xml") or n.endswith(".rels"):
        ET.fromstring(book.read(n))  # raises on malformed XML
check(any(n.startswith("xl/worksheets/_rels/") for n in book.namelist()), "hyperlinks were not written")
with open(paths["report"], encoding="utf-8") as fh:
    page = fh.read()
check("another tool exported" in page, "a report from a CSV does not say its link list came from another tool")

# --- a run that finds nothing still says what it did not check, and does not call the site clean
with contextlib.redirect_stdout(io.StringIO()):
    paths, org = L.write_reports(ctx, site, [], dict(summary, source="crawl", pages=3, links=40), os.path.join(tmp, "none"), print)
with open(paths["report"], encoding="utf-8") as fh:
    page = fh.read()
check("no broken links" not in page.lower() and "does not mean the site has none" in page,
      "a report with nothing found claims the site has no broken links")
check("does not run scripts" in page and "signing in" in page, "a report with nothing found does not say what was not checked")
shutil.rmtree(tmp, ignore_errors=True)


# ------------------------------------------------------------------ part two: a real crawl of a local site

class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, route):
        http.server.ThreadingHTTPServer.__init__(self, ("127.0.0.1", 0), Handler)
        self.route, self.log, self.hits = route, [], collections.Counter()
        self.guard, self.active, self.peak = threading.Lock(), 0, 0
        self.base = "http://127.0.0.1:%d" % self.server_address[1]
        threading.Thread(target=self.serve_forever, daemon=True).start()

    def paths(self, method=None):
        return [p for m, p, _ua, _t in self.log if method in (None, m)]


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        self.answer()

    def do_HEAD(self):
        self.answer()

    def do_POST(self):
        self.answer()

    def answer(self):
        srv = self.server
        with srv.guard:
            srv.active += 1
            srv.peak = max(srv.peak, srv.active)
            srv.log.append((self.command, self.path, self.headers.get("User-Agent", ""), time.perf_counter()))
            srv.hits[self.path] += 1
            nth = srv.hits[self.path]
        try:
            time.sleep(0.003)  # long enough that two requests at once would overlap
            status, headers, text = srv.route(self, nth)
            data = text.encode("utf-8")
            self.send_response(status)
            for k, v in headers.items():
                self.send_header(k, v)
            self.send_header("Content-Length", str(len(data)))
        finally:
            # Counted as finished before the first byte goes out. A client that has the whole
            # answer may send its next request before this thread runs again, and that is one
            # request after another, not two at once.
            with srv.guard:
                srv.active -= 1
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)


def html(body, status=200):
    return status, {"Content-Type": "text/html; charset=utf-8"}, body


def redirect(to, status=302):
    return status, {"Location": to}, ""


def other_sites(h, nth):
    ua, path = h.headers.get("User-Agent", ""), h.path
    if path == "/blocked":
        return html("Forbidden", 403) if "site-optimization" in ua else html("<html>Profile</html>")
    if path == "/members":
        return redirect("/login?next=/members")
    if path == "/no-head":
        return html("", 405) if h.command == "HEAD" else html("<html>Works with GET</html>")
    if path == "/flaky":
        return html("Bad gateway", 502) if nth <= 2 else html("<html>Back up</html>")
    if path == "/error":
        return html("Server error", 500)
    if path in ("/chain1", "/chain2", "/chain3"):
        return redirect({"/chain1": "/chain2", "/chain2": "/chain3", "/chain3": "/fine"}[path], 301)
    if path in ("/fine", "/login?next=/members"):
        return html("<html>Fine</html>")
    return html("Not found", 404)


EXT = Server(other_sites)

PAGE_HTML = """<!doctype html><html lang="en"><head><meta charset="utf-8"><title>%(title)s</title>
<link rel="canonical" href="%(canonical)s">
<!--[if lt IE 9]><script src="/ie.js"></script><![endif]-->
</head><body>
<header role="banner"><nav aria-label="Main"><ul class="menu">
<li class="menu-item"><a href="/">Home</a></li><li class="menu-item"><a href="/about/">About</a></li>
<li class="menu-item"><a href="/staff/">Staff</a></li><li class="menu-item"><a href="/cal/">Calendar</a></li>
<li class="menu-item"><a href="/missing/">Old page</a></li></ul></nav></header>
<main><article><h1 class="entry-title">%(title)s</h1><div class="entry-content">%(body)s</div></article></main>
<aside><div class="widget widget_text"><a href="%(ext)s/widget-gone">Partner site</a></div></aside>
<footer role="contentinfo"><p><a href="/footer-gone/">Site credits</a></p></footer>
</body></html>"""

HOME = """
<p>Read <a href="/about/">about the department</a>, <a href="/about/#team">meet the team</a> or see the
<a href="/about/?utm_source=newsletter&amp;utm_medium=email">newsletter link</a>.</p>
<p>Start with <a href="/missing/">our old handbook</a>, then the <a href="/docs/report/">annual report</a> and
<a href="/docs/report/?version=2019">the 2019 report</a>. Use the <a href="/lookup/?id=7">course lookup</a>.</p>
<p><a href="/private/">Staff notes</a> <a href="/intranet/">Intranet</a> <a href="/loop-a/">Loop</a>
<a href="/moved/">Moved page</a> <a href="/?page_id=5&amp;preview=true">New programs page</a>
<a href="/empty-target/"></a> <a href="/uploads/gone-scaled.jpeg"></a></p>
<p><img src="/media/gone.png" alt="Campus map"> <img src="/media/ok.gif" alt=""></p>
<p><a href="mailto:office@example.org">Email the office</a> <a href="tel:+15555550100">Call us</a>
<a href="#top">Back to top</a></p>
<p><a href="%(ext)s/fine">A partner</a> <a href="%(ext)s/gone">A partner that closed</a>
<a href="%(ext)s/blocked">Our profile</a> <a href="%(ext)s/members">Members area</a>
<a href="%(ext)s/no-head">Picky server</a> <a href="%(ext)s/flaky">Flaky server</a>
<a href="%(ext)s/error">Failing server</a> <a href="%(ext)s/chain1">Long way round</a></p>
<p><iframe src="%(ext)s/embed-gone" title="Campus tour video"></iframe></p>
<form action="/submit/" method="post"><input name="q"><button>Send</button></form>
"""
PAGES = {
    "/": ("Home", HOME),
    "/about/": ("About", '<p>Back to the <a href="/">home page</a>. Meet the <a href="/staff/">staff</a>. '
                         'Read <a href="/history/?nb=1">how we began</a>.</p>'),
    "/staff/": ("Staff", '<p>Our staff and <a href="/old-history/">our history</a>.</p>'),
    "/history/": ("History", '<p>The <a href="/history-gone/">founding letter</a>.</p>'),
    "/cal/": ("Calendar", "<p>%s</p>" % " ".join('<a href="/cal/?month=%d">Month %d</a>' % (m, m) for m in range(1, 9))),
    "/docs/report/": ("Annual report", "<p>The report.</p>"),
    "/lookup/?id=7": ("Course lookup", "<p>Courses.</p>"),
    "/slow/": ("Slow", '<p><a href="/slow/busy/">Busy page</a></p>'),
    "/slow/busy/": ("Busy", "<p>Busy.</p>"),
}
for m in range(1, 9):
    PAGES["/cal/?month=%d" % m] = ("Month %d" % m, "<p>Events.</p>")


def the_site(h, nth):
    path = h.path.split("?")[0] if "utm_" in h.path else h.path  # campaign parameters do not change the page
    if path == "/robots.txt":
        return 200, {"Content-Type": "text/plain"}, "User-agent: *\nDisallow: /private/\n"
    if path == "/slow/busy/" and nth == 1:
        return 429, {"Retry-After": "0", "Content-Type": "text/html"}, "Slow down"
    if path == "/loop-a/":
        return redirect("/loop-b/")
    if path == "/loop-b/":
        return redirect("/loop-a/")
    if path == "/moved/":
        return redirect("/about/", 301)
    if path == "/old-history/":
        return redirect("/history/", 301)
    if path == "/intranet/":
        return redirect("/wp-login.php?redirect_to=%2Fintranet%2F")
    if path.startswith("/wp-login.php"):
        return html("<html><form>Sign in</form></html>")
    if path == "/?page_id=5&preview=true":
        return html("Sorry, you are not allowed to preview drafts.", 403)
    if path == "/media/ok.gif":
        return 200, {"Content-Type": "image/gif"}, "GIF89a"
    if path == "/history/?nb=1":   # WordPress answers ?nb=1 with the page itself, canonical link and all
        path = "/history/"
    if path in PAGES:
        title, body = PAGES[path]
        if path.startswith("/slow/"):
            return html("<html><body><main>%s</main></body></html>" % body)
        return html(PAGE_HTML % {"title": title, "body": body % {"ext": EXT.base} if path == "/" else body, "ext": EXT.base,
                                 "canonical": path})
    return html("<html><body><h1>Page not found</h1></body></html>", 404)


SITE = Server(the_site)
BASE = SITE.base + "/"

# Every connection and name lookup the tool makes is recorded, and anything that is not this
# computer is refused, so a mistake here cannot send a request to a real site.
contacted, real_connect, real_lookup = set(), socket.socket.connect, socket.getaddrinfo


def guarded_connect(sock, address):
    host = address[0] if isinstance(address, tuple) else str(address)
    contacted.add(host)
    if host != "127.0.0.1":
        raise OSError("the test refused a connection to %s" % host)
    return real_connect(sock, address)


def guarded_lookup(host, *args, **kw):
    contacted.add(host if isinstance(host, str) else str(host))
    if host != "127.0.0.1":
        raise socket.gaierror(8, "the test refused to look up %s" % host)
    return real_lookup(host, *args, **kw)


socket.socket.connect, socket.getaddrinfo = guarded_connect, guarded_lookup
L.Checker.retry_wait = 0.05
work = tempfile.mkdtemp()
out = os.path.join(work, "scan")


def run(argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = L.main(argv)
    return rc, buf.getvalue()


t0 = time.time()
rc, said = run(["scan", BASE, "--out", out, "--delay", "0", "--external-delay", "0", "--profile", "none"])
took = time.time() - t0
check(rc == 0, "scan did not finish: %s" % said[-300:])
files = sorted(os.listdir(out))
check(len([f for f in files if f.endswith("-broken-links-%s.html" % datetime.date.today().isoformat())]) == 1
      and len([f for f in files if f.endswith(".xlsx")]) == 1 and "links.json" in files
      and len([f for f in files if f.endswith(".csv")]) == 1, "scan outputs missing: %r" % files)
with open(os.path.join(out, "links.json"), encoding="utf-8") as fh:
    J = json.load(fh)
with open(os.path.join(out, [f for f in files if f.endswith(".html")][0]), encoding="utf-8") as fh:
    REPORT = fh.read()
with open(os.path.join(out, [f for f in files if f.endswith(".csv")][0]), newline="", encoding="utf-8-sig") as fh:
    CSV = list(csv.DictReader(fh))
with open(os.path.join(out, "crawl-summary.json"), encoding="utf-8") as fh:
    CRAWL = json.load(fh)

fix = {(r["url"], r["where"]): r for r in J["fix"]}
once = {(r["url"], r["where"]): r for r in J["fix_once"]}
yourself = {r["url"]: r for r in J["check_yourself"]}
team = {r["url"]: r for r in J["web_team"]}
skipped = {r["url"]: r for r in J["not_checked_links"]}
dropped = {r["url"]: r for r in J["dropped"]}
reported = set(u for u, _w in fix) | set(u for u, _w in once) | set(yourself) | set(team)
pages_read = J["pages_read"]


def nowhere(url, what):
    check(url not in reported and url not in skipped, "%s was reported: %s" % (what, url))


# --- a working link is not reported; a 404 in page content is, where it is
nowhere(BASE + "about/", "a working internal link")
r = fix.get((BASE + "missing/", "Page content"))
check(r is not None and r["page"] == BASE and r["text"] == "our old handbook" and r["problem"] == "The page was not found (404).",
      "the 404 in the home page's content is not in Fix these: %r" % r)
# --- the same 404 in the menu on every page is one row, fixed once
r = once.get((BASE + "missing/", "Navigation menu"))
check(r is not None and r["pages"] == pages_read and r["fix"].startswith("One edit fixes all %d pages" % pages_read),
      "the menu's broken link is not one site-wide row: %r" % r)
check(len([1 for u, _w in fix if u == BASE + "missing/"]) == 1 and len([1 for u, _w in once if u == BASE + "missing/"]) == 1,
      "the broken menu link is listed more than once, or page by page")
r = once.get((EXT.base + "/widget-gone", "Widget"))
check(r is not None and r["pages"] == pages_read, "a broken link in a widget on every page is not one site-wide row")
# --- a link whose query string makes it fail is caught; the same path without it is fine
check((BASE + "docs/report/?version=2019", "Page content") in fix, "a link that 404s only with its query string was missed")
nowhere(BASE + "docs/report/", "the working page behind a broken query-string link")
# --- robots.txt: the disallowed address is never requested, and the report says so
check(not [p for p in SITE.paths() if p.startswith("/private")], "an address robots.txt disallows was requested")
check(BASE + "private/" in skipped and "robots.txt" in skipped[BASE + "private/"]["problem"]
      and BASE + "private/" not in reported, "the robots.txt address is not listed as not checked")
# --- redirects: a loop is broken, a redirect that arrives is not
r = fix.get((BASE + "loop-a/", "Page content"))
check(r is not None and "redirects in a loop" in r["problem"], "a redirect loop was not reported: %r" % r)
check(len([p for p in SITE.paths() if p.startswith("/loop-")]) <= 12, "a redirect loop was followed too many times")
nowhere(BASE + "moved/", "a redirect to a working page")
nowhere(EXT.base + "/chain1", "a chain of redirects that ends at a working page")
# --- a site that refuses the tool is something to check yourself, never broken
check(EXT.base + "/blocked" in yourself and "refused the automated check (403)" in yourself[EXT.base + "/blocked"]["problem"],
      "a link that answers 403 to the tool is not in Check these yourself")
check(not [1 for u, _w in list(fix) + list(once) if u == EXT.base + "/blocked"] and EXT.base + "/blocked" not in team,
      "a link that answers 403 to the tool was reported as broken")
check(EXT.base + "/error" in yourself, "a link that answers 500 twice is not in Check these yourself")
# --- a WordPress draft preview is named as one, though it answers 403
r = fix.get((BASE + "?page_id=5&preview=true", "Page content"))
check(r is not None and r["problem"] == L.DRAFT_PROBLEM, "the draft preview link was not reported as one: %r" % r)
# --- a broken image and a broken embed
r = fix.get((BASE + "media/gone.png", "Page content"))
check(r is not None and r["thing"] == "image" and r["text"] == "Image: Campus map" and r["fix"].startswith("Replace the image")
      and r["problem"] == "The image was not found (404).", "the broken image was not reported as an image: %r" % r)
nowhere(BASE + "media/ok.gif", "a working image")
r = fix.get((EXT.base + "/embed-gone", "Page content"))
check(r is not None and r["thing"] == "embed" and r["text"] == "Embedded frame: Campus tour video",
      "the broken embedded frame was not reported: %r" % r)
# --- mail and phone links are not links to check
everything = json.dumps(J) + REPORT + json.dumps(CSV)
check("mailto:" not in everything and "tel:" not in everything, "a mailto or tel link was checked")
# --- other sites: a real 404, a sign-in, a server that rejects HEAD, one that fails once
check((EXT.base + "/gone", "Page content") in fix, "a broken link to another site was missed")
r = skipped.get(EXT.base + "/members")
check(r is not None and "Could not check (sign-in)" in r["problem"] and EXT.base + "/members" not in reported,
      "a link that leads to a sign-in page was not reported as could not check (sign-in)")
r = skipped.get(BASE + "intranet/")
check(r is not None and "Could not check (sign-in)" in r["problem"], "a page of the site behind a sign-in was reported as broken")
check(any(p["url"] == BASE + "intranet/" and p["note"] == "could not check (sign-in)" for p in CRAWL["page_list"]),
      "the crawl did not record the sign-in page as could not check (sign-in)")
nowhere(EXT.base + "/no-head", "a link whose server rejects HEAD but answers GET")
check(EXT.paths("HEAD").count("/no-head") == 1 and EXT.paths("GET").count("/no-head") == 1,
      "HEAD was not tried first with one GET after it: %r" % [m for m, p, _u, _t in EXT.log if p == "/no-head"])
check(EXT.paths("GET").count("/fine") == 0, "a link that answers HEAD was also fetched with GET")
check(EXT.base + "/flaky" in dropped and dropped[EXT.base + "/flaky"]["reason"].startswith("Works on a second check")
      and EXT.base + "/flaky" not in reported, "a link that failed once and then loaded was reported")
check(BASE + "empty-target/" in dropped and BASE + "empty-target/" not in reported, "an empty, invisible link was reported")
check(BASE + "uploads/gone-scaled.jpeg" in dropped and BASE + "uploads/gone-scaled.jpeg" not in reported,
      "an empty, invisible link to a file was reported")
# --- theme output: the footer link is one row for the web team
r = team.get(BASE + "footer-gone/")
check(r is not None and r["pages"] == pages_read and r["where"] == "Site footer" and "not found (404)" in r["what_is_wrong"],
      "the footer's broken link is not one row for the web team: %r" % r)
# --- every broken link was asked for twice
for path in ("/missing/", "/docs/report/?version=2019", "/media/gone.png"):
    check(SITE.hits[path] >= 2, "%s was reported after a single request" % path)
check(EXT.hits["/gone"] >= 2, "a broken link to another site was reported after a single request")

# --- the crawl: which pages were read
read = [p["url"] for p in CRAWL["page_list"]]
check(pages_read == 12, "expected 12 pages read, got %d: %r" % (pages_read, read))
check(not [u for u in read if "utm_" in u] and not [p for p in SITE.paths("GET") if "utm_" in p]
      and len([p for p in SITE.paths("HEAD") if "utm_" in p]) == 1,
      "a link with tracking parameters was read as another page, or was not checked as a link")
months = [u for u in read if "/cal/?month=" in u]
check(len(months) == 5 and CRAWL["variant_skips"] == 3, "query-string versions of one page were not capped at 5: %r" % months)
check(all(SITE.hits["/cal/?month=%d" % m] >= 1 for m in range(1, 9)), "a capped page address was not checked as a link")
check(not [m for m, p, _u, _t in SITE.log + EXT.log if m == "POST"] and "/submit/" not in SITE.paths(), "a form was submitted")
check(not [p for p in SITE.paths() if p.startswith("/ie.js")], "a script inside a comment was requested")

# --- politeness: who is asking, one request at a time, nothing off this computer
agents = {ua for _m, _p, ua, _t in SITE.log + EXT.log}
check(len(SITE.log) > 20 and len(EXT.log) > 8 and all("site-optimization" in ua for ua in agents),
      "a request did not name site-optimization in its user agent: %r" % agents)
check("/robots.txt" in SITE.paths() and "/robots.txt" not in EXT.paths(), "robots.txt was not read for the site")
check(SITE.peak == 1 and EXT.peak == 1, "a host got two requests at once (site %d, other %d)" % (SITE.peak, EXT.peak))
check(contacted == {"127.0.0.1"}, "the scan contacted another host: %r" % (contacted - {"127.0.0.1"}))

# --- a page reached through a redirect is named by where it ends up, never by the old address
on_pages = {r["On page"] for r in CSV}
check(BASE + "old-history/" not in on_pages and BASE + "history/" in on_pages,
      "a page was named by the address that redirects to it: %r" % sorted(p for p in on_pages if "history" in p))
# --- and one reached with a query string by its canonical address, read once
check(not [p for p in on_pages if "?nb=1" in p] and len([r for r in CSV if r["url"].endswith("/history-gone/")]) == 1,
      "a page reached as ?nb=1 was read as a page of its own: %r" % sorted(r["On page"] for r in CSV if r["url"].endswith("/history-gone/")))

# --- --max-pages counts pages read: missing pages and redirects requested on the way do not use it up
check(len(CRAWL["page_list"]) > pages_read, "the fixture site no longer has addresses that are not pages")
rc, said = run(["scan", BASE, "--out", os.path.join(work, "limit"), "--delay", "0", "--external-delay", "0",
                "--profile", "none", "--max-pages", str(pages_read)])
with open(os.path.join(work, "limit", "crawl-summary.json"), encoding="utf-8") as fh:
    LIMIT = json.load(fh)
# Addresses still queued when the limit is reached are counted as left: whether each is a page
# is not known until it is requested.
check(rc == 0 and LIMIT["pages"] == pages_read,
      "--max-pages %d read %d pages and left %d: %s" % (pages_read, LIMIT["pages"], LIMIT["left"], said[-300:]))

# --- the CSV has the columns reduce reads, one row per link and page
check(list(CSV[0].keys()) == L.CSV_COLUMNS and L.CSV_COLUMNS == ["status", "url", "link text", "redirect", "On page"],
      "the crawl CSV's columns changed: %r" % list(CSV[0].keys()))
status = {(r["url"], r["On page"]): r["status"] for r in CSV}
check(status.get((BASE + "missing/", BASE)) == "404 not found" and status.get((BASE + "about/", BASE)) == "200 ok"
      and status.get((BASE + "private/", BASE)) == "not checked: robots.txt"
      and status.get((EXT.base + "/blocked", BASE)) == "403 refused", "the crawl CSV's statuses are wrong")

# --- the report a person reads
for heading in ("<h1>Broken link check</h1>", "<h2>In short</h2>", ">Fix these</h2>", "<h2>Fix once</h2>",
                "<h2>Check these yourself</h2>", "<h2>For your web team</h2>", ">What was not checked</h2>"):
    check(heading in REPORT, "the report has no %s" % heading)
tables = re.findall(r"<table>.*?</table>", REPORT, re.S)
check(len(tables) >= 5 and all("<caption>" in t and '<th scope="col">' in t for t in tables),
      "a table in the report has no caption or column headers")
check('<html lang="en">' in REPORT and "<main>" in REPORT and "<title>Broken link check" in REPORT,
      "the report lacks a language, a main landmark or a title")
check("HTTP 4" not in REPORT and "The page was not found (404)." in REPORT, "the report does not use plain words for a 404")
check(chr(8212) not in REPORT and chr(8212) not in json.dumps(J, ensure_ascii=False), "the report uses an em dash")
for told in ("does not run scripts", "could not check (sign-in)", "robots.txt asks automated visitors to stay out",
             "after the question mark"):
    check(told in REPORT, "the report does not say what was not checked: %r" % told)
check("no broken links" not in REPORT.lower(), "the report claims the site has no broken links")
check("flaky" not in REPORT and "empty-target" not in REPORT, "a dropped link is in the report")
book = zipfile.ZipFile(os.path.join(out, [f for f in files if f.endswith(".xlsx")][0]))
names = re.findall(r'<sheet name="([^"]+)"', book.read("xl/workbook.xml").decode())
check(names == ["Start here", "Fix these", "Fix once", "Check yourself", "For your web team", "Not checked", "Pages read"],
      "workbook sheets wrong: %r" % names)
for n in book.namelist():
    if n.endswith(".xml") or n.endswith(".rels"):
        ET.fromstring(book.read(n))

# --- the page limit: what was left is counted and said, and reduce works on the crawl's own CSV
out2 = os.path.join(work, "capped")
rc, said = run(["crawl", BASE, "--out", out2, "--delay", "0", "--external-delay", "0", "--max-pages", "2", "--quiet"])
with open(os.path.join(out2, "crawl-summary.json"), encoding="utf-8") as fh:
    capped = json.load(fh)
check(rc == 0 and len(capped["page_list"]) == 2 and capped["left"] > 0, "the page limit was not kept: %r" % capped.get("left"))
check(not [f for f in os.listdir(out2) if f.endswith((".html", ".xlsx"))], "crawl wrote a report; it should write only the CSV")
rc, said = run(["reduce", os.path.join(out2, capped["csv"]), "--delay", "0", "--external-delay", "0", "--quiet"])
with open(os.path.join(out2, "links.json"), encoding="utf-8") as fh:
    J2 = json.load(fh)
with open(os.path.join(out2, [f for f in os.listdir(out2) if f.endswith(".html")][0]), encoding="utf-8") as fh:
    REPORT2 = fh.read()
check(rc == 0 and J2["site"] == BASE and J2["pages_not_read"] == capped["left"] and "found but not read" in REPORT2
      and "stops at 2 pages" in REPORT2, "the report does not say how many pages the limit left unread")
check(any(r["url"] == BASE + "missing/" and r["where"] == "Page content" for r in J2["fix"]),
      "reduce on the crawl's own CSV lost the broken link in the page content")

# --- the link limit: links past it are marked as not checked, and never as broken
out5 = os.path.join(work, "few-links")
rc, said = run(["crawl", BASE, "--out", out5, "--delay", "0", "--external-delay", "0", "--max-pages", "1", "--max-links", "4", "--quiet"])
with open(os.path.join(out5, "crawl-summary.json"), encoding="utf-8") as fh:
    few = json.load(fh)
past = [r for r in L.read_csv(os.path.join(out5, few["csv"])) if r["status"] == "not checked: over the link limit"]
check(rc == 0 and few["over_limit"] == few["links"] - 1 - 4 and len(past) == few["over_limit"]
      and not [i for i in L.flagged_items(past)], "the link limit was not kept: %r of %r" % (few["over_limit"], few["links"]))

# --- a start page that redirects out of the site stops the check with the address to use
try:
    rc = run(["scan", BASE + "moved/", "--out", os.path.join(work, "moved"), "--delay", "0", "--quiet"])[0]
except SystemExit as e:
    rc = e.code
check(isinstance(rc, str) and "about/" in rc and "Check the address it redirects to" in rc,
      "a start page that redirects elsewhere did not stop the check with a plain message: %r" % (rc,))

# --- reduce on a CSV another crawler exported, which had removed query strings
other = os.path.join(work, "other", "bad-links.csv")
os.makedirs(os.path.dirname(other))
with open(other, "w", encoding="utf-8") as fh:
    fh.write('"status","url","link text","redirect","On page"\n')
    for st, u, t in (("404 not found", BASE + "missing/", ""), ("The request timed out.", EXT.base + "/fine", "A partner"),
                     ("404 not found", BASE + "lookup/", "course lookup"), ("999 request denied", EXT.base + "/blocked", "")):
        fh.write('"%s","%s","%s","","%s"\n' % (st, u, t, BASE))
rc, said = run(["reduce", other, "--url", BASE, "--delay", "0", "--external-delay", "0", "--quiet"])
with open(os.path.join(os.path.dirname(other), "links.json"), encoding="utf-8") as fh:
    J3 = json.load(fh)
wheres = sorted(r["where"] for r in J3["fix"] if r["url"] == BASE + "missing/")
check(rc == 0 and J3["source"] == "csv" and wheres == ["Navigation menu", "Page content"],
      "reduce on another crawler's CSV did not find both places the link sits: %r" % wheres)
check(any(r["text"] == "our old handbook" for r in J3["fix"]), "link text missing from the CSV was not read from the page")
gone = {d["url"]: d["reason"] for d in J3["dropped"]}
check(gone.get(EXT.base + "/fine", "").startswith("Works on a second check") and "shortened" in gone.get(BASE + "lookup/", ""),
      "a timeout that now loads, or a link reported without its query string, was not dropped: %r" % gone)
check([r["url"] for r in J3["check_yourself"]] == [EXT.base + "/blocked"], "a refused link in the CSV is not in Check these yourself")
rc = 0
try:
    run(["reduce", other, "--quiet"])
except SystemExit as e:
    rc = e.code
check(isinstance(rc, str) and "--url" in rc, "reduce on another crawler's CSV without --url did not ask for the site address")

# --- a site that says "slow down" is given time, then read
out4 = os.path.join(work, "slow")
rc, said = run(["crawl", BASE + "slow/", "--out", out4, "--delay", "0", "--external-delay", "0", "--quiet"])
with open(os.path.join(out4, "crawl-summary.json"), encoding="utf-8") as fh:
    slow = json.load(fh)
busy = [t for _m, p, _u, t in SITE.log if p == "/slow/busy/"]
check(rc == 0 and [p["state"] for p in slow["page_list"]] == ["ok", "ok"] and len(busy) == 2 and busy[1] - busy[0] >= 0.9,
      "a 429 was not followed by a slower second request: %r" % [round(b - busy[0], 2) for b in busy])

# --- the wait between two requests to one host is kept
fetcher = L.Fetcher(BASE, None, site_gap=0.2, other_gap=0.2)
n = len(SITE.log)
for path in ("about/", "staff/", "cal/"):
    fetcher.fetch(BASE + path, "HEAD")
times = [t for _m, _p, _u, t in SITE.log[n:]]
check(len(times) == 3 and min(b - a for a, b in zip(times, times[1:])) >= 0.19,
      "requests to one host were closer together than the delay: %r" % [round(b - a, 3) for a, b in zip(times, times[1:])])
# A sleep that ends early (as it can on Windows) does not shorten the wait.
import sclib.crawl as _crawl
_real_sleep = _crawl.time.sleep
_crawl.time.sleep = lambda s: _real_sleep(s / 2)
try:
    _p, _starts = _crawl.Pacer(0.2), []
    for _ in range(3):
        _p.wait("https://one.example/")
        _starts.append(_crawl.time.perf_counter())
finally:
    _crawl.time.sleep = _real_sleep
# (Stamped just after wait() returns, so a few microseconds either way is noise.)
check(min(b - a for a, b in zip(_starts, _starts[1:])) >= 0.195,
      "a short sleep shortened the wait between requests: %r" % [round(b - a, 3) for a, b in zip(_starts, _starts[1:])])
# The pause counts from when the previous request ended, so a slow connection or answer does
# not bring the next request closer to it at the site.
_p = _crawl.Pacer(0.2)
with _p.request("https://one.example/a"):
    _real_sleep(0.3)
_ended = _crawl.time.perf_counter()
with _p.request("https://one.example/b"):
    _next = _crawl.time.perf_counter()
check(_next - _ended >= 0.2, "the pause was counted from the start of a slow request: %.3f s after it ended" % (_next - _ended))
check(L.Fetcher(BASE, web.Robots(BASE)).fetch(BASE + "private/x").state == "robots", "a fetch ignored robots.txt")
# --- a host that stops answering is not asked for every remaining link
dead = "http://127.0.0.1:1/"  # nothing listens on port 1
fetcher = L.Fetcher(BASE, None, site_gap=0, other_gap=0)
answers = [fetcher.fetch(dead + str(n), "HEAD") for n in range(5)]
check([a.state for a in answers] == ["unreachable"] * 5 and fetcher.requests["127.0.0.1:1"] == 3
      and answers[4].detail == "the site is not answering", "a silent host was asked again and again: %r"
      % fetcher.requests["127.0.0.1:1"])
fetcher.forgive()
fetcher.fetch(dead, "HEAD")
check(fetcher.requests["127.0.0.1:1"] == 4, "a silent host was not asked again before the second check")
check(L.Fetcher(BASE, web.Robots(BASE, ignore=True)).fetch(BASE + "about/").state == "ok", "--ignore-robots does not fetch")
# --- robots.txt wildcards (RFC 9309): `*` matches any run, `$` ends, longest rule wins, Allow wins a tie
wild = web.Robots(BASE, ignore=True)
wild.ignore = False
wild.parse("User-agent: SomeBot\nDisallow: /\n\nUser-agent: *\nDisallow: /*/calendar/?*\nDisallow: /*.pdf$\n"
           "Disallow: /private/\nAllow: /private/open/\nCrawl-delay: 4\n")
for url, expect in (("https://x.test/fitrec/calendar/?month=3", False), ("https://x.test/fitrec/calendar/", True),
                    ("https://x.test/a/b.pdf", False), ("https://x.test/a/b.pdf?x=1", True),
                    ("https://x.test/private/x", False), ("https://x.test/private/open/x", True),
                    ("https://x.test/robots.txt", True), ("https://x.test/", True)):
    check(wild.allowed(url) is expect, "robots.txt rule matched wrongly for %s" % url)
check(wild.delay == 4.0, "Crawl-delay of the * group was not read: %r" % wild.delay)
named = web.Robots(BASE, ignore=True)
named.ignore = False
named.parse("User-agent: *\nDisallow: /\n\nUser-agent: site-optimization\nDisallow: /nope/\n")
check(named.allowed("https://x.test/yes/") and not named.allowed("https://x.test/nope/"),
      "a group naming site-optimization did not replace the * group")

# --- a page that names its character set only in a <meta> tag is read in that set
latin = L.Result("ok", 200, "", (), "https://x.test/", ctype="text/html",
                 body='<html><head><meta charset="iso-8859-1"></head><body><a href="/caf\u00e9/">Caf\u00e9</a></body></html>'.encode("latin-1"))
check("/caf\u00e9/" in L.decode(latin), "a Latin-1 page declared in <meta> was read as UTF-8")
old = L.Result("ok", 200, "", (), "https://x.test/", ctype="text/html",
               body=b'<meta http-equiv="Content-Type" content="text/html; charset=windows-1252"><p>\x93quoted\x94</p>')
check("\u201cquoted\u201d" in L.decode(old), "an http-equiv charset was not used")

# --- a query string that selects a page is kept; tracking and reply links are not
check(web.clean_page_url("https://x.test/?page_id=12&utm_source=mail", "https://x.test/", keep_query=True)
      == "https://x.test/?page_id=12", "?page_id was dropped or a tracking parameter kept")
check(web.clean_page_url("https://x.test/news/a/?replytocom=5#respond", "https://x.test/", keep_query=True)
      == "https://x.test/news/a/", "a comment reply link was taken for another page")
check(web.normalize_url("https://x.test/events/?id=5", keep_query=True) == "https://x.test/events/?id=5",
      "one page's address lost its query string")
check(web.page_label("https://x.test/?page_id=12", "https://x.test/") == "?page_id=12", "a query page was labeled the home page")
qv = web.QueryVariants(limit=2)
check([qv.allow("https://x.test/cal/?m=%d" % m) for m in (1, 2, 3, 1)] == [True, True, False, True] and qv.skipped == 1,
      "query variants of one path were not capped")

# --- an Elementor widget wrapper is page content, not a WordPress widget
def kind_of(cls):
    for test, _where, kind in L.EDITABLE:
        if test("div", cls, ""):
            return kind
    return None
check(kind_of("elementor-widget elementor-widget-text-editor") != "widget", "elementor-widget was taken for a widget")
check(kind_of("widget widget_text") == "widget" and kind_of("widget_recent_entries") == "widget",
      "a WordPress widget was not recognized")

# --- a site address typed with capitals or an international name matches the links a browser reports
for typed, want in (("WWW.Example.EDU/dept", "https://www.example.edu/dept/"),
                    ("https://b\u00fccher.example/x/", "https://xn--bcher-kva.example/x/"),
                    ("http://LOCALHOST:8080/a", "http://localhost:8080/a/")):
    check(web.normalize_url(typed) == want, "%s normalized to %r, not %r" % (typed, web.normalize_url(typed), want))
check(web.in_site("https://www.example.edu/dept/about/", web.normalize_url("WWW.Example.EDU/dept")),
      "a link on a site typed in capitals was taken as outside it")

# --- a robots.txt that cannot be read: a server error or no answer closes the site after one
# retry (RFC 9309 section 2.3.1.4); a missing file allows everything
down = Server(lambda h, nth: (503, {"Content-Type": "text/plain"}, "busy"))
shut = web.Robots(down.base + "/")
check(shut.closed and "HTTP 503" in shut.closed and not shut.allowed(down.base + "/about/"),
      "a robots.txt server error did not close the site: %r" % shut.closed)
check(down.hits["/robots.txt"] == 2, "robots.txt was not asked again after a server error: %d" % down.hits["/robots.txt"])
fine, said = web.robots_pace(shut, per_page=1.0, faster=1)
check(not fine and said.startswith("Robots.txt could not be read") and "--ignore-robots" in said,
      "a closed site was not explained before the check: %r" % said)
check(L.Fetcher(down.base + "/", shut).fetch(down.base + "/about/").state == "robots",
      "a fetch went into a site whose robots.txt failed")
check(web.Robots(down.base + "/", ignore=True).allowed(down.base + "/about/"),
      "--ignore-robots did not open a site whose robots.txt failed")
down.shutdown()
missing = Server(lambda h, nth: (404, {"Content-Type": "text/plain"}, "no"))
gone = web.Robots(missing.base + "/")
check(not gone.closed and gone.allowed(missing.base + "/about/"), "a missing robots.txt closed the site")
missing.shutdown()
probe_sock = socket.socket()
probe_sock.bind(("127.0.0.1", 0))
dead = "http://127.0.0.1:%d/" % probe_sock.getsockname()[1]
probe_sock.close()
silent = web.Robots(dead, timeout=3)
check(silent.closed and "did not answer" in silent.closed, "no answer for robots.txt did not close the site: %r" % silent.closed)

# --- a robots.txt wait is reported, with the time it adds, before a check starts
slow = web.Robots(BASE, ignore=True)
slow.ignore, slow.loaded, slow.delay = False, True, 15.0
fine, said = web.robots_pace(slow, per_page=1.0, faster=1)
check(not fine and "15 seconds" in said and "about 38 minutes" in said and "about 1 hour 40 minutes" in said
      and "--delay 1" in said, "a 15-second Crawl-delay was not reported with its cost: %r" % said)
slow.delay = 3.0
check(web.robots_pace(slow, per_page=4.0, faster=2)[0], "a wait shorter than a page already takes was reported as slow")
slow.loaded = False
check(web.robots_pace(slow, per_page=1.0, faster=1)[0], "a site with no robots.txt was reported as slow")

# --- the script an editor is told to run finds the library and answers
script = os.path.join(ROOT, "skills", "broken-links", "scripts", "linkcheck.py")
done = subprocess.run([sys.executable, script, "preflight", BASE, "--profile", "none"], capture_output=True, text=True, timeout=60)
check(done.returncode == 0 and "The start page loads" in done.stdout and "robots.txt allows the check" in done.stdout,
      "preflight through the skill's script failed: %s %s" % (done.stdout[-200:], done.stderr[-200:]))

check(contacted == {"127.0.0.1"}, "a later step contacted another host: %r" % (contacted - {"127.0.0.1"}))
socket.socket.connect, socket.getaddrinfo = real_connect, real_lookup
SITE.shutdown()
EXT.shutdown()
shutil.rmtree(work, ignore_errors=True)
if os.environ.get("LINKS_TEST_TIMING"):
    print("  scan of the test site: %.2f s, %d requests" % (took, CRAWL["requests"]))
if bad:
    sys.exit(1)
print("  ok")
PY
