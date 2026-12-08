"""Polite fetching and URL handling shared by the checks.

Polite means: say who is asking (the User-Agent names this tool and links to it), obey
robots.txt unless the site's owner says otherwise, wait between requests, and stay inside the
site that was asked about.
"""

import contextlib
import re
import time
import urllib.error
import urllib.parse
import urllib.request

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


# Campaign and click parameters, and WordPress's reply, share and print links: the same page
# under another address.
TRACKING = re.compile(r"^(utm_[a-z0-9_]*|fbclid|gclid|mc_cid|mc_eid|replytocom|share|print|amp)$", re.I)
# Calendars and filters make endless addresses for one page; a few of each are enough.
MAX_QUERY_VARIANTS = 5


def page_query(query):
    """A query string without its tracking parameters; what is left can select another page
    (WordPress's ?page_id=12, for one)."""
    return "&".join(part for part in query.split("&") if part and not TRACKING.match(part.split("=", 1)[0]))


def normalize_url(url, keep_query=False):
    """A site address as typed, made whole: scheme added, a folder path given its slash. With
    `keep_query`, for one page's address, a query string that selects the page is kept."""
    url = url.strip()
    if "://" not in url:
        url = "https://" + url
    p = urllib.parse.urlsplit(url)
    path = p.path or "/"
    last = path.rsplit("/", 1)[-1]
    if not path.endswith("/") and "." not in last:
        path += "/"
    return urllib.parse.urlunsplit((p.scheme.lower(), browser_host(p), path,
                                    page_query(p.query) if keep_query else "", ""))


def browser_host(parts):
    """The host as a browser writes it in links: lowercase, an international name in its ASCII
    (punycode) form, and the port kept."""
    host = parts.hostname or ""
    try:
        host = host.encode("idna").decode("ascii")
    except UnicodeError:
        pass
    if ":" in host:                           # an IPv6 address keeps its brackets
        host = "[%s]" % host
    try:
        port = parts.port
    except ValueError:
        port = None
    return host + (":%d" % port if port else "")


def site_slug(url):
    p = urllib.parse.urlsplit(url)
    parts = [s for s in p.path.split("/") if s]
    base = "-".join(parts) if parts else p.netloc.split(":")[0]
    return re.sub(r"[^A-Za-z0-9._-]+", "-", base).strip("-") or "site"


def in_site(url, start):
    p, s = urllib.parse.urlsplit(url), urllib.parse.urlsplit(start)
    return p.scheme in ("http", "https") and p.netloc == s.netloc and p.path.startswith(s.path)


def within_site(url, start, aliases=()):
    """Whether a page a browser landed on is still part of the site that was asked for: an
    http(s) address on the same host (or one a profile names as the same, such as staging and
    live) under the start folder. A redirect anywhere else is another site's page."""
    p, s = urllib.parse.urlsplit(url), urllib.parse.urlsplit(start)
    if p.scheme not in ("http", "https"):
        return False
    a, b = p.netloc.lower(), s.netloc.lower()
    same = a == b or any(a.replace(x, y) == b.replace(x, y) for x, y in (aliases or ()))
    return same and (p.path.startswith(s.path) or p.path + "/" == s.path)


def clean_page_url(url, start, skip=SKIP_PATH, keep_query=False):
    """The page address a visitor would share: no fragment, no tracking parameters (with
    `keep_query`) or no query at all, inside the site. None for anything that is not a page of
    this site."""
    if not in_site(url, start):
        return None
    p, s = urllib.parse.urlsplit(url), urllib.parse.urlsplit(start)
    if FILE_EXT.search(p.path) or (skip and skip.search(p.path[len(s.path) - 1:])):
        return None
    return urllib.parse.urlunsplit((p.scheme, p.netloc, p.path, page_query(p.query) if keep_query else "", ""))


class QueryVariants(object):
    """Counts the query strings seen for each path, so a calendar or filter page is read a few
    times and not once per date."""

    def __init__(self, limit=MAX_QUERY_VARIANTS):
        self.limit, self.seen, self.skipped = limit, {}, 0

    def allow(self, url):
        p = urllib.parse.urlsplit(url)
        if not p.query:
            return True
        known = self.seen.setdefault(p.path, set())
        if p.query in known:
            return True
        if len(known) >= self.limit:
            self.skipped += 1
            return False
        known.add(p.query)
        return True


def page_label(url, start):
    p, s = urllib.parse.urlsplit(url), urllib.parse.urlsplit(start)
    if p.netloc == s.netloc and p.path.startswith(s.path):
        return (p.path[len(s.path):] + ("?" + p.query if p.query else "")) or "Home page"
    return url


def login_pattern(profile=None):
    extra = (profile or {}).get("login_pattern")
    return re.compile(LOGIN.pattern + ("|" + extra if extra else ""), re.I)


