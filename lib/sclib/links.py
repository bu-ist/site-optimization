"""The broken-link engine: read a site's pages, check every link on them, check each failure a
second time, find where on its page each bad link sits, and write a report an editor can act on.

Every request is a GET or a HEAD made as a visitor who is not signed in. No form is submitted
and nothing on the site is changed. The check reads the HTML each page sends; it does not run
scripts.

Stages:
  crawl    read the pages inside the site, collect a[href], img[src] and iframe[src], and ask
           for each target once (HEAD, then GET when HEAD fails). Writes a CSV of every link.
  reduce   take the links a crawl flagged (this one's CSV, or a CSV exported by another
           crawler), ask for each again, drop what works, and sort the rest by what the
           person reading the report can do about it.

Commands (see main()):
  preflight URL   does the start page load for a visitor, and does robots.txt allow the check?
  scan URL        crawl, then reduce, then write the report
  crawl URL       crawl only and write the CSV
  reduce CSV      reduce a CSV and write the report
"""

import argparse
import collections
import concurrent.futures
import csv
import datetime
import http.client
import http.cookiejar
import json
import os
import queue
import re
import socket
import ssl
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from html import escape
from html.parser import HTMLParser

from . import VERSION, PROJECT_URL, run_folder
from . import checkup as ck
from . import crawl as web
from . import profiles
from .xlsx import Link, Styled, write_xlsx, quote_url, TITLE, BOLD

FIX, CHECK, TEAM, SKIP, DROP = "fix", "check", "team", "not-checked", "dropped"

# What a second request can say about a link. Only the BROKEN states are reported as broken:
# the address answered "not there", has no site behind it, or never stops redirecting. The
# UNSURE states mean the check was refused or got no clear answer, which says nothing about
# what a person with a browser would see.
BROKEN = ("gone", "dns", "loop", "malformed")
UNSURE = ("blocked", "error", "unreachable", "tls")
REFUSED = (403, 429, 999)

REDIRECTS = (301, 302, 303, 307, 308)
MAX_HOPS = 20          # browsers give up at about this many redirects
PAGE_BYTES = 3 << 20   # how much of a page is read for its links
CSV_COLUMNS = ["status", "url", "link text", "redirect", "On page"]

TRACKING = web.TRACKING
MAX_QUERY_VARIANTS = web.MAX_QUERY_VARIANTS
# Sign-in addresses beyond the ones crawl.py knows, for links that leave the site.
LOGIN_MORE = (r"shib\.|shibboleth|weblogin|[/.]log-?in\b|[/.]sign-?in\b|/sso\b|/cas/|servicelogin")
# Spaces a crawler may stop an address at. macOS puts U+202F before AM/PM in screenshot names.
SPECIAL_SPACES = (" ", " ", " ")

# Where a link sits, from markup that does not depend on the theme. The same tables as
# page-checks.js: a profile's rules first, then markup WordPress core writes under any theme,
# then HTML5 landmarks and ARIA roles. The innermost match wins within a table.
# kind: content | menu | widget | banner (an editor changes it), listing (generated from posts
# or events), template (theme or plugin output), unknown.
EDITABLE = [
    (lambda tag, cls, role: re.search(r"\bmenu-item\b|\bwp-block-navigation", cls), "Navigation menu", "menu"),
    (lambda tag, cls, role: re.search(r"(?:^|\s)widget(?:\s|$)|\bwidget_|\bwp-block-widget", cls), "Widget", "widget"),
    (lambda tag, cls, role: re.search(r"\b(page-title|entry-title|wp-block-post-title|entry-meta|post-meta|"
                                      r"single-meta|meta|byline|posted-on)\b", cls),
     "Page title or post details", "template"),
    (lambda tag, cls, role: re.search(r"\bwp-block-query\b|\bwp-block-latest-posts\b|\bwp-block-rss\b", cls),
     "Generated listing", "listing"),
    (lambda tag, cls, role: re.search(r"\bentry-content\b|\bpost-content\b|\bwp-block-post-content\b", cls),
     "Page content", "content"),
]
LANDMARKS = [
    (lambda tag, cls, role: tag in ("main", "article") or role in ("main", "article"), "Page content", "content"),
    (lambda tag, cls, role: tag == "nav" or role == "navigation", "Navigation outside a menu", "template"),
    (lambda tag, cls, role: tag == "aside" or role == "complementary", "Sidebar outside a widget", "template"),
    (lambda tag, cls, role: tag == "header" or role == "banner", "Site header", "template"),
    (lambda tag, cls, role: tag == "footer" or role == "contentinfo", "Site footer", "template"),
]
THING = {"page": "page", "file": "file", "image": "image", "embed": "embedded page"}
DRAFT_PROBLEM = "Links to a preview of an unpublished draft, which visitors cannot open."
DRAFT_FIX = "Publish the page and link to its public address, or remove the link."
OPEN_IT = "Open the link yourself. If it loads, leave it. If it does not, change or remove the link."

CSS = ck.CSS + "td{overflow-wrap:anywhere}\n"
plural, long_date = ck.plural, ck.long_date

Result = collections.namedtuple("Result", "state code detail hops final ctype body retry_after")
Result.__new__.__defaults__ = (0, "", (), "", "", b"", None)
Placement = collections.namedtuple("Placement", "where kind attr tag url text image")


# ---------------------------------------------------------------- addresses

def strip_fragment(url):
    return urllib.parse.urldefrag(url).url


def request_address(url):
    """The address as a browser would send it: spaces and other characters percent-encoded,
    a host name in another script converted, what is already encoded left alone."""
    p = urllib.parse.urlsplit(quote_url(strip_fragment(url)))
    host = p.netloc
    if not host.isascii():
        host = host.encode("idna").decode("ascii")
    return urllib.parse.urlunsplit((p.scheme, host, p.path, p.query, ""))


def page_address(url, start, skip=web.SKIP_PATH):
    """The address to read as a page of this site, or None when the link is not one. Tracking
    parameters are removed so the same page is not read once per campaign link; any other
    query string stays, because it can select a different page."""
    url = strip_fragment(url)
    if not web.in_site(url, start):
        return None
    p, s = urllib.parse.urlsplit(url), urllib.parse.urlsplit(start)
    if web.FILE_EXT.search(p.path) or (skip and skip.search(p.path[len(s.path) - 1:])):
        return None
    query = "&".join(part for part in p.query.split("&") if part and not TRACKING.match(part.split("=", 1)[0]))
    return urllib.parse.urlunsplit((p.scheme, p.netloc, p.path, query, ""))


def is_draft_preview(parts):
    """WordPress preview links (?preview=true, ?p=N&preview=true, ?page_id=N&preview=true)
    open only for a signed-in editor."""
    return bool(re.search(r"(^|&)preview=true\b", parts.query))


def login_pattern(profile=None):
    return re.compile(web.login_pattern(profile).pattern + "|" + LOGIN_MORE, re.I)


def status_code(status):
    m = re.match(r"\s*(\d{3})\b", status or "")
    return int(m.group(1)) if m else None


class Site(object):
    """The site being checked: which links are its own, and how its pages are named."""

    def __init__(self, start_url, profile=None):
        self.url = web.normalize_url(start_url)
        p = urllib.parse.urlsplit(self.url)
        self.scheme, self.host, self.path = p.scheme, p.netloc, p.path or "/"
        # A profile can name pairs of host-name parts, [working copy, live], for an
        # organization that builds a site at one address and publishes it at another.
        self.aliases = [(a, b) for a, b in (profile or {}).get("host_aliases") or [] if a and a != b]
        self.live_host = next((self.host.replace(a, b, 1) for a, b in self.aliases if a in self.host), None)

    def owns(self, parts):
        return parts.netloc == self.host and parts.path.startswith(self.path)

    def live_copy(self, parts):
        """The live address of a link to some working copy, or None."""
        for a, b in self.aliases:
            if a in parts.netloc:
                return urllib.parse.urlunsplit((parts.scheme, parts.netloc.replace(a, b, 1), parts.path, parts.query, ""))
        return None

    def page_label(self, url):
        """'about/staff/' for a page of the site, 'Home page' for the start page, and the query
        string kept, since it can be what tells two pages apart."""
        label, query = web.page_label(url, self.url), urllib.parse.urlsplit(url).query
        if not query or label == url:
            return label
        return "Home page (?%s)" % query if label == "Home page" else "%s?%s" % (label, query)


class Context(object):
    """What a run needs from the organization's profile."""

    def __init__(self, profile=None):
        self.profile = profile or {}
        self.team = self.profile.get("team_name") or "your web team"
        self.login = login_pattern(self.profile)
        skip = self.profile.get("skip_path")
        self.skip = re.compile(skip, re.I) if skip else web.SKIP_PATH
        self.tables = [location_rules(self.profile) + EDITABLE, LANDMARKS]


