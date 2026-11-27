"""Polite fetching and URL handling shared by the checks.

Polite means: say who is asking (the User-Agent names this tool and links to it), obey
robots.txt unless the site's owner says otherwise, wait between requests, and stay inside the
site that was asked about.
"""

import re
import time
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser

from . import AGENT_TOKEN

HTTP_UA = "Mozilla/5.0 (compatible; %s)" % AGENT_TOKEN
ROBOTS_NAME = "site-optimization"

# Paths that are not pages an editor writes: generated listings and archives, WordPress
# machinery, uploaded files.
SKIP_PATH = re.compile(r"/(calendar|events|category|tag|page|archive|author|feed|wp-admin|wp-json|wp-content|"
                       r"wp-includes|files|comments)/|/wp-login\.php|/xmlrpc\.php|/\d{4}/(\d{2}/)?$", re.I)
FILE_EXT = re.compile(r"\.(pdf|docx?|xlsx?|pptx?|csv|txt|rtf|zip|png|jpe?g|gif|svg|webp|heic|mp3|mp4|m4a|mov|"
                      r"ics|xml|json)$", re.I)
LOGIN = re.compile(r"wp-login\.php|/idp/|/saml|/oauth|/cas/login|accounts\.google\.com|login\.microsoftonline\.com", re.I)


def normalize_url(url):
    """A site address as typed, made whole: scheme added, a folder path given its slash."""
    url = url.strip()
    if "://" not in url:
        url = "https://" + url
    p = urllib.parse.urlsplit(url)
    path = p.path or "/"
    last = path.rsplit("/", 1)[-1]
    if not path.endswith("/") and "." not in last:
        path += "/"
    return urllib.parse.urlunsplit((p.scheme, p.netloc, path, "", ""))


def site_slug(url):
    p = urllib.parse.urlsplit(url)
    parts = [s for s in p.path.split("/") if s]
    base = "-".join(parts) if parts else p.netloc.split(":")[0]
    return re.sub(r"[^A-Za-z0-9._-]+", "-", base).strip("-") or "site"


def in_site(url, start):
    p, s = urllib.parse.urlsplit(url), urllib.parse.urlsplit(start)
    return p.scheme in ("http", "https") and p.netloc == s.netloc and p.path.startswith(s.path)


def clean_page_url(url, start, skip=SKIP_PATH):
    """The page address a visitor would share: no fragment, no query, inside the site. None
    for anything that is not a page of this site."""
    if not in_site(url, start):
        return None
    p, s = urllib.parse.urlsplit(url), urllib.parse.urlsplit(start)
    if FILE_EXT.search(p.path) or (skip and skip.search(p.path[len(s.path) - 1:])):
        return None
    return urllib.parse.urlunsplit((p.scheme, p.netloc, p.path, "", ""))


def page_label(url, start):
    p, s = urllib.parse.urlsplit(url), urllib.parse.urlsplit(start)
    if p.netloc == s.netloc and p.path.startswith(s.path):
        return p.path[len(s.path):] or "Home page"
    return url


def login_pattern(profile=None):
    extra = (profile or {}).get("login_pattern")
    return re.compile(LOGIN.pattern + ("|" + extra if extra else ""), re.I)


class Robots(object):
    """robots.txt for one site. Unreadable or missing means everything is allowed, as the
    standard says; `ignore` is for an owner checking their own site."""

    def __init__(self, start, ignore=False, timeout=15):
        self.ignore, self.loaded, self.delay = ignore, False, None
        self._rp = urllib.robotparser.RobotFileParser()
        if ignore:
            return
        p = urllib.parse.urlsplit(start)
        url = urllib.parse.urlunsplit((p.scheme, p.netloc, "/robots.txt", "", ""))
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": HTTP_UA}),
                                        timeout=timeout) as r:
                text = r.read(512 << 10).decode("utf-8", "replace")
        except (urllib.error.URLError, OSError, ValueError):
            return
        self._rp.parse(text.splitlines())
        self.loaded = True
        try:
            d = self._rp.crawl_delay(ROBOTS_NAME)
            self.delay = float(d) if d else None
        except (TypeError, ValueError):
            self.delay = None

    def allowed(self, url):
        return self.ignore or not self.loaded or self._rp.can_fetch(ROBOTS_NAME, url)


class Pacer(object):
    """At least `gap` seconds between the starts of two requests to the same host."""

    def __init__(self, gap=1.0):
        self.gap, self._last = gap, {}

    def wait(self, url):
        host = urllib.parse.urlsplit(url).netloc
        left = self.gap - (time.time() - self._last.get(host, 0))
        if left > 0:
            time.sleep(left)
        self._last[host] = time.time()


def http_get(url, timeout=30, max_bytes=None, headers=None, method="GET"):
    """(status, final URL, headers, body) or raises urllib.error.URLError / OSError."""
    h = {"User-Agent": HTTP_UA, "Accept": "*/*"}
    h.update(headers or {})
    req = urllib.request.Request(url, headers=h, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read(max_bytes + 1) if max_bytes else r.read()
            return r.status, r.geturl(), r.headers, body
    except urllib.error.HTTPError as e:
        return e.code, e.geturl() or url, e.headers, b""


def probe(url, profile=None):
    """Can a visitor who is not signed in load the start page? (ok, plain sentence)."""
    try:
        status, final, _h, _b = http_get(url, max_bytes=1 << 16)
    except (urllib.error.URLError, OSError) as e:
        return False, "%s could not be loaded (%s)." % (url, getattr(e, "reason", e))
    if status >= 400:
        return False, "%s answered with an error (HTTP %s)." % (url, status)
    if login_pattern(profile).search(final):
        return False, ("%s sends visitors to a sign-in page. Only pages the public can open can be checked "
                       "this way." % url)
    if not urllib.parse.urlsplit(final).path.startswith(urllib.parse.urlsplit(url).path):
        return False, "%s redirects to %s, outside the site. Check that address instead." % (url, final)
    return True, "The start page loads (HTTP %s)." % status