class Robots(object):
    """robots.txt for one site, read as RFC 9309 says. A missing file (an answer in the 400s)
    allows everything. A server error or no answer, after one retry, closes the whole site, as
    RFC 9309 section 2.3.1.4 requires; `closed` then says why. `ignore` is for an owner
    checking their own site.

    The standard library's parser does not understand `*` and `$` in paths, so a rule such as
    `Disallow: /*/events/` was never obeyed; the rules are matched here instead. The group for
    this tool's name is used when there is one, otherwise the `*` group; the longest matching
    rule decides, and Allow wins a tie."""

    def __init__(self, start, ignore=False, timeout=15):
        self.ignore, self.loaded, self.delay, self.closed = ignore, False, None, ""
        self.rules = []                       # (allow, pattern, compiled), for the chosen group
        if ignore:
            return
        p = urllib.parse.urlsplit(start)
        url = urllib.parse.urlunsplit((p.scheme, p.netloc, "/robots.txt", "", ""))
        for attempt in (1, 2):
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": HTTP_UA}),
                                            timeout=timeout) as r:
                    text = r.read(512 << 10).decode("utf-8", "replace")
            except urllib.error.HTTPError as e:
                if e.code < 500:              # missing, forbidden or too many redirects: no rules
                    return
                why = "the server answered with an error, HTTP %d" % e.code
            except ValueError:                # not a web address; nothing will load anyway
                return
            except (urllib.error.URLError, OSError) as e:
                why = "the server did not answer (%s)" % getattr(e, "reason", e)
            else:
                self.parse(text)
                return
            if attempt == 1:
                time.sleep(2)
        self.closed = ("robots.txt could not be read (%s), and the robots.txt standard says to stay out of "
                       "a site until it can be" % why)

    def stay_out(self):
        """Why a page is not read, as the end of a sentence."""
        return self.closed or "robots.txt asks automated visitors to stay out"

    def parse(self, text):
        groups, agents, rules, in_rules = [], [], [], False
        for raw in text.splitlines():
            line = raw.split("#", 1)[0].strip()
            if ":" not in line:
                continue
            key, value = (x.strip() for x in line.split(":", 1))
            key = key.lower()
            if key == "user-agent":
                if in_rules:
                    groups.append((agents, rules))
                    agents, rules, in_rules = [], [], False
                agents.append(value.lower())
            elif key in ("allow", "disallow", "crawl-delay") and agents:
                in_rules = True
                rules.append((key, value))
        if agents:
            groups.append((agents, rules))
        name = ROBOTS_NAME.lower()
        mine = [r for a, r in groups if name in a]
        chosen = mine or [r for a, r in groups if "*" in a]
        self.rules, self.delay = [], None
        for rules in chosen:
            for key, value in rules:
                if key == "crawl-delay":
                    try:
                        self.delay = max(self.delay or 0.0, float(value))
                    except ValueError:
                        pass
                elif value:
                    self.rules.append((key == "allow", value, _robots_pattern(value)))
        self.loaded = True

    def allowed(self, url):
        if self.ignore:
            return True
        if self.closed:
            return False
        if not self.loaded:
            return True
        p = urllib.parse.urlsplit(url)
        path = (p.path or "/") + ("?" + p.query if p.query else "")
        if path == "/robots.txt":
            return True
        best = None
        for allow, pattern, rx in self.rules:
            if rx.match(path):
                key = (len(pattern), allow)
                if best is None or key > best:
                    best = key
        return best is None or best[1]


def _robots_pattern(value):
    """A robots.txt path as a regular expression: `*` is any run of characters and a final `$`
    ends the match; everything else is literal and matched from the start of the path."""
    anchored = value.endswith("$")
    body = value[:-1] if anchored else value
    return re.compile("".join(".*" if c == "*" else re.escape(c) for c in body) + ("$" if anchored else ""))


def duration_text(seconds):
    """A rough length of time in words: "about 40 minutes", "about 1 hour 40 minutes"."""
    minutes = max(1, int(round(seconds / 60.0)))
    if minutes < 60:
        return "about %d minute%s" % (minutes, "" if minutes == 1 else "s")
    hours, minutes = divmod(minutes, 60)
    text = "about %d hour%s" % (hours, "" if hours == 1 else "s")
    return text + (" %d minutes" % minutes if minutes else "")


def robots_pace(robots, per_page, faster):
    """What robots.txt means for how long a check takes, said before the check starts.

    `per_page` is the seconds a page takes without any requested wait; `faster` is the
    --delay to suggest for the person's own site. Returns (fine, text): fine is False when
    robots.txt keeps the check out or makes it markedly slower."""
    if robots.ignore:
        return True, "robots.txt is being ignored (--ignore-robots)."
    if robots.closed:
        return False, ("%s. If the site is yours, --ignore-robots checks it anyway; otherwise try again "
                       "later." % (robots.closed[0].upper() + robots.closed[1:]))
    if not robots.loaded:
        return True, "The site has no robots.txt, so nothing slows the check down."
    delay = robots.delay or 0.0
    if delay <= per_page:
        return True, "robots.txt asks for no wait longer than the check already takes between pages."
    return False, ("robots.txt asks automated visitors to wait %g seconds between pages, so 150 pages (the "
                   "default limit) take %s and 400 pages take %s. If the site is yours, --delay %g goes faster."
                   % (delay, duration_text(150 * delay), duration_text(400 * delay), faster))


class Pacer(object):
    """At least `gap` seconds between two requests to the same host. Made through
    `request()`, the pause counts from the end of the previous request, so the requests
    reach the site at least `gap` apart however long each one took to connect. It times
    with perf_counter, which no clock change moves and which is precise on Windows, and
    sleeps again if a sleep ends early."""

    def __init__(self, gap=1.0):
        self.gap, self._last = gap, {}

    def wait(self, url):
        host = urllib.parse.urlsplit(url).netloc
        last = self._last.get(host)
        if last is not None:
            while True:
                left = self.gap - (time.perf_counter() - last)
                if left <= 0:
                    break
                time.sleep(left)
        self._last[host] = time.perf_counter()

    @contextlib.contextmanager
    def request(self, url):
        """Wait for the host's turn, make the request inside the block, and count the next
        pause from when it ended."""
        self.wait(url)
        try:
            yield
        finally:
            self._last[urllib.parse.urlsplit(url).netloc] = time.perf_counter()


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