def location_rules(profile):
    """A profile's own rules for where an element sits, the shape page-checks.js reads:
    [{"class": regex, "where": label, "kind": kind}]."""
    out = []
    for rule in profiles.page_config(profile).get("locate") or []:
        rx = re.compile(rule["class"])
        out.append((lambda tag, cls, role, rx=rx: rx.search(cls), rule["where"], rule["kind"]))
    return out


def where_is(stack, tables):
    """(label, kind) for an element given its ancestors, outermost first, itself last."""
    for table in tables:
        for tag, cls, role in reversed(stack):
            for test, label, kind in table:
                if test(tag, cls, role):
                    return label, kind
    return "On the page", "unknown"


# ---------------------------------------------------------------- reading a page

class Found(object):
    """One address on a page: where it points, the attribute and tag that hold it, the
    ancestors of that tag, and the words a visitor would know the link by."""

    __slots__ = ("url", "attr", "tag", "stack", "text", "label", "image", "nofollow")

    def __init__(self, url, attr, tag, stack, text="", nofollow=False, label=""):
        self.url, self.attr, self.tag, self.stack, self.text, self.label = url, attr, tag, stack, text, label
        self.image, self.nofollow = False, nofollow


class LinkFinder(HTMLParser):
    """Collects every http(s) address in an href, src or srcset. A link's text is gathered
    from everything inside it, including the alt text of an image, because that is what the
    person fixing it will look for on the page."""

    VOID = {"img", "source", "br", "hr", "meta", "link", "input", "area", "base", "col", "embed", "param",
            "track", "wbr"}

    def __init__(self, base):
        HTMLParser.__init__(self, convert_charrefs=True)
        self.base, self.stack, self.found, self.open_a = base, [], [], []
        self.canonical = ""

    def _join(self, value):
        value = re.sub(r"[\t\r\n]", "", value.strip())
        if not value or value.startswith("#"):
            return None
        try:
            url = strip_fragment(urllib.parse.urljoin(self.base, value))
        except ValueError:
            return None
        return url if url.split(":", 1)[0].lower() in ("http", "https") else None

    def handle_data(self, data):
        for entry in self.open_a:
            entry.text += data

    def handle_starttag(self, tag, attrs):
        a = {k: (v or "") for k, v in attrs}
        me = (tag, a.get("class", ""), a.get("role", "").lower())
        if tag == "base" and a.get("href"):
            self.base = urllib.parse.urljoin(self.base, a["href"].strip())
            return
        if tag == "link" and "canonical" in a.get("rel", "").lower().split() and not self.canonical:
            self.canonical = self._join(a.get("href", "")) or ""
        if tag in ("img", "svg"):
            for entry in self.open_a:
                entry.image = True
                entry.text += " %s " % a.get("alt", "")
        for attr in ("href", "src"):
            url = self._join(a.get(attr, ""))
            if not url:
                continue
            text = a.get("alt", "") if tag == "img" else a.get("title", "") if tag == "iframe" else ""
            entry = Found(url, attr, tag, self.stack + [me], text, "nofollow" in a.get("rel", "").lower().split(),
                          a.get("aria-label", ""))
            self.found.append(entry)
            if tag == "a":
                self.open_a.append(entry)
        for part in a.get("srcset", "").split(","):
            url = self._join(part.strip().rsplit(" ", 1)[0]) if part.strip() else None
            if url:
                self.found.append(Found(url, "srcset", tag, self.stack + [me]))
        if tag not in self.VOID:
            self.stack.append(me)

    def handle_endtag(self, tag):
        if tag == "a" and self.open_a:
            self.open_a.pop()
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break


def parse_page(html_text, base):
    """(every address found, the page's canonical address or "")."""
    finder = LinkFinder(base)
    finder.feed(html_text)
    # On Python 3.9 feed() stops at a bare "<![endif]-->" (an old Internet Explorer comment
    # some themes still print) and holds the rest of the page back; close() parses it.
    finder.close()
    return finder.found, finder.canonical


def parse_links(html_text, base):
    return parse_page(html_text, base)[0]


def shown_text(f):
    """The words to look for on the page: what a visitor sees, or failing that the label a
    screen reader announces."""
    text = " ".join((f.text or "").split()) or " ".join((f.label or "").split())
    if len(text) > 80:  # a link around a whole card: its opening words are enough to find it
        text = text[:77].rstrip() + "..."
    if f.tag == "img":
        name = urllib.parse.unquote(urllib.parse.urlsplit(f.url).path.rsplit("/", 1)[-1])
        return "Image: %s" % (text or name or "no description")
    if f.tag == "iframe":
        return "Embedded frame: %s" % (text or urllib.parse.urlsplit(f.url).netloc)
    if not text and f.image:
        return "A linked image with no text"
    return text


# ---------------------------------------------------------------- requests

class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Redirects are followed by hand in Fetcher.fetch, so each hop waits its turn."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def http_state(code):
    if 200 <= code < 400:
        return "ok"
    if code in (404, 410):
        return "gone"
    if code in REFUSED:
        return "blocked"
    return "error"


def _retry_after(headers):
    try:
        return max(0.0, float(headers.get("Retry-After"))) if headers is not None else None
    except (TypeError, ValueError):
        return None


class Fetcher(object):
    """Every request the check makes goes through here, so the rules hold everywhere: say who
    is asking, obey the site's robots.txt, make one request at a time to any host, and wait
    between two requests to the same host."""

    def __init__(self, site_url, robots=None, site_gap=1.0, other_gap=1.0, login=None, timeout=20):
        self.site_host = urllib.parse.urlsplit(site_url).netloc
        self.robots, self.timeout = robots, timeout
        self.site_pacer, self.other_pacer = web.Pacer(site_gap), web.Pacer(other_gap)
        self.login = login or login_pattern()
        self.first = {}                       # url -> Result of the crawl's check
        self.requests = collections.Counter()
        self._silent = collections.Counter()  # host -> requests in a row that got no answer
        self._locks, self._guard = {}, threading.Lock()

    def allowed(self, url):
        """robots.txt speaks for its own host only, so it is consulted for the site's links."""
        if self.robots is None or urllib.parse.urlsplit(url).netloc != self.site_host:
            return True
        return self.robots.allowed(url)

    def slow_down(self):
        self.site_pacer.gap = min(max(self.site_pacer.gap * 2, 1.0), 10.0)

    def forgive(self):
        """Let hosts that gave no answer earlier be asked again."""
        self._silent.clear()

    def _lock(self, host):
        with self._guard:
            return self._locks.setdefault(host, threading.Lock())

    def fetch(self, url, method="GET", max_bytes=0):
        """Ask for url and follow its redirects. Cookies set along the way are sent back, as a
        browser would, because some sites redirect forever without them."""
        opener = urllib.request.build_opener(_NoRedirect, urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        hops, visits, cur = [], collections.Counter(), strip_fragment(url)
        while True:
            parts = urllib.parse.urlsplit(cur)
            if parts.scheme not in ("http", "https"):
                if hops:
                    return self._sign_in(url, Result("ok", 0, "redirects to a %s address" % parts.scheme, tuple(hops), cur))
                return Result("malformed", 0, "not a web address", (), cur)
            if not self.allowed(cur):
                return Result("robots", 0, "robots.txt", tuple(hops), cur)
            try:
                req = urllib.request.Request(request_address(cur), method=method, headers={
                    "User-Agent": web.HTTP_UA, "Accept": "text/html,application/xhtml+xml,*/*;q=0.8"})
            except ValueError as e:
                return Result("malformed", 0, str(e)[:80], tuple(hops), cur)
            with self._lock(parts.netloc):
                if self._silent[parts.netloc] >= 3:
                    # Three requests in a row went unanswered. Asking for every other link on
                    # the host would take minutes and tell nothing new.
                    return self._sign_in(url, Result("unreachable", 0, "the site is not answering", tuple(hops), cur))
                pacer = self.site_pacer if parts.netloc == self.site_host else self.other_pacer
                # The pause before this host's next request counts from when this one ends.
                with pacer.request(cur):
                    self.requests[parts.netloc] += 1
                    try:
                        with opener.open(req, timeout=self.timeout) as r:
                            self._silent[parts.netloc] = 0
                            body = r.read(max_bytes) if max_bytes and method != "HEAD" else b""
                            return self._sign_in(url, Result("ok", r.status, "", tuple(hops), cur,
                                                             r.headers.get("Content-Type", ""), body))
                    except urllib.error.HTTPError as e:
                        code, headers = e.code, e.headers
                        e.close()
                        self._silent[parts.netloc] = 0
                    except (urllib.error.URLError, OSError, http.client.HTTPException) as e:
                        res = self._failure(e, hops, cur)
                        if res.state == "unreachable":
                            self._silent[parts.netloc] += 1
                        return self._sign_in(url, res)
                    except ValueError as e:
                        return Result("malformed", 0, str(e)[:80], tuple(hops), cur)
            location = headers.get("Location") if headers is not None else None
            if code in REDIRECTS and location:
                try:
                    cur = strip_fragment(urllib.parse.urljoin(cur, location.strip()))
                except ValueError:
                    return Result("malformed", code, "redirects to an address that is not valid", tuple(hops), cur)
                hops.append(cur)
                visits[cur] += 1
                if visits[cur] > 1 or len(hops) > MAX_HOPS:
                    return self._sign_in(url, Result("loop", code, "redirects in a loop" if visits[cur] > 1 else
                                                     "redirects more than %d times" % MAX_HOPS, tuple(hops), cur))
                continue
            return self._sign_in(url, Result(http_state(code), code, "", tuple(hops), cur,
                                             retry_after=_retry_after(headers)))

    @staticmethod
    def _failure(e, hops, cur):
        reason = getattr(e, "reason", e)
        if isinstance(reason, socket.gaierror):
            return Result("dns", 0, "no site answers at that name", tuple(hops), cur)
        if isinstance(reason, ssl.SSLCertVerificationError):
            return Result("tls", 0, "its security certificate could not be verified", tuple(hops), cur)
        if isinstance(reason, (socket.timeout, TimeoutError)) or "timed out" in str(reason):
            return Result("unreachable", 0, "timed out", tuple(hops), cur)
        return Result("unreachable", 0, str(reason)[:80], tuple(hops), cur)

    def _sign_in(self, url, res):
        """A link that passes through a sign-in page works for the people it is meant for,
        even when a later hop fails for a visitor who is not signed in."""
        if not self.login.search(url):
            hop = next((h for h in res.hops if self.login.search(h)), None)
            if hop:
                return res._replace(state="login", detail="leads to a sign-in page at %s" % urllib.parse.urlsplit(hop).netloc)
        if res.code == 401:
            return res._replace(state="login", detail="asks for a sign-in (401)")
        return res

    def check(self, url):
        """The crawl's check of one link: HEAD, which asks for no content, then GET when HEAD
        fails, because some servers answer HEAD wrongly. A 429 is not asked again."""
        if url not in self.first:
            r = self.fetch(url, "HEAD")
            if r.state in ("gone", "blocked", "error", "unreachable") and r.code != 429:
                r = self.fetch(url, "GET", max_bytes=1024)
            self.first[url] = r._replace(body=b"")
        return self.first[url]


def by_host(urls, fn, workers=8):
    """(url, fn(url)) for every url, each as soon as it is done. Hosts are worked through side
    by side, and each host's links one after another, so no host ever gets two requests at
    once. Results come one by one, not a host at a time, so the progress count keeps moving
    while the site's own links, the longest list, are checked."""
    hosts = collections.OrderedDict()
    for u in urls:
        hosts.setdefault(urllib.parse.urlsplit(u).netloc, []).append(u)
    if not hosts:
        return
    done = queue.Queue()

    def run(batch):
        try:
            for u in batch:
                done.put((u, fn(u)))
        except BaseException as e:  # handed to the caller, so a failed check is not waited for forever
            done.put(e)

    with concurrent.futures.ThreadPoolExecutor(max_workers=min(workers, len(hosts))) as pool:
        for batch in hosts.values():
            pool.submit(run, batch)
        for _ in range(sum(len(b) for b in hosts.values())):
            item = done.get()
            if isinstance(item, BaseException):
                raise item
            yield item


def status_text(r):
    """One link's result as the status column of the CSV: the code first when there is one,
    the way other crawlers write it, so reduce reads both."""
    via = " < redirect" if r.hops else ""
    if r.state == "ok":
        return "%d ok%s" % (r.code or 200, via)
    if r.state == "gone":
        return "%d %s%s" % (r.code, "gone" if r.code == 410 else "not found", via)
    if r.state == "blocked":
        return "%d refused%s" % (r.code, via)
    if r.state == "error":
        return "%d error%s" % (r.code, via)
    if r.state == "login":
        return ("401 " if r.code == 401 else "") + "sign-in required"
    if r.state == "robots":
        return "not checked: robots.txt"
    return {"dns": "no such site", "loop": "redirect loop", "tls": "certificate not verified",
            "malformed": "not a valid address"}.get(r.state) or "no answer: %s" % (r.detail or "unknown")


# ---------------------------------------------------------------- crawl

def is_html(r):
    return "html" in r.ctype.lower() or (not r.ctype and b"<html" in r.body[:2048].lower())


def decode(r):
    """The page's text, in the character set the server names, else the one the page declares
    in a <meta> tag near its top (as a browser reads it), else UTF-8."""
    m = re.search(r"charset=[\"']?([\w.-]+)", r.ctype, re.I) or \
        re.search(rb"<meta[^>]+charset\s*=\s*[\"']?([\w.-]+)", r.body[:2048], re.I)
    name = m.group(1) if m else "utf-8"
    if isinstance(name, bytes):
        name = name.decode("ascii", "replace")
    try:
        return r.body.decode(name, "replace")
    except LookupError:
        return r.body.decode("utf-8", "replace")


def crawl(site, fetcher, ctx, max_pages, max_links, log):
    """Read the site's pages breadth first from the start page, then check every link target
    that was not itself read as a page. Returns the crawl as a dict (see the end)."""
    start = site.url
    queue, seen, variants = collections.deque([start]), {start}, {}
    pages, parsed, read_finals = [], collections.OrderedDict(), set()
    robots_pages, variant_skips, refusals, stopped = [], 0, 0, ""
    start_read = False
    # The limit counts pages read. Redirects, missing pages, duplicates and files are requested
    # too, but they are not pages, and counting them would leave real pages unread.
    while queue and len(parsed) < max_pages:
        url = queue.popleft()
        if not fetcher.allowed(url):
            robots_pages.append(url)
            continue
        r = fetcher.fetch(url, "GET", PAGE_BYTES)
        if r.code == 429:
            # The site asked for fewer requests: wait as long as it says, slow down for the
            # rest of the run, and stop altogether if it keeps asking.
            refusals += 1
            if refusals >= 3:
                stopped = "The site asked the check to slow down three times, so it stopped early."
                queue.appendleft(url)
                break
            fetcher.slow_down()
            time.sleep(min(r.retry_after if r.retry_after is not None else 5.0, 30.0))
            r = fetcher.fetch(url, "GET", PAGE_BYTES)
        fetcher.first[url] = r._replace(body=b"")
        rec = {"url": url, "state": r.state, "code": r.code, "links": 0, "note": ""}
        pages.append(rec)
        if r.state == "login":
            rec["note"] = "could not check (sign-in)"
        elif r.state != "ok":
            rec["note"] = status_text(r)
        elif not is_html(r):
            rec["note"] = "not a web page"
        elif not web.in_site(r.final, start):
            rec["note"] = "redirects to %s, outside the site" % r.final
        else:
            found, canonical = parse_page(decode(r), r.final)
            # A page reached through a redirect is named by where it ends up: that is the page
            # an editor can find in WordPress, not the old address that led to it. One reached
            # with a query string whose canonical link names another page of the site
            # (WordPress's ?nb=1, for one) is that page.
            page = page_address(r.final, start, None) or r.final
            if canonical and urllib.parse.urlsplit(page).query:
                page = page_address(canonical, start, None) or page
            if page in read_finals:
                rec["note"] = "the same page as another address"
            else:
                read_finals.add(page)
                seen.add(page_address(r.final, start, ctx.skip) or r.final)
                seen.add(page_address(page, start, ctx.skip) or page)
                found = [f for f in found if f.tag in ("a", "img", "iframe") and f.attr != "srcset"]
                parsed[page] = found
                start_read = start_read or url == start
                rec["links"] = len({f.url for f in found})
                for f in found:
                    key = None if (f.tag != "a" or f.nofollow) else page_address(f.url, start, ctx.skip)
                    if not key or key in seen:
                        continue
                    p = urllib.parse.urlsplit(key)
                    if p.query:
                        # Calendars and filters make endless addresses for one page; a few are enough.
                        known = variants.setdefault(p.path, set())
                        if len(known) >= MAX_QUERY_VARIANTS:
                            variant_skips += 1
                            seen.add(key)
                            continue
                        known.add(p.query)
                    seen.add(key)
                    queue.append(key)
        log("[%d] %s %s" % (len(pages), site.page_label(url), rec["note"] or "%d links" % rec["links"]))
    if not start_read:
        return {"pages": pages, "failed": True}

    targets = collections.OrderedDict()
    for found in parsed.values():
        for f in found:
            targets.setdefault(f.url, None)
    todo = [u for u in targets if u not in fetcher.first]
    over = todo[max_links:]
    todo = todo[:max_links]
    if todo:
        log("Checking %s" % plural(len(todo), "link"))
    for n, _pair in enumerate(by_host(todo, fetcher.check), start=1):
        if n % 50 == 0:
            log("  %d of %d" % (n, len(todo)))
    over = set(over)

    rows = []
    for page, found in parsed.items():
        texts = collections.OrderedDict()
        for f in found:
            texts[f.url] = texts.get(f.url) or shown_text(f)
        for url, text in texts.items():
            r = fetcher.first.get(url)
            rows.append({"status": "not checked: over the link limit" if url in over or r is None else status_text(r),
                         "url": url, "link text": text,
                         "redirect": r.final if r is not None and r.hops else "", "On page": page})
    return {"pages": pages, "parsed": parsed, "rows": rows, "left": len(queue), "robots_pages": robots_pages,
            "variant_skips": variant_skips, "links": len(targets), "over_limit": len(over), "stopped": stopped,
            "failed": False}


def write_csv(path, rows):
    # utf-8-sig so a spreadsheet program opens accented link text correctly.
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=CSV_COLUMNS, quoting=csv.QUOTE_ALL)
        w.writeheader()
        w.writerows(rows)


# ---------------------------------------------------------------- reading a CSV

# Headings other crawlers use for the same four things. The first one present wins.
HEADINGS = {
    "url": ("url", "link", "link url", "destination", "broken link", "target", "address"),
    "page": ("on page", "page", "page url", "source", "source url", "found on", "from", "referrer"),
    "text": ("link text", "anchor", "anchor text", "text"),
    "redirect": ("redirect", "redir", "redirect url"),
}


def read_csv(path):
    with open(path, newline="", encoding="utf-8-sig", errors="replace") as fh:
        raw = list(csv.DictReader(fh))
    rows = []
    for r in raw:
        low = {(k or "").strip().lower(): (v or "").strip() for k, v in r.items() if k}
        row = {key: next((low[h] for h in names if low.get(h)), "") for key, names in HEADINGS.items()}
        code, words = low.get("status code", ""), low.get("status", "") or low.get("result", "")
        row["status"] = (code + " " + words).strip() if code and not words.startswith(code) else words or code
        if row["url"]:
            rows.append(row)
    if raw and not rows:
        raise SystemExit("No link addresses were found in %s. The file needs a column headed \"url\" (the link) "
                         "and one headed \"On page\" (the page it is on); \"link text\" and \"status\" help too."
                         % os.path.basename(path))
    return rows


def flagged_items(rows):
    """One item per (link, page) that a crawl did not find working. Crawlers repeat a row for
    each time a link appears, sometimes with the text blank on one and present on another;
    the text is kept. Mail, phone and script addresses are not web links and are left out."""
    items, seen = [], {}
    for r in rows:
        url, page, text, status = r["url"], r["page"], r["text"], r["status"]
        code = status_code(status)
        if (code is not None and code < 400) or status.lower().startswith("not checked: over"):
            continue
        if re.match(r"(mailto|tel|sms|javascript|data|file|ftp):", url, re.I):
            continue
        if (url, page) in seen:
            if text and not seen[(url, page)]["text"]:
                seen[(url, page)]["text"] = text
            continue
        item = {"url": url, "page": page, "text": text, "status": status, "redirect": r.get("redirect", "")}
        seen[(url, page)] = item
        items.append(item)
    return items


# ---------------------------------------------------------------- the second check, and where a link sits

class Checker(object):
    """Asks for each flagged link a second time and reads pages to find where links sit,
    each once."""

    retry_wait = 2.0

    def __init__(self, site, fetcher=None, tables=None):
        self.site, self.fetcher = site, fetcher
        self.tables = tables or [EDITABLE, LANDMARKS]
        self._urls, self._pages = {}, {}

    def recheck(self, url):
        """A Result. A server error or no answer is asked for once more after a pause, since
        those are the failures most likely to pass."""
        if url not in self._urls:
            r = self.fetcher.fetch(url, "GET", max_bytes=1024)
            if r.state in ("error", "unreachable"):
                time.sleep(self.retry_wait)
                r = self.fetcher.fetch(url, "GET", max_bytes=1024)
            self._urls[url] = r._replace(body=b"")
        return self._urls[url]

    def recheck_all(self, urls, log=lambda m: None):
        if self.fetcher is not None:
            self.fetcher.forgive()
        urls = [u for u in collections.OrderedDict.fromkeys(urls) if u not in self._urls]
        for n, _pair in enumerate(by_host(urls, self.recheck), start=1):
            if n % 50 == 0:
                log("  %d of %d" % (n, len(urls)))

    def network_down(self):
        """True when "no such site" answers look like this computer losing its connection:
        the checked site's own name no longer resolves, or most of the hosts asked failed
        that way. Those answers are then not evidence that any link is broken."""
        results = list(self._urls.items())
        lost = {urllib.parse.urlsplit(u).netloc for u, r in results if r.state == "dns"}
        if not lost:
            return False
        try:
            socket.getaddrinfo(urllib.parse.urlsplit(self.site.url).hostname, None)
        except OSError:
            return True
        hosts = {urllib.parse.urlsplit(u).netloc for u, _r in results}
        return len(lost) >= 5 and len(lost) * 2 >= len(hosts)

    def distrust_dns(self):
        for u, r in list(self._urls.items()):
            if r.state == "dns":
                self._urls[u] = r._replace(state="unreachable", detail="its name could not be looked up; this "
                                           "computer's connection may have dropped during the check")

    def seed(self, parsed):
        """Pages the crawl already read, so they are not requested again."""
        self._pages.update(parsed)

    def fetch_page(self, page):
        r = self.fetcher.fetch(page, "GET", PAGE_BYTES)
        if r.state != "ok":
            raise OSError("the page could not be read (%s)" % status_text(r))
        return decode(r)

    def page_links(self, page):
        """Every address on the page as Found entries, or None when the page cannot be read."""
        if page not in self._pages:
            try:
                self._pages[page] = parse_links(self.fetch_page(page), page)
            except (urllib.error.URLError, OSError, ValueError):
                self._pages[page] = None
        return self._pages[page]

    def locate(self, page, url):
        """Find url on page: ("found" | "absent" | "unread", [Placement, ...]), one placement
        for each part of the page the link sits in. A link in a menu and again in the page
        content is two things to fix, in two places."""
        unread = ("unread", [Placement("", "unknown", "", "", url, "", False)])
        if not page.startswith("http"):
            return unread
        found = self.page_links(page)
        if found is None:
            return unread
        norm = lambda u: urllib.parse.unquote(strip_fragment(u)).rstrip("/")
        want = norm(url)
        hits = [f for f in found if norm(f.url) == want]
        if not hits:
            # A crawler may have shortened the address: cut at a special space in a file
            # name, or with its query string removed.
            hits = [f for f in found if norm(f.url).startswith(want) and norm(f.url)[len(want):len(want) + 1] in SPECIAL_SPACES]
        if not hits and "?" not in url:
            hits = [f for f in found if norm(f.url.split("?", 1)[0]) == want]
        if not hits:
            return "absent", []
        # An image size that is also the image's src is found by its src.
        if any(f.attr != "srcset" for f in hits):
            hits = [f for f in hits if f.attr != "srcset"]
        places = collections.OrderedDict()
        for f in sorted(hits, key=lambda f: not f.text.strip()):
            if f.tag not in ("a", "img", "iframe", "area", "source", "picture", "video", "audio", "embed"):
                where, kind = "Page code (a <%s> tag)" % f.tag, "template"
            else:
                where, kind = where_is(f.stack, self.tables)
            places.setdefault((where, kind), Placement(where, kind, f.attr, f.tag, f.url, shown_text(f), f.image))
        return "found", list(places.values())


# ---------------------------------------------------------------- decisions

def _set(item, bucket, problem, fix=""):
    item.update(bucket=bucket, problem=problem, fix=fix)
    return item


def problem_text(r, thing):
    noun = THING[thing]
    if r.state == "gone":
        what = "has been removed (410)" if r.code == 410 else "was not found (404)" if r.code == 404 else "was not found"
        return ("The link redirects to a %s that %s." if r.hops else "The %s %s.") % (noun, what)
    if r.state == "dns":
        return "The web address does not exist: no site answers at that name."
    if r.state == "loop":
        return "The link %s and never reaches a %s." % (r.detail or "redirects in a loop", noun)
    return "The address is not a valid web address."


def unsure_text(r):
    if r.state == "blocked" and r.code == 429:
        return "The site said automated checks were asking too often (429). It may work in a browser."
    if r.state == "blocked":
        return ("The site refused the automated check (%d). Some sites, LinkedIn among them, refuse every "
                "automated check; the link may work in a browser." % r.code)
    if r.state == "error":
        return "The site answered with an error (%d) each time it was asked." % r.code
    if r.state == "tls":
        return "The site's security certificate could not be verified by this check."
    if r.detail == "timed out":
        return "The site did not answer in time."
    return "The site did not answer (%s)." % (r.detail or "no connection")


def fix_text(r, thing, kind, own):
    if r.state in ("dns", "malformed"):
        fix = ("Check the address for a typo. Sometimes other text is pasted where the address belongs. "
               "Correct it or remove the link.")
    elif thing == "image":
        fix = "Replace the image or remove it."
    elif thing == "embed":
        fix = "Replace the embedded content with one that loads, or remove it."
    elif thing == "file":
        fix = ("Upload the file to the Media Library and link to it, or remove the link." if own else
               "Link to where the file is now, or remove the link.")
    else:
        fix = "Change the link to the right page, or remove it."
    return ("%s %s" % (fix, ck.WHERE_TO_EDIT.get(kind, "") if kind != "content" else "")).strip()


def thing_of(pl, url, csv_text):
    if pl.tag == "img" or (not pl.tag and csv_text.startswith("[alt]")):
        return "image"
    if pl.tag == "iframe":
        return "embed"
    return "file" if web.FILE_EXT.search(urllib.parse.urlsplit(url).path) else "page"


def decide(item, site, chk):
    """Turn one flagged (link, page) pair into rows, one for each part of the page the link
    sits in, each with its bucket, what is wrong, what to do and the evidence."""
    url, page = item["url"], item["page"]
    parts = urllib.parse.urlsplit(url)
    base = dict(item, where="", kind="", thing="page", state="", code=0, recheck="", problem="", fix="")
    not_here = ""

    # A link from a working copy to the site's own live address works once the copy is
    # published, if the page is there. Ask the copy that was checked instead.
    if site.live_host and parts.netloc == site.live_host and parts.path.startswith(site.path):
        here = urllib.parse.urlunsplit((site.scheme, site.host, parts.path, parts.query, ""))
        r = chk.recheck(here)
        base.update(state=r.state, code=r.code, recheck="copy on %s: %s" % (site.host, status_text(r)))
        if r.state in ("ok", "login"):
            return [_set(base, DROP, "Links to the address this site will have when it is published; the page "
                                     "is on the copy that was checked.")]
        if r.state != "gone":
            return [_set(base, CHECK, "Links to the address this site will have when it is published, and the "
                                      "copy that was checked did not give a clear answer. " + unsure_text(r), OPEN_IT)]
        not_here = "Links to this site's published address, but the %s is not on the copy that was checked."
    else:
        r = chk.recheck(url)
        base.update(state=r.state, code=r.code, recheck=status_text(r))

    if r.state == "ok":
        return [_set(base, DROP, "Works on a second check: a timeout or a temporary error the first time.")]
    draft = is_draft_preview(parts) and r.state in ("gone", "blocked", "login")
    if r.state == "robots":
        return [_set(base, SKIP, "Not checked: the site's robots.txt asks automated visitors to stay out of "
                                 "this address.")]
    if r.state == "login" and not draft:
        return [_set(base, SKIP, "Could not check (sign-in): the link %s. Only someone who can sign in can "
                                 "tell whether it works." % (r.detail or "asks for a sign-in"))]

    status, places = chk.locate(page, url)
    if status == "absent":
        return [_set(base, DROP, "No longer on the page; it may have been fixed since the crawl.")]
    out = []
    for pl in places:
        it = dict(base, where=pl.where, kind=pl.kind, text=pl.text or item["text"], url=pl.url or url)
        thing = it["thing"] = thing_of(pl, pl.url or url, item["text"])
        res = r
        if pl.url and pl.url != url:
            res = chk.recheck(pl.url)
            it.update(state=res.state, code=res.code, recheck=status_text(res))
            if res.state in ("ok", "login"):
                out.append(_set(dict(it, url=url), DROP, "The crawl shortened the address; the full address on "
                                                         "the page loads."))
                continue
        if res.state in UNSURE and not draft:
            out.append(_set(it, CHECK, unsure_text(res), OPEN_IT))
        elif pl.kind in ("template", "listing"):
            out.append(_set(it, TEAM, "In the %s, outside any menu, widget or page content, so most likely "
                                      "written by the theme or a plugin." % pl.where.lower() if pl.kind == "template"
                            else "In a listing the site builds from its posts or events."))
            it["detail"] = DRAFT_PROBLEM if draft else problem_text(res, thing)
        elif pl.attr == "srcset":
            out.append(_set(it, TEAM, "An image size listed only in a srcset, which the theme or WordPress writes."))
            it["detail"] = problem_text(res, thing)
        elif not it["text"] and thing in ("page", "file") and not pl.image and status == "found":
            # An empty link shows nothing, whether it points at a page or a file.
            out.append(_set(it, DROP, "A link with no text on the page: stray markup a visitor cannot see."))
        elif draft:
            out.append(_set(it, FIX, DRAFT_PROBLEM, ("%s %s" % (DRAFT_FIX, ck.WHERE_TO_EDIT.get(pl.kind, "")
                                                                 if pl.kind != "content" else "")).strip()))
        else:
            problem = not_here % THING[thing] if not_here else problem_text(res, thing)
            fix = fix_text(res, thing, pl.kind, site.owns(parts) or bool(not_here))
            live = site.live_copy(parts) if not site.owns(parts) and not not_here else None
            if live and chk.recheck(live).state in ("ok", "login"):
                # Another site's working copy lacks it, and the live site has it.
                problem = "Links to a working copy of another site, where this %s does not exist. It is on the " \
                          "live site: %s" % (THING[thing], live)
                fix = "Change the link to the live address, or remove it."
            out.append(_set(it, FIX, problem, fix))
    return out


def on_many_pages(n, pages_read):
    """A link on this many pages sits in a menu, footer, sidebar or shared block."""
    return n >= 10 or bool(pages_read and n >= 3 and n * 2 >= pages_read)


def organize(items, site, pages_read):
    """Sort decided items into what the report shows. A broken link in the same part of many
    pages is one row: one edit fixes it. In no recognized part, on many pages, it is most
    likely the theme's."""
    def page_key(page):
        label = site.page_label(page) if page.startswith("http") else "~" + page
        return (label != "Home page", label.lower())

    def groups(bucket, key):
        out = collections.OrderedDict()
        for i in items:
            if i["bucket"] == bucket and not i.get("sitewide"):
                out.setdefault(key(i), []).append(i)
        return [summarize(its) for its in out.values()]

    def summarize(its):
        pages = sorted({i["page"] for i in its}, key=page_key)
        first = its[0]
        return {"url": first["url"], "where": " / ".join(sorted({i["where"] for i in its if i["where"]})) or "On the page",
                "kind": first["kind"], "thing": first["thing"],
                "text": " | ".join(sorted({i["text"] for i in its if i["text"]}))[:300],
                "problem": first["problem"], "fix": first["fix"], "detail": first.get("detail", ""),
                "recheck": first["recheck"], "pages": pages}

    same_place = collections.OrderedDict()
    for i in items:
        if i["bucket"] == FIX:
            same_place.setdefault((i["url"], i["where"]), []).append(i)
    once = []
    for (_url, _where), its in same_place.items():
        n = len({i["page"] for i in its})
        if not on_many_pages(n, pages_read):
            continue
        if its[0]["kind"] == "unknown":
            for i in its:
                i["detail"] = i["problem"]
                _set(i, TEAM, "On %d pages, in no menu, widget or content area the check recognizes, so most "
                              "likely written by the theme or a plugin." % n)
            continue
        for i in its:
            i["sitewide"] = True
        g = summarize(its)
        if its[0]["kind"] == "content":
            g["fix"] = ("It is in the content of %d pages. If it sits in a block those pages share (a synced "
                        "pattern or reusable block), editing that block once fixes them all. %s" % (n, g["fix"]))
        else:
            g["fix"] = "One edit fixes all %d pages. %s" % (n, g["fix"])
        once.append(g)

    per_page = sorted((i for i in items if i["bucket"] == FIX and not i.get("sitewide")),
                      key=lambda i: (page_key(i["page"]), i["where"], i["text"].lower(), i["url"]))
    fix_pages = collections.OrderedDict()
    for i in per_page:
        fix_pages.setdefault(i["page"], []).append(i)
    once.sort(key=lambda g: (-len(g["pages"]), g["url"]))
    return {"fix": per_page, "fix_pages": fix_pages, "once": once,
            "check": sorted(groups(CHECK, lambda i: i["url"]), key=lambda g: g["url"]),
            "team": sorted(groups(TEAM, lambda i: (i["url"], i["where"])), key=lambda g: (-len(g["pages"]), g["url"])),
            "skipped": sorted(groups(SKIP, lambda i: i["url"]), key=lambda g: g["url"]),
            "dropped": [i for i in items if i["bucket"] == DROP]}


def reduce_items(flagged, site, chk, log=lambda m: None):
    """Second check, then a decision, for every flagged item."""
    urls = [i["url"] for i in flagged]
    if urls:
        log("Checking %s a second time" % plural(len(set(urls)), "flagged link"))
    chk.recheck_all(urls, log)
    if chk.network_down():
        chk.distrust_dns()
        log("Several sites could not be looked up by name, which usually means this computer's connection "
            "dropped. Those links are listed to check yourself, not as broken.")
    items = []
    for it in flagged:
        items += decide(it, site, chk)
    return items


# ---------------------------------------------------------------- what was not checked

def not_checked(summary, org):
    """Plain sentences for every report: what this run could not see."""
    s, out = summary, []
    signin_pages = [p for p in s.get("page_list", []) if p["state"] == "login"]
    # An address that answered "not found" is a broken link, reported as one. Only a page that
    # may well exist and gave no clear answer counts as a page that was not read.
    failed = [p for p in s.get("page_list", []) if p["state"] in UNSURE
              and not is_draft_preview(urllib.parse.urlsplit(p["url"]))]
    if s.get("source") == "csv":
        out.append("The list of links came from a file another tool exported. Which pages that tool read, and "
                   "what it skipped, is not recorded here.")
    if s.get("stopped"):
        out.append(s["stopped"])
    if s.get("left"):
        out.append("%s found but not read, because the check stops at %d pages. Run it again with a higher "
                   "page limit to cover them." % (plural(s["left"], "page was", "pages were"), s.get("max_pages", 0)))
    if s.get("robots_pages"):
        out.append("%s not read because the site's robots.txt asks automated visitors to stay out."
                   % plural(len(s["robots_pages"]), "page was", "pages were"))
    if signin_pages:
        out.append("%s sent the check to a sign-in page: could not check (sign-in)."
                   % plural(len(signin_pages), "page"))
    if failed:
        out.append("%s gave no clear answer (a refusal, an error or no reply), so the links on %s were not read."
                   % (plural(len(failed), "page"), "it" if len(failed) == 1 else "them"))
    if s.get("variant_skips"):
        out.append("%s that differ only in the part after the question mark (calendar months, filters) "
                   "were not read once %d versions of the same page had been."
                   % (plural(s["variant_skips"], "address", "addresses"), MAX_QUERY_VARIANTS))
    if s.get("over_limit"):
        out.append("%s not checked, because the check stops at %d links."
                   % (plural(s["over_limit"], "link was", "links were"), s.get("max_links", 0)))
    signin = [g for g in org["skipped"] if "sign-in" in g["problem"]]
    robots = [g for g in org["skipped"] if "robots.txt" in g["problem"]]
    if signin:
        out.append("%s for a sign-in: could not check (sign-in). Only someone who can sign in can tell "
                   "whether %s." % (plural(len(signin), "link asks", "links ask"),
                                    "it works" if len(signin) == 1 else "they work"))
    if robots:
        out.append("%s not checked because the site's robots.txt asks automated visitors to stay out of %s."
                   % (plural(len(robots), "link was", "links were"), "that address" if len(robots) == 1 else "those addresses"))
    out += ["Links that scripts add after a page loads. The check reads the HTML each page sends and does not "
            "run scripts.",
            "Pages a visitor reaches only by signing in, searching or submitting a form.",
            "Whether a link that works goes to the right place, and whether a link to a section of a page "
            "(#section) lands on a section that exists.",
            "Style sheets, scripts, background images and the extra image sizes browsers choose from. Only "
            "links, images and embedded frames are checked.",
            "A page that is Private or still a draft is broken for visitors even when it opens for you while "
            "you are signed in to WordPress."]
    return out


def counts(org):
    return {"fix": len(org["fix"]), "fix_pages": len(org["fix_pages"]), "fix_once": len(org["once"]),
            "check": len(org["check"]), "web_team": len(org["team"]), "not_checked": len(org["skipped"]),
            "dropped": len(org["dropped"])}


def checked_line(summary):
    when = long_date(summary["date"])
    if summary.get("source") == "csv":
        return "Checked %s: %s from a crawl file, each asked for again as a visitor who is not signed in." % (
            when, plural(summary.get("flagged", 0), "flagged link"))
    return "Checked %s: %s and %s, as a visitor who is not signed in." % (
        when, plural(summary.get("pages", 0), "page"), plural(summary.get("links", 0), "link"))


# ---------------------------------------------------------------- the report a person reads

def _a(url, text=None):
    if not url.startswith("http"):
        return escape(text or url)
    return '<a href="%s">%s</a>' % (escape(quote_url(url), quote=True), escape(text or url))


def _table(caption, head, rows):
    return ('<table><caption>%s</caption><thead><tr>%s</tr></thead><tbody>%s</tbody></table>' % (
        escape(caption), "".join('<th scope="col">%s</th>' % escape(h) for h in head),
        "".join("<tr>%s</tr>" % "".join("<td>%s</td>" % c for c in row) for row in rows)))


def _pages_cell(site, pages):
    if len(pages) == 1:
        return _a(pages[0], site.page_label(pages[0]))
    return "%d pages, for example %s" % (len(pages), _a(pages[0], site.page_label(pages[0])))


def report_html(ctx, site, org, summary, notes, max_rows=40):
    c = counts(org)
    title = "Broken link check: %s" % site.url
    H = ['<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,'
         'initial-scale=1"><title>%s</title><style>%s</style></head><body>' % (escape(title), CSS),
         '<a class="skip" href="#fix">Skip to what to fix</a><main>',
         "<h1>Broken link check</h1>",
         '<p class="meta">%s<br>%s</p>' % (_a(site.url), escape(checked_line(summary)))]

    H.append("<h2>In short</h2><ul>")
    H.append("<li><strong>%s</strong> to fix on %s, in content you edit. Each failed on two separate "
             "requests.</li>" % (plural(c["fix"], "broken link"), plural(c["fix_pages"], "page")))
    H.append("<li><strong>%s</strong> to fix once: the same link in a menu, a widget or a shared part of "
             "many pages.</li>" % plural(c["fix_once"], "broken link"))
    H.append("<li><strong>%s</strong> to check yourself, because the check could not get a clear answer.</li>"
             % plural(c["check"], "link"))
    H.append("<li><strong>%s</strong> for %s, in parts of the site that editing a page does not change.</li>"
             % (plural(c["web_team"], "broken link"), escape(ctx.team)))
    if c["dropped"]:
        H.append("<li>%s the first check and %s not listed: they loaded when asked a second time, are no "
                 "longer on the page, or are stray markup no visitor sees.</li>" % (
                     plural(c["dropped"], "link failed", "links failed"), "is" if c["dropped"] == 1 else "are"))
    H.append("</ul>")
    if not (c["fix"] or c["fix_once"]):
        H.append('<p class="box">The check did not find a broken link in what it could read. That does not mean '
                 'the site has none: see <a href="#not-checked">what was not checked</a>.</p>')
    else:
        H.append('<p class="box">This report covers what the check could read. See <a href="#not-checked">what '
                 'was not checked</a> before treating it as complete.</p>')

    H.append('<h2 id="fix">Fix these</h2>')
    if org["fix_pages"]:
        H.append("<p>These links are in content you edit. Open the page, find the link text in the part of the "
                 "page named, and make the change.</p>")
        for page, its in org["fix_pages"].items():
            label = site.page_label(page) if page.startswith("http") else page
            H.append("<h3>%s</h3>" % _a(page, label))
            H.append(_table("Broken links on %s (%d)" % (label, len(its)),
                            ["Part of the page", "Link text", "Link", "What is wrong", "What to do"],
                            [[escape(i["where"] or "On the page"), escape(i["text"]), _a(i["url"]),
                              escape(i["problem"]), escape(i["fix"])] for i in its]))
    else:
        H.append("<p>Nothing was found here.</p>")

    H.append("<h2>Fix once</h2>")
    if org["once"]:
        H.append("<p>Each of these is the same broken link on many pages. It is listed once because one "
                 "change fixes it everywhere. If your WordPress menu has no Appearance item, your login cannot "
                 "change menus or widgets; pass these rows to whoever manages the site.</p>")
        H.append(_table("Broken links that appear on many pages", ["Where", "Link text", "Link", "What is wrong",
                                                                   "What to do", "Pages"],
                        [[escape(g["where"]), escape(g["text"]), _a(g["url"]), escape(g["problem"]), escape(g["fix"]),
                          _pages_cell(site, g["pages"])] for g in org["once"]]))
    else:
        H.append("<p>Nothing was found here.</p>")

    H.append("<h2>Check these yourself</h2>")
    if org["check"]:
        H.append("<p>The check could not tell whether these work. Many sites refuse automated checks and load "
                 "normally in a browser. Open each one. If it loads, there is nothing to do.</p>")
        rows = [[_a(g["url"]), escape(g["problem"]), escape(g["text"]), escape(g["where"]),
                 _pages_cell(site, g["pages"])] for g in org["check"]]
        H.append(_table("Links to open yourself%s" % (" (first %d of %d; the workbook lists them all)" % (
            max_rows, len(rows)) if len(rows) > max_rows else ""),
            ["Link", "Why it could not be checked", "Link text", "Part of the page", "Pages"], rows[:max_rows]))
    else:
        H.append("<p>Nothing was found here.</p>")

    H.append("<h2>For %s</h2>" % escape(ctx.team))
    if org["team"]:
        H.append("<p>These broken links are in the header, the footer, a generated listing or other parts the "
                 "theme or a plugin writes. Editing a page will not fix them. Pass this list on. Each is listed "
                 "once however many pages it is on.</p>")
        H.append(_table("Broken links in the theme or generated parts",
                        ["Link", "What is wrong", "Where", "Link text", "Pages"],
                        [[_a(g["url"]), escape(("%s %s" % (g["detail"], g["problem"])).strip()), escape(g["where"]),
                          escape(g["text"]), _pages_cell(site, g["pages"])] for g in org["team"]]))
    else:
        H.append("<p>Nothing was found here.</p>")

    H.append('<h2 id="not-checked">What was not checked</h2><ul>')
    H += ["<li>%s</li>" % escape(n) for n in notes]
    H.append("</ul>")
    if org["skipped"]:
        rows = [[_a(g["url"]), escape(g["problem"]), _pages_cell(site, g["pages"])] for g in org["skipped"]]
        H.append(_table("Links that were not checked%s" % (" (first %d of %d; the workbook lists them all)" % (
            max_rows, len(rows)) if len(rows) > max_rows else ""), ["Link", "Why", "Pages"], rows[:max_rows]))

    H.append("<h2>About this report</h2><ul>")
    H.append("<li>Every link reported as broken was asked for twice. A link is called broken only when the "
             "answer was that the page is not there, that no site exists at that name, or that the link "
             "redirects without end. A refusal, a timeout or a server error is never reported as broken.</li>")
    H.append("<li>The workbook saved beside this report has the same lists as sheets you can sort and filter, "
             "and links.json has them for other tools.</li>")
    H.append("<li>Made with %s %s.</li>" % (_a(PROJECT_URL, "site-optimization"), VERSION))
    H.append("</ul></main></body></html>")
    return "\n".join(H)


def workbook_sheets(ctx, site, org, summary, notes):
    c = counts(org)

    def page_cell(page):
        return Link(page, site.page_label(page)) if page.startswith("http") else page

    def pages_cell(pages):
        return page_cell(pages[0]) if pages else ""

    T = [Styled("Broken link check", TITLE), Link(site.url), checked_line(summary), "",
         Styled("What is in this workbook", BOLD),
         "Fix these: %s on %s, in content you edit. Each failed twice." % (plural(c["fix"], "broken link"),
                                                                           plural(c["fix_pages"], "page")),
         "Fix once: %s that one change fixes on every page." % plural(c["fix_once"], "broken link"),
         "Check yourself: %s the check could not get a clear answer for." % plural(c["check"], "link"),
         "For your web team: %s in parts of the site that editing a page does not change." % plural(c["web_team"], "broken link"),
         "", Styled("How to fix a link", BOLD),
         "1. Click the page in the Page column to open it.",
         "2. Look in the part of the page the row names for the link text (Ctrl+F, or Cmd+F on a Mac).",
         "3. Sign in to WordPress, edit the page, and change or remove the link as \"What to do\" says. Then "
         "save the page.",
         "", Styled("What was not checked", BOLD)] + notes
    sheets = [("Start here", None, [[t] for t in T], [110])]
    if org["fix"]:
        sheets.append(("Fix these", ["Page", "Part of the page", "Link text", "Link", "What is wrong", "What to do"],
                       [[page_cell(i["page"]), i["where"] or "On the page", i["text"], Link(i["url"]), i["problem"],
                         i["fix"]] for i in org["fix"]], [36, 22, 30, 48, 38, 55]))
    if org["once"]:
        sheets.append(("Fix once", ["Where", "Link text", "Link", "What is wrong", "What to do", "Pages",
                                    "One page it is on"],
                       [[g["where"], g["text"], Link(g["url"]), g["problem"], g["fix"], len(g["pages"]),
                         pages_cell(g["pages"])] for g in org["once"]], [24, 30, 48, 38, 55, 8, 36]))
    if org["check"]:
        sheets.append(("Check yourself", ["Link", "Why it could not be checked", "What to do", "Link text",
                                          "Part of the page", "Pages", "One page it is on"],
                       [[Link(g["url"]), g["problem"], g["fix"], g["text"], g["where"], len(g["pages"]),
                         pages_cell(g["pages"])] for g in org["check"]], [48, 44, 44, 30, 22, 8, 36]))
    if org["team"]:
        sheets.append(("For your web team", ["Link", "What is wrong", "Why it is here", "Where", "Link text",
                                             "Pages", "One page it is on", "Second check"],
                       [[Link(g["url"]), g["detail"], g["problem"], g["where"], g["text"], len(g["pages"]),
                         pages_cell(g["pages"]), g["recheck"]] for g in org["team"]], [48, 36, 50, 24, 28, 8, 36, 18]))
    if org["skipped"]:
        sheets.append(("Not checked", ["Link", "Why", "Pages", "One page it is on"],
                       [[Link(g["url"]), g["problem"], len(g["pages"]), pages_cell(g["pages"])]
                        for g in org["skipped"]], [50, 60, 8, 36]))
    if summary.get("page_list"):
        sheets.append(("Pages read", ["Page", "Links on it", "Note"],
                       [[page_cell(p["url"]), p["links"], p["note"]] for p in summary["page_list"]], [50, 12, 50]))
    return sheets


def links_json(ctx, site, org, summary, notes):
    def row(i):
        return {k: i[k] for k in ("page", "where", "kind", "thing", "text", "url", "problem", "fix", "recheck")}

    def group(g, **more):
        out = {"url": g["url"], "where": g["where"], "kind": g["kind"], "text": g["text"], "problem": g["problem"],
               "fix": g["fix"], "pages": len(g["pages"]), "example_pages": g["pages"][:5], "recheck": g["recheck"]}
        out.update(more)
        return out

    return {"tool": "site-optimization", "skill": "broken-links", "version": VERSION, "site": site.url,
            "date": summary["date"].isoformat(), "source": summary.get("source", "crawl"),
            "profile": ctx.profile.get("_names") or [], "pages_read": summary.get("pages", 0),
            "links_checked": summary.get("links", 0), "pages_not_read": summary.get("left", 0),
            "pages_skipped_by_robots": len(summary.get("robots_pages") or []), "counts": counts(org),
            "not_checked": notes,
            "fix": [row(i) for i in org["fix"]],
            "fix_once": [group(g) for g in org["once"]],
            "check_yourself": [group(g) for g in org["check"]],
            "web_team": [group(g, what_is_wrong=g["detail"]) for g in org["team"]],
            "not_checked_links": [group(g) for g in org["skipped"]],
            "dropped": [{"url": i["url"], "page": i["page"], "reason": i["problem"]} for i in org["dropped"]]}


def write_reports(ctx, site, items, summary, out_dir, log):
    os.makedirs(out_dir, exist_ok=True)
    org = organize(items, site, summary.get("pages", 0))
    notes = not_checked(summary, org)
    base = os.path.join(out_dir, "%s-broken-links-%s" % (web.site_slug(site.url), summary["date"].isoformat()))
    paths = {"report": base + ".html", "workbook": base + ".xlsx", "data": os.path.join(out_dir, "links.json")}
    with open(paths["report"], "w", encoding="utf-8") as fh:
        fh.write(report_html(ctx, site, org, summary, notes))
    write_xlsx(paths["workbook"], workbook_sheets(ctx, site, org, summary, notes),
               title="Broken link check: %s" % site.url)
    with open(paths["data"], "w", encoding="utf-8") as fh:
        json.dump(links_json(ctx, site, org, summary, notes), fh, indent=1)
    c = counts(org)
    log("")
    log("To fix: %d on %s   fix once: %d   check yourself: %d   for the web team: %d   not checked: %d   "
        "worked on the second check or not visible: %d" % (c["fix"], plural(c["fix_pages"], "page"), c["fix_once"],
                                                           c["check"], c["web_team"], c["not_checked"], c["dropped"]))
    log("Report:   " + paths["report"])
    log("Workbook: " + paths["workbook"])
    log("Data:     " + paths["data"])
    return paths, org


# ---------------------------------------------------------------- commands

def _setup(args, url):
    site_url = web.normalize_url(url)
    profile = profiles.load(args.profile, site_url)
    ctx = Context(profile)
    site = Site(site_url, profile)
    log = (lambda m: None) if getattr(args, "quiet", False) else (lambda m: print(m, flush=True))
    return site, ctx, log


def _fetcher(site, ctx, args, log):
    robots = web.Robots(site.url, ignore=args.ignore_robots)
    gap = args.delay if args.delay is not None else max(1.0, robots.delay or 0.0, float(ctx.profile.get("page_gap") or 0))
    if args.delay is None and robots.delay and robots.delay > 1:
        log("This site's robots.txt asks automated visitors to wait %g seconds between requests, so this will "
            "take a while. If it is your own site, --delay 1 goes faster." % robots.delay)
    return Fetcher(site.url, robots, site_gap=gap, other_gap=args.external_delay, login=ctx.login,
                   timeout=args.timeout)


def _out_dir(args, site):
    return os.path.abspath(os.path.expanduser(args.out)) if args.out else run_folder(
        "links", "%s-%s" % (web.site_slug(site.url), datetime.date.today().isoformat()))


def _crawl(args, site, ctx, fetcher, out_dir, log):
    if not fetcher.allowed(site.url):
        sys.exit("Nothing was checked at %s: %s. If it is your own site, run again with --ignore-robots."
                 % (site.url, fetcher.robots.stay_out()))
    log("Reading %s, up to %d pages" % (site.url, args.max_pages))
    result = crawl(site, fetcher, ctx, args.max_pages, args.max_links, log)
    if result["failed"]:
        first = result["pages"][0] if result["pages"] else {"note": "no answer"}
        sys.exit("The start page %s could not be read: %s. Nothing was checked.%s" % (
            site.url, first["note"], " Check the address it redirects to instead." if "redirects to" in first["note"] else ""))
    os.makedirs(out_dir, exist_ok=True)
    today = datetime.date.today().isoformat()
    csv_path = os.path.join(out_dir, "%s-crawl-%s.csv" % (web.site_slug(site.url), today))
    write_csv(csv_path, result["rows"])
    summary = {"site": site.url, "date": today, "source": "crawl", "csv": os.path.basename(csv_path),
               "pages": len(result["parsed"]),
               "page_list": result["pages"], "links": result["links"], "left": result["left"],
               "max_pages": args.max_pages, "max_links": args.max_links, "robots_pages": result["robots_pages"],
               "variant_skips": result["variant_skips"], "over_limit": result["over_limit"],
               "stopped": result["stopped"], "profile": ctx.profile.get("_names") or [], "version": VERSION,
               "requests": sum(fetcher.requests.values())}
    with open(os.path.join(out_dir, "crawl-summary.json"), "w", encoding="utf-8") as fh:
        json.dump(summary, fh, indent=1)
    log("Crawl:    " + csv_path)
    return result, summary, csv_path


def _reduce(site, ctx, fetcher, rows, summary, out_dir, log, parsed=None):
    flagged = flagged_items(rows)
    chk = Checker(site, fetcher, ctx.tables)
    chk.seed(parsed or {})
    items = reduce_items(flagged, site, chk, log)
    summary = dict(summary, date=datetime.date.fromisoformat(summary["date"]), flagged=len({i["url"] for i in flagged}))
    return write_reports(ctx, site, items, summary, out_dir, log)


def cmd_preflight(args):
    site, ctx, _log = _setup(args, args.url)
    ok = sys.version_info >= (3, 9)
    print("Python:  %d.%d%s" % (sys.version_info[0], sys.version_info[1], "" if ok else " (3.9 or newer is needed)"))
    loads, why = web.probe(site.url, ctx.profile)
    print("Site:    %s" % why)
    if "CERTIFICATE_VERIFY_FAILED" in why:
        print("         This Python cannot verify secure sites. On a Mac with Python from python.org, run "
              "\"Install Certificates.command\" in the Python folder under Applications, then try again.")
    robots = web.Robots(site.url)
    allowed = robots.allowed(site.url)
    why = robots.stay_out()
    print("Robots:  %s" % ("robots.txt allows the check." if allowed else
                           "%s. If it is your own site, add --ignore-robots to the scan." % (why[0].upper() + why[1:])))
    print("Pace:    %s" % web.robots_pace(robots, per_page=1.0, faster=1)[1])
    if ctx.profile.get("_names"):
        print("Profile: %s" % ", ".join(ctx.profile["_names"]))
    print("No browser is needed for this check.")
    return 0 if (ok and loads and allowed) else 1


def cmd_crawl(args):
    site, ctx, log = _setup(args, args.url)
    _crawl(args, site, ctx, _fetcher(site, ctx, args, log), _out_dir(args, site), log)
    return 0


def cmd_scan(args):
    site, ctx, log = _setup(args, args.url)
    fetcher, out_dir = _fetcher(site, ctx, args, log), _out_dir(args, site)
    result, summary, _csv = _crawl(args, site, ctx, fetcher, out_dir, log)
    _reduce(site, ctx, fetcher, [dict(r, page=r["On page"], text=r["link text"]) for r in result["rows"]],
            summary, out_dir, log, result["parsed"])
    return 0


def cmd_reduce(args):
    path = os.path.abspath(os.path.expanduser(args.csv))
    if not os.path.isfile(path):
        sys.exit("%s is not a file. Give the CSV a crawl wrote." % args.csv)
    rows = read_csv(path)
    summary = {"date": datetime.date.today().isoformat(), "source": "csv"}
    side = os.path.join(os.path.dirname(path), "crawl-summary.json")
    if os.path.isfile(side):
        with open(side, encoding="utf-8") as fh:
            saved = json.load(fh)
        if saved.get("csv") == os.path.basename(path):
            summary = saved
    url = args.url or summary.get("site")
    if not url:
        sys.exit("Which site is this file about? Add --url with the site's address, for example "
                 "--url https://www.example.edu/department/")
    if args.profile is None and summary.get("profile"):
        args.profile = summary["profile"]
    site, ctx, log = _setup(args, url)
    out_dir = os.path.abspath(os.path.expanduser(args.out)) if args.out else os.path.dirname(path)
    _reduce(site, ctx, _fetcher(site, ctx, args, log), rows, summary, out_dir, log)
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="linkcheck", description="Find the broken links on a website and say "
                                 "where each one is and what to do about it.")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p, requests=True):
        p.add_argument("--profile", action="append", help="an organization profile by name or path; repeat to "
                       "layer several; \"none\" turns off the automatic choice")
        if requests:
            p.add_argument("--out", help="folder for the results (default: Documents/site-optimization/links/<site>-<date>)")
            p.add_argument("--delay", type=float, default=None, help="seconds between requests to the site "
                           "(default: 1, or what the site's robots.txt asks for)")
            p.add_argument("--external-delay", type=float, default=1.0, help="seconds between requests to any "
                           "one other site (default: 1)")
            p.add_argument("--timeout", type=float, default=20, help="seconds to wait for an answer (default: 20)")
            p.add_argument("--ignore-robots", action="store_true", help="check addresses the site's robots.txt "
                           "asks robots to skip; for your own site only")
            p.add_argument("--quiet", action="store_true")

    def limits(p):
        p.add_argument("--max-pages", type=int, default=150, help="stop reading pages after this many (default: 150)")
        p.add_argument("--max-links", type=int, default=5000, help="stop checking links after this many (default: 5000)")

    p = sub.add_parser("preflight", help="check that the start page loads for a visitor and robots.txt allows the check")
    p.add_argument("url")
    common(p, requests=False)
    p.set_defaults(fn=cmd_preflight)

    p = sub.add_parser("scan", help="read the site, check its links twice, and write the report")
    p.add_argument("url")
    common(p)
    limits(p)
    p.set_defaults(fn=cmd_scan)

    p = sub.add_parser("crawl", help="read the site and write a CSV of every link and its result")
    p.add_argument("url")
    common(p)
    limits(p)
    p.set_defaults(fn=cmd_crawl)

    p = sub.add_parser("reduce", help="check a crawl CSV's flagged links again and write the report")
    p.add_argument("csv", help="a CSV from the crawl command, or a broken-links export from another crawler")
    p.add_argument("--url", help="the site's address, when the CSV did not come from this tool's crawl")
    common(p)
    p.set_defaults(fn=cmd_reduce)

    args = ap.parse_args(argv)
    return args.fn(args)
