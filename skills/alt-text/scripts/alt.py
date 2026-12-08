#!/usr/bin/env python3
"""Helper for the alt-text skill. Python 3.9+, standard library only.

The main path needs only the site's public address:

  check SITE                          does the site load, can its images be listed, which guidance applies
  inventory SITE [--out DIR]          list images with missing, empty or weak alt text: through the public
                                      WordPress REST API, or from the pages themselves when there is none;
                                      --urls / --pages for a few pages instead of the whole site
  summary INV                         counts, and the pages with the most images to decide
  count INV [AFTER_INV]               images with no alt, empty alt and file-name alt; with two inventories,
                                      before and after
  page URL [--inv INV]                every <img> a visitor gets on one page, theme included
  fetch-images INV                    save one copy of each image at a size that can be looked at
  read-through INV PROPOSALS          each page as a listener meets it, with the drafted alt text in place
  sheet INV PROPOSALS [--open]        the review page: one decision per image, made by a person
  fix-list INV DECISIONS              what to change and where to click, as a web page and a workbook,
                                      plus decisions.json

For someone with WP-CLI on the server (see references/developer-wp-cli.md):

  parse RAW [-o OUT]                  pull the JSON out of WP-CLI output (PHP notices are ignored)
  build-apply INV DECISIONS [-o PHP]  one PHP file for `wp eval-file -`, decisions inside it
  report APPLY_OUT --dir DIR          backups, and a change log of what was written
  build-restore RESULT [-o PHP]       undo an apply from its backup
  score-compare BEFORE AFTER [-o MD]  table from two scripts/dev/alt-score.mjs runs

INV is inventory JSON from `inventory`, or from alt-inventory.php after `parse`. PROPOSALS and
DECISIONS are the same file: drafted alt text, with a person's decision on each once reviewed.
Files a command writes go beside the inventory unless told otherwise, and `inventory` writes
to Documents/site-optimization/alt-text/<site>-<date>/ unless --out names a folder.

Commands that read a site take --delay (seconds between requests, default 1), --ignore-robots
(for the person's own site), and for local development sites --insecure (accept a self-signed
certificate) and --connect-to HOST:PORT:ADDR:PORT (reach HOST:PORT at ADDR:PORT, as curl does).
"""
import os
import sys

if sys.version_info < (3, 9):
    sys.exit("This needs Python 3.9 or newer; this is Python %d.%d. Install a current Python from "
             "https://www.python.org/downloads/ and try again." % sys.version_info[:2])

import argparse  # noqa: E402
import base64  # noqa: E402
import datetime  # noqa: E402
import hashlib  # noqa: E402
import html  # noqa: E402
import ipaddress  # noqa: E402
import json  # noqa: E402
import pathlib  # noqa: E402
import re  # noqa: E402
import socket  # noqa: E402
import ssl  # noqa: E402
import urllib.error  # noqa: E402
import urllib.parse  # noqa: E402
import urllib.request  # noqa: E402
import webbrowser  # noqa: E402
from html.parser import HTMLParser  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
for lib in (os.path.join(HERE, "lib"), os.path.join(HERE, "..", "..", "..", "lib")):
    if os.path.isdir(os.path.join(lib, "sclib")):
        sys.path.insert(0, os.path.abspath(lib))
        break
else:
    sys.exit("The shared library folder (lib/sclib) is missing. Reinstall the site-optimization plugin.")

import sclib  # noqa: E402
from sclib import alt as altlib  # noqa: E402
from sclib import crawl as web  # noqa: E402
from sclib import profiles  # noqa: E402
from sclib.alt import file_stem, in_mode, original_of, state_of  # noqa: E402
from sclib.xlsx import BOLD, TITLE, Link, Styled, write_xlsx  # noqa: E402

SSL_CONTEXT = None  # set by --insecure
CONNECT_TO = {}     # (host, port) -> (addr, port), set by --connect-to
_getaddrinfo = socket.getaddrinfo
PACER = web.Pacer(1.0)  # the wait between two requests to one host; --delay changes it
BEGIN, END = "@@ALT-JSON-BEGIN@@", "@@ALT-JSON-END@@"
MAX_IMAGE_BYTES = 4 << 20   # an image file larger than this is not fetched for viewing
MAX_PAGE_BYTES = 16 << 20   # nor a web page or REST answer larger than this
MAX_LIST_BYTES = 64 << 20   # nor one page of a REST listing (100 posts with their content)
MAX_IMAGE_PIXELS = 8000     # nor one longer than this on a side
PIXEL = 2                   # an image this small in both directions is a tracking pixel or spacer


def _mapped_getaddrinfo(host, port, *args, **kwargs):
    # Only the connection is redirected: the Host header and TLS name stay the site's own.
    try:
        target = CONNECT_TO.get((str(host).lower(), int(port)))
    except (TypeError, ValueError):
        target = None
    return _getaddrinfo(*(target or (host, port)), *args, **kwargs)


def set_network(a):
    global SSL_CONTEXT
    if getattr(a, "insecure", False):
        SSL_CONTEXT = ssl._create_unverified_context()
    for spec in getattr(a, "connect_to", None) or []:
        parts = spec.split(":")
        if len(parts) != 4 or not parts[1].isdigit() or not parts[3].isdigit():
            die("--connect-to takes HOST:PORT:ADDR:PORT, for example example.localhost:443:127.0.0.1:8443")
        CONNECT_TO[(parts[0].lower(), int(parts[1]))] = (parts[2], int(parts[3]))
    if CONNECT_TO:
        socket.getaddrinfo = _mapped_getaddrinfo
    if getattr(a, "delay", None) is not None:
        PACER.gap = a.delay


def die(msg, code=1):
    print(msg, file=sys.stderr)
    sys.exit(code)


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


_LONE_SURROGATE = re.compile("[\ud800-\udfff]")


def clean_text(text):
    """Text that can be written as UTF-8: a lone surrogate (JSON can carry one, as "\\ud800")
    becomes U+FFFD."""
    return _LONE_SURROGATE.sub("\ufffd", text)


def json_text(obj, **kw):
    return clean_text(json.dumps(obj, ensure_ascii=False, **kw))


def write_text(path, text):
    with open(path, "w", encoding="utf-8") as f:
        f.write(clean_text(text))


def save(obj, path):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(json_text(obj, indent=1))
    os.replace(tmp, path)


def beside(path, name):
    """A file in the same folder as `path`: where a run keeps its files together."""
    return os.path.join(os.path.dirname(os.path.abspath(path)), name)


def plural(n, one, many=None):
    return "%d %s" % (n, one if n == 1 else (many or one + "s"))


def now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def long_date(d):
    return "%s %d, %d" % (d.strftime("%B"), d.day, d.year)


REQUESTS = 0  # HTTP requests made by this run, reported by the commands that read live sites


class TooBig(ValueError):
    """A response larger than the caller's byte limit. `size` is the declared size, if any."""

    def __init__(self, size=None, limit=None):
        ValueError.__init__(self, "larger than the %s limit" % megabytes(limit) if limit else "too large")
        self.size = size


class Refused(ValueError):
    """An address this run will not request: see refusal()."""


# The site being read: its host name, and the kinds of address it resolves to. Set by
# guard_site() before a command makes its first request.
SITE_HOST, SITE_KINDS = "", frozenset()


def address_kind(addr):
    """public, loopback, private, link-local or reserved, for one IP address."""
    try:
        ip = ipaddress.ip_address(str(addr).split("%", 1)[0])
    except ValueError:
        return "reserved"
    if ip.version == 6 and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    if ip.is_loopback:
        return "loopback"
    if ip.is_link_local:
        return "link-local"
    if ip.is_multicast or ip.is_unspecified or ip.is_reserved:
        return "reserved"
    if ip.is_private:
        return "private"
    return "public" if ip.is_global else "reserved"


def host_kinds(host, port):
    """{(address, kind)} for every address the host name resolves to; empty when it does not."""
    try:
        infos = socket.getaddrinfo(host, port, 0, socket.SOCK_STREAM)
    except (socket.gaierror, UnicodeError, OSError):
        return set()
    return {(i[4][0], address_kind(i[4][0])) for i in infos}


def _host_port(url):
    p = urllib.parse.urlsplit(url)
    try:
        port = p.port
    except ValueError:
        port = None
    return (p.hostname or "").lower(), port or (443 if p.scheme.lower() == "https" else 80)


def guard_site(url):
    """Record the site this run reads. Its own host name is always allowed, and when the site
    itself sits on a loopback or private address, so do other hosts on that kind of address
    (a local development site and its image host)."""
    global SITE_HOST, SITE_KINDS
    host, port = _host_port(url)
    SITE_HOST = host
    SITE_KINDS = frozenset(k for _, k in host_kinds(host, port)) if host else frozenset()


def refusal(url):
    """Why this address is not requested, or None. Only http and https are requested, and a host
    other than the site's is requested only when every address it resolves to is public, or is
    of the same loopback or private kind as the site's own: never link-local (169.254.169.254,
    the cloud metadata address, is one) or reserved."""
    if not re.match(r"^https?://", url or "", re.I):
        return "not an http(s) address: %r" % (url,)
    host, port = _host_port(url)
    if not host:
        return "no host name in %r" % (url,)
    if host == SITE_HOST:
        return None
    for addr, kind in sorted(host_kinds(host, port)):
        if kind == "public" or (kind in ("loopback", "private") and kind in SITE_KINDS):
            continue
        return "%s is on a %s network address (%s), and the site is not" % (host, kind, addr)
    return None


class _CheckedRedirects(urllib.request.HTTPRedirectHandler):
    """Follows a redirect only to an address refusal() allows."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        why = refusal(newurl)
        if why:
            fp.close()
            raise Refused("redirect not followed: " + why)
        return urllib.request.HTTPRedirectHandler.redirect_request(self, req, fp, code, msg, headers, newurl)


def http_get(url, binary=False, timeout=30, max_bytes=None):
    """(body, headers); headers.final_url is the address after any redirect. Waits its turn
    first, so no host gets two requests closer together than --delay. Refuses an address, or
    a redirect hop, that refusal() names, and a body over max_bytes (MAX_PAGE_BYTES unless
    given)."""
    global REQUESTS
    why = refusal(url)
    if why:
        raise Refused(why)
    max_bytes = max_bytes or MAX_PAGE_BYTES
    # File names can hold characters a URL may not carry raw (spaces, U+202F from macOS
    # screenshot names); encode those and leave existing %XX escapes alone.
    url = urllib.parse.quote(url, safe=":/?#[]@!$&'()*+,;=%~")
    req = urllib.request.Request(url, headers={"User-Agent": web.HTTP_UA, "Accept": "*/*"})
    opener = urllib.request.build_opener(urllib.request.HTTPSHandler(context=SSL_CONTEXT), _CheckedRedirects())
    PACER.wait(url)
    REQUESTS += 1
    with opener.open(req, timeout=timeout) as r:
        declared = r.headers.get("Content-Length") or ""
        if declared.isdigit() and int(declared) > max_bytes:
            raise TooBig(int(declared), max_bytes)
        body = r.read(max_bytes + 1)
        if len(body) > max_bytes:
            raise TooBig(None, max_bytes)
        r.headers.final_url = r.geturl()
        return (body if binary else body.decode(r.headers.get_content_charset() or "utf-8", "replace")), r.headers


def abs_src(r, inv):
    """The record's image address made absolute. Content often stores root-relative paths
    (/dept/files/...), which resolve against the page the image sits on."""
    return urllib.parse.urljoin(r.get("permalink") or inv.get("site") or "", r.get("src") or "")


def proposals_of(doc):
    return doc["proposals"] if isinstance(doc, dict) else doc


def guidance(site):
    """[(profile name, path)] for each organization profile that covers this site and has its
    own alt-text.md. Whoever drafts reads those files after the general writing guide."""
    out = []
    for name in profiles.matching(site or ""):
        path = os.path.join(profiles.PROFILES, name, "alt-text.md")
        if os.path.isfile(path):
            out.append((name, path))
    return out


def print_guidance(site):
    for name, path in guidance(site):
        print("Organization guidance (%s): read %s before drafting." % (name, path))


# ---------------------------------------------------------------- parse / summary / count

def cmd_parse(a):
    with open(a.raw, encoding="utf-8", errors="replace") as f:
        raw = f.read()
    # The scripts print each marker on a line of its own around one line of JSON. JSON keeps
    # a line break inside a string as \n, so marker text quoted in page content is never on a
    # line of its own, and a block is only a marker line, one line, and a marker line.
    blocks = list(re.finditer(r"(?:^|\n)%s\r?\n([^\r\n]*)\r?\n%s(?=\r?\n|$)" % (re.escape(BEGIN), re.escape(END)), raw))
    if not blocks:
        tail = raw.strip().splitlines()[-15:]
        die("No alt-text JSON in that output. Last lines:\n" + "\n".join(tail))
    m = blocks[-1]
    try:
        doc = json.loads(m.group(1))
    except ValueError as e:
        die("The alt-text JSON in that output is incomplete (%s). Run the script again." % e)
    if not isinstance(doc, dict):
        die("The alt-text JSON in that output is not an object.")
    if doc.get("error"):
        die("The script refused: " + doc["error"])
    noise = (raw[:m.start()] + raw[m.end():]).strip()
    if a.out:
        save(doc, a.out)
    print(json_text({k: doc.get(k) for k in ("tool", "site", "blog_id", "wp_version", "applied", "counts") if k in doc}))
    if noise:
        print("(ignored %d lines of other output, e.g. PHP notices)" % len(noise.splitlines()), file=sys.stderr)


def cmd_summary(a):
    inv = load(a.inv)
    recs = inv["records"]
    by = {}
    for r in recs:
        by.setdefault((r["kind"], r["alt_state"]), 0)
        by[(r["kind"], r["alt_state"])] += 1
    print("Site: %s  (generated %s, mode %s)" % (inv.get("site"), inv.get("generated_gmt"), inv.get("options", {}).get("mode")))
    for (k, s), n in sorted(by.items()):
        print("  %-9s %-11s %5d" % (k, s, n))
    att = {r["attachment_id"] for r in recs if r.get("attachment_id")}
    print("  distinct Media Library items: %d; images not matched to the library: %d" % (
        len(att), sum(1 for r in recs if not r.get("attachment_id"))))
    print("  in a link: %d; block keeps alt in its settings: %d" % (
        sum(1 for r in recs if r.get("link_href") is not None),
        sum(1 for r in recs if r.get("alt_in_block_attrs"))))
    pages = {}
    for r in recs:
        if r.get("permalink"):
            pages.setdefault(r["permalink"], 0)
            pages[r["permalink"]] += 1
    print("  pages with images to decide: %d. Most:" % len(pages))
    for link, n in sorted(pages.items(), key=lambda x: -x[1])[: a.top]:
        print("    %4d  %s" % (n, link))


def decorative_decisions(doc):
    """(page, file) of each image a person decided is decoration, from a decisions file."""
    out = set()
    for d in doc.get("decisions") or []:
        if d.get("action") == "decorative":
            out.add((web_page_key(d.get("permalink") or ""), file_stem(d.get("src") or "").lower()))
    return out


def cmd_count(a):
    before = load(a.inv)
    mode = (before.get("options") or {}).get("mode", "fill")
    rows = (("missing", "No alt text at all"), ("empty", "Empty alt text"), ("placeholder", "A file name or placeholder word as alt text"))
    cb = altlib.alt_counts(before["records"])
    print("Site: %s" % before.get("site"))
    if not a.after:
        print("Counted %s." % before.get("generated_gmt"))
        for key, label in rows:
            print("  %-44s %5d" % (label, cb[key]))
        if mode == "review":
            print("This inventory is in review mode, which leaves out images with no alt or empty alt. "
                  "Run the inventory in fill or all mode to count them.")
        return
    after = load(a.after)
    if (after.get("options") or {}).get("mode", "fill") != mode:
        die("The two inventories were made in different modes (%s and %s), so their counts do not compare. "
            "Run the second one with --mode %s." % (mode, (after.get("options") or {}).get("mode"), mode))
    ca = altlib.alt_counts(after["records"])
    print("  %-44s %6s %6s" % ("", "before", "after"))
    for key, label in rows:
        print("  %-44s %6d %6d" % (label, cb[key], ca[key]))
    print("Before: %s. After: %s." % (before.get("generated_gmt"), after.get("generated_gmt")))
    if a.decisions:
        decided = decorative_decisions(load(a.decisions))
        kept = sum(1 for r in after["records"] if r.get("alt_state") == "empty"
                   and (web_page_key(r.get("permalink") or ""), file_stem(r.get("src") or "").lower()) in decided)
        print("Of the %s still empty, %s decided as decoration, where empty is right." % (
            plural(ca["empty"], "image"), plural(kept, "was", "were")))
    print("These counts say whether alt text exists. Whether it is right was decided image by image on the review page.")


# ---------------------------------------------------------------- rendered page / REST

class ImgParser(HTMLParser):
    """Each <img> with the context a reviewer needs: the link it sits in and that link's text,
    its caption (<figcaption>, or <p class="wp-caption-text"> from the classic [caption]), the
    nearest heading above it, 300 characters of text before and after, the other sizes its
    srcset offers, and which part of the page it is in. Script and style contents are not text;
    <img> tags inside HTML comments are counted in .commented, not listed."""
    SKIP = ("script", "style", "template")
    HEADINGS = ("h1", "h2", "h3", "h4", "h5", "h6")
    VOID = frozenset("area base br col embed hr img input link meta param source track wbr".split())
    REGION_TAG = {"main": "content", "article": "content", "header": "header", "footer": "footer",
                  "nav": "navigation", "aside": "sidebar"}
    REGION_ROLE = {"main": "content", "banner": "header", "contentinfo": "footer", "navigation": "navigation",
                   "complementary": "sidebar"}
    CONTENT_CLASS = re.compile(r"(?:^|\s)(?:entry-content|post-content|page-content|wp-block-post-content)(?:\s|$)")

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.imgs, self.links, self.fig, self.capture, self.cap = [], [], 0, None, ""
        self.text, self.skip, self.head, self.heading, self.commented = [], 0, None, "", 0
        self.open, self.hrefs, self.title, self._title, self.body_class = [], [], "", None, ""

    @staticmethod
    def clean(parts):
        # Text nodes are joined with spaces (tags separate words); no space before punctuation.
        return re.sub(r" ([,.;:!?)])", r"\1", " ".join(" ".join(parts).split()))

    def region(self):
        """content, header, footer, navigation or sidebar, from the landmarks around the current
        position; "" when the page marks none. An article's own <header> is content."""
        kinds = [k for _, k in self.open if k]
        if not kinds:
            return ""
        if kinds[-1] in ("header", "footer") and "content" in kinds:
            return "content"
        return kinds[-1]

    def handle_starttag(self, tag, attrs):
        d = dict(attrs)
        if tag not in self.VOID:
            cls = d.get("class") or ""
            kind = self.REGION_ROLE.get((d.get("role") or "").lower()) or self.REGION_TAG.get(tag) \
                or ("content" if self.CONTENT_CLASS.search(cls) else None)
            self.open.append((tag, kind))
        if tag in self.SKIP:
            self.skip += 1
        elif tag == "title":
            self._title = []
        elif tag == "body":
            self.body_class = d.get("class") or ""
        elif tag == "a":
            self.links.append({"href": d.get("href"), "text": [], "imgs": []})
            if d.get("href"):
                self.hrefs.append(d["href"])
        elif tag in self.HEADINGS:
            self.head = []
        elif tag == "figure":
            self.fig += 1
        elif tag == "figcaption" or (tag == "p" and "wp-caption-text" in (d.get("class") or "").split()):
            self.capture, self.cap = tag, ""
        elif tag == "img":
            # A lazy-loading script keeps the real address in data-src and a blank in src.
            src = d.get("src") or ""
            if not src or src.startswith("data:"):
                src = d.get("data-src") or d.get("data-lazy-src") or src
            if self.links:
                self.links[-1]["imgs"].append(len(self.imgs))
            self.imgs.append({
                "src": src, "alt": d.get("alt"), "class": d.get("class") or "",
                "role": d.get("role"), "aria_hidden": d.get("aria-hidden"),
                "srcset": d.get("srcset") or d.get("data-srcset") or "", "width": d.get("width"), "height": d.get("height"),
                "tag_hash": hashlib.md5((self.get_starttag_text() or "").encode("utf-8")).hexdigest(),
                "region": self.region(),
                "link_href": self.links[-1]["href"] if self.links else None, "link_text": "",
                "heading": self.heading, "text_before": self.clean(self.text)[-300:], "_at": len(self.text),
            })

    def _close_link(self):
        ln = self.links.pop()
        for i in ln["imgs"]:
            self.imgs[i]["link_text"] = self.clean(ln["text"])

    def handle_endtag(self, tag):
        for i in range(len(self.open) - 1, -1, -1):
            if self.open[i][0] == tag:
                del self.open[i:]
                break
        if tag in self.SKIP:
            self.skip = max(0, self.skip - 1)
        elif tag == "title" and self._title is not None:
            self.title, self._title = self.clean(self._title), None
        elif tag == "a" and self.links:
            self._close_link()
        elif tag in self.HEADINGS and self.head is not None:
            self.heading, self.head = self.clean(self.head), None
        elif tag == "figure":
            self.fig = max(0, self.fig - 1)
        elif tag == self.capture:
            self.capture = None
            for im in reversed(self.imgs):
                if "caption" not in im:
                    im["caption"] = " ".join(self.cap.split())
                    break

    def handle_comment(self, data):
        self.commented += len(re.findall(r"<img\b", data, re.I))

    def handle_data(self, data):
        if self.skip:
            return
        if self._title is not None:
            self._title.append(data)
            return
        self.text.append(data)
        for ln in self.links:
            ln["text"].append(data)
        if self.head is not None:
            self.head.append(data)
        if self.capture:
            self.cap += data

    def parse(self, body):
        """Feed a whole document and return its images, each with text_after filled in."""
        self.feed(body)
        self.close()
        while self.links:
            self._close_link()
        for im in self.imgs:
            after, n = [], 0
            for chunk in self.text[im.pop("_at"):]:
                after.append(chunk)
                n += len(chunk)
                if n > 600:
                    break
            im["text_after"] = self.clean(after)[:300]
        return self.imgs


def attachment_in_class(cls):
    m = re.search(r"\bwp-image-(\d+)\b", cls or "")
    return int(m.group(1)) if m else 0


def is_hidden(im):
    return im["aria_hidden"] == "true" or im["role"] in ("presentation", "none")


def is_pixel(im):
    """A 1 by 1 image (a tracking pixel or spacer), by its width and height attributes."""
    try:
        return max(int(im["width"]), int(im["height"])) <= PIXEL
    except (TypeError, ValueError):
        return False


def sizes_of(im, src, base, media=None):
    """The copies of this image that could be fetched for viewing, as [{"url", "w", "h"}]."""
    return [{"url": c["url"], "w": c["w"], "h": c["h"]}
            for c in altlib.candidates(src, im.get("srcset") or "", im.get("width"), im.get("height"), media=media, base=base)]


def cmd_page(a):
    guard_site(a.url)
    try:
        body, h = http_get(a.url)
    except urllib.error.HTTPError as e:
        die("%s: HTTP %s" % (a.url, e.code))
    except (urllib.error.URLError, OSError, ValueError) as e:
        die("%s: %s" % (a.url, e))
    recs, parser = [], ImgParser()
    for n, im in enumerate(parser.parse(body)):
        aid = attachment_in_class(im["class"])
        recs.append({
            "key": "u%d" % n, "kind": "rendered", "permalink": a.url, "src": urllib.parse.urljoin(h.final_url, im["src"]),
            "alt_state": state_of(im["alt"], im["src"]), "alt": im["alt"], "attachment_id": aid,
            "wp_image": bool(aid), "region": im["region"], "link_href": im["link_href"], "link_text": im["link_text"], "caption": im.get("caption", ""),
            "heading": im["heading"], "text_before": im["text_before"], "text_after": im["text_after"], "hidden": is_hidden(im),
        })
    if a.inv:
        # Matched by Media Library item, else by file name without its size suffix, so a gallery
        # thumbnail (map-150x150.png) finds the inventory record of its item (map.png).
        inv_doc = load(a.inv)
        inv, mode = inv_doc["records"], (inv_doc.get("options") or {}).get("mode", "fill")
        by_id = {}
        by_stem = {}
        for r in inv:
            if r.get("attachment_id"):
                by_id.setdefault(r["attachment_id"], r["key"])
            if r.get("src"):
                by_stem.setdefault(file_stem(r["src"]).lower(), r["key"])
        for r in recs:
            r["inventory_key"] = by_id.get(r["attachment_id"]) or by_stem.get(file_stem(r["src"]).lower())
            if not r["inventory_key"] and not in_mode(mode, r["alt_state"]):
                r["outside_mode"] = mode
    doc = {"tool": "site-optimization alt-text page 1", "site": a.url, "generated_gmt": now(), "records": recs,
           "counts": {"images": len(recs), "in_html_comments": parser.commented}}
    if a.out:
        save(doc, a.out)
    for r in recs:
        print("%-11s %-8s %s%s  %s" % (r["alt_state"], "wp-image" if r["wp_image"] else "other",
                                     ("[%s] " % (r["inventory_key"] or ("%s: outside %s mode" % (r["alt_state"], r["outside_mode"])
                                                                       if r.get("outside_mode") else "not in inventory"))) if a.inv else "",
                                     (r["alt"] or "")[:60], r["src"][:100]))
    print("%d image%s on the page%s" % (len(recs), "" if len(recs) == 1 else "s",
                                         ", plus %d inside HTML comments (not shown to visitors)" % parser.commented if parser.commented else ""))
    print("wp-image: inserted from the Media Library (class wp-image-N); other: theme, widget, block or plugin "
          "output, or hand-written HTML." + ("" if a.inv else " Pass --inv inventory.json to match each image to its inventory record."), file=sys.stderr)


# ---------------------------------------------------------------- read-through

class ReadParser(HTMLParser):
    """A page in the order a listener meets it: landmarks, headings, links, images that are not in
    a link, and runs of text. A link's name is built from its content (an image gives its alt, text
    gives itself) unless the link has an aria-label. Hidden content (hidden, aria-hidden,
    display:none, script, style) is left out. This approximates the accessibility tree from the
    page's HTML; it is not what a screen reader says: role words, verbosity settings and what CSS
    shows or hides are not modeled."""
    VOID = ImgParser.VOID
    HIDE = ("script", "style", "template", "noscript", "title")
    BLOCK = frozenset("p div li ul ol tr td th table section article aside header footer nav main figure figcaption "
                      "blockquote dd dt dl form fieldset address details summary pre".split()) | frozenset(ImgParser.HEADINGS)
    LANDMARK = {"nav": "navigation", "main": "main", "header": "banner", "footer": "contentinfo", "aside": "complementary"}
    ROLES = frozenset(("navigation", "main", "banner", "contentinfo", "complementary", "search"))
    HIDDEN_STYLE = re.compile(r"display\s*:\s*none|visibility\s*:\s*hidden", re.I)

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.events, self.imgs, self.stack = [], [], []
        self.hidden, self.buf, self.link, self.head = 0, [], None, None

    def flush(self):
        text = ImgParser.clean(self.buf)
        self.buf = []
        if text:
            self.events.append({"t": "text", "text": text})

    def handle_starttag(self, tag, attrs):
        d = dict(attrs)
        own = tag in self.HIDE or "hidden" in d or d.get("aria-hidden") == "true" or bool(self.HIDDEN_STYLE.search(d.get("style") or ""))
        live = not self.hidden and not own
        if tag in self.VOID:
            if live:
                self.void(tag, d)
            return
        opens = None
        if live:
            if tag in self.BLOCK:
                self.flush()
            role = (d.get("role") or "").lower()
            land = self.LANDMARK.get(tag) or (role if role in self.ROLES else None)
            if land:
                self.events.append({"t": "landmark", "name": land, "label": (d.get("aria-label") or "").strip()})
            if tag in ImgParser.HEADINGS:
                self.head, opens = {"t": "h", "level": int(tag[1]), "text": ""}, "head"
                self.events.append(self.head)
            elif tag == "a" and d.get("href") is not None and self.link is None:
                self.flush()
                self.link, opens = {"t": "link", "href": d["href"], "aria": (d.get("aria-label") or "").strip(), "parts": [], "svg": False}, "link"
                self.events.append(self.link)
            elif tag == "svg" and self.link is not None:
                self.link["svg"] = True
        self.stack.append((tag, own, live, opens))
        if own:
            self.hidden += 1

    def void(self, tag, d):
        if tag in ("br", "hr"):
            self.flush()
        elif tag == "img":
            idx = len(self.imgs)
            self.imgs.append({"src": d.get("src") or d.get("data-src") or d.get("data-lazy-src") or "", "alt": d.get("alt"),
                              "class": d.get("class") or "", "presentational": (d.get("role") or "").lower() in ("presentation", "none")})
            if self.link is not None:
                self.link["parts"].append(("i", idx))
            else:
                self.flush()
                self.events.append({"t": "img", "i": idx})

    def handle_endtag(self, tag):
        if tag in self.VOID:
            return
        at = next((i for i in range(len(self.stack) - 1, -1, -1) if self.stack[i][0] == tag), None)
        if at is None:
            return
        while len(self.stack) > at:
            t, own, live, opens = self.stack.pop()
            if own:
                self.hidden -= 1
            if not live:
                continue
            if opens == "link":
                self.link = None
            elif opens == "head":
                self.head = None
            if t in self.BLOCK or opens == "head":
                self.flush()

    def handle_data(self, data):
        if self.hidden:
            return
        if self.link is not None:
            self.link["parts"].append(("t", data))
        if self.head is not None:
            self.head["text"] += " " + data
        elif self.link is None:
            self.buf.append(data)

    def parse(self, body):
        self.feed(body)
        self.close()
        self.flush()
        return self.events, self.imgs


ROLE_PREFIX = re.compile(r"^(an? )?(image|picture|photo|photograph|graphic|icon)s? of\b", re.I)
LINK_TO = re.compile(r"\blink to\b", re.I)
ROLE_WORD = re.compile(r"^(icon|button|logo)\b|\b(icon|button|logo)\s*[.!]?$", re.I)  # the image's own role, not a button a screenshot shows


# An instruction that only sight can follow (WCAG 1.3.3), as an action verb and, within a few
# words, one of: a pointer action on an image ("click the photo"); an image placed by position
# ("see the map below"); a left/right position; a control named by color or shape ("press the
# green button"). "Above" and "below" on their own follow reading order, which a listener also
# has, and "see our photos" names a destination, so neither is flagged.
_ACT = r"\b(?:click|tap|select|press|choose|hover over|see|view|look at|refer to|use|follow|find)\b"
_POINT = r"\b(?:click|tap|select|press|hover over)\b"
_GAP = r"(?:\W+\w+){0,6}?\W+"
_DET = r"(?:(?:the|this|that|these|an?) )?(?:[\w-]+ )?"
_VISUAL = (r"(?:images?|pictures?|photos?|photographs?|graphics?|icons?|logos?|diagrams?|maps?|charts?|figures?|"
           r"illustrations?|screenshots?|arrows?|thumbnails?|banners?)\b")
_SIDE = r"(?:(?:on|to|at) (?:the )?(?:left|right)|at (?:the )?(?:top|bottom)(?: (?:left|right))?)\b"
_UI = r"(?:buttons?|links?|boxes|box|tabs?|icons?|arrows?|circles?|squares?|text|words?|areas?|sections?|bars?|shapes?)\b"
_LOOK = (r"(?:red|green|blue|yellow|orange|purple|pink|gr[ae]y|black|white|gold|scarlet|highlighted|bold|"
         r"round|circular|square|triangular|star-shaped|large|big|small) " + _UI)
SENSORY = re.compile(
    _POINT + _GAP + _DET + _VISUAL
    + "|" + _ACT + _GAP + _DET + _VISUAL + r"\s+(?:below|above|" + _SIDE + ")"
    + "|" + _ACT + _GAP + _SIDE
    + "|" + _ACT + _GAP + _DET + _LOOK, re.I)
QR = re.compile(r"\bQR\b", re.I)


def sensory_hits(text):
    """Each instruction in the text that depends on seeing the page, as the phrase that trips it."""
    return [m.group(0) for m in SENSORY.finditer(" ".join((text or "").split()))]


def norm_text(s):
    return " ".join(re.sub(r"[^\w\s]", " ", html.unescape(s or "").casefold()).split())


def target_of(page_url, href):
    """A link's destination compared without a trailing slash, keeping the fragment (two links to
    different sections of one page go to different places); None for a link that goes nowhere
    (empty, #, javascript:)."""
    h = (href or "").strip()
    if not h or h.startswith("#") or h.lower().startswith("javascript:"):
        return None
    u = urllib.parse.urlparse(urllib.parse.urljoin(page_url, h))
    return urllib.parse.urlunparse((u.scheme.lower(), u.netloc.lower(), urllib.parse.unquote(u.path).rstrip("/") or "/", u.params, u.query, u.fragment))


def proposal_text(p, rec):
    """What an image's alt says once this proposal is applied, and how settled it is."""
    d = (p.get("decision") or "pending").lower()
    if d == "decorative":
        return "", "decorative"
    if d == "edit":
        return p.get("final_alt") or "", "edited"
    label = "accepted" if d == "accept" else "proposed"
    if p.get("decorative"):
        return "", label + ", decorative"
    return p.get("proposed_alt") or "", label


def read_page(url, body, recs, props):
    """Parse a page, put each proposal's alt in place of the one the page serves, and name every link.
    recs: the inventory records with proposals on this page; props: key -> proposal."""
    events, imgs = ReadParser().parse(body)
    ids, stems = [], []
    for im in imgs:
        ids.append(attachment_in_class(im["class"]))
        stems.append(file_stem(im["src"]).lower() if im["src"] else "")
    # Markup copied from one image to the next carries the same wp-image-N class on files that
    # differ, so such an id names none of them; an id is trusted only while every image that
    # carries it is the same file.
    files_by_id = {}
    for aid, stem in zip(ids, stems):
        files_by_id.setdefault(aid, set()).add(stem)
    trusted = {aid for aid, fs in files_by_id.items() if aid and len(fs) == 1}
    used, matched = set(), {}
    for n, stem in enumerate(stems):  # the file first: it is what the page shows
        hit = next((r for r in recs if r["key"] not in used and stem and file_stem(r.get("src") or "").lower() == stem), None)
        if hit:
            used.add(hit["key"])
            matched[n] = hit
    for n, aid in enumerate(ids):  # then a class id that names one file only, for a renamed copy
        hit = next((r for r in recs if r["key"] not in used and n not in matched and aid in trusted and r.get("attachment_id") == aid), None)
        if hit:
            used.add(hit["key"])
            matched[n] = hit
    for n, im in enumerate(imgs):
        hit = matched.get(n)
        if hit and (props[hit["key"]].get("decision") or "").lower() != "skip":
            im["eff"], im["how"], im["key"] = proposal_text(props[hit["key"]], hit) + (hit["key"],)
        else:  # no proposal, or a skipped one: the image keeps the alt the page serves
            im["eff"], im["how"], im["key"] = ("" if im["presentational"] else im["alt"]), "as served", None
    alt_of = lambda i: imgs[i]["eff"] or ""
    for e in events:
        if e["t"] == "h":
            e["text"] = ImgParser.clean([e["text"]])
        elif e["t"] == "link":
            parts = e["parts"]
            e["text"] = ImgParser.clean([p[1] for p in parts if p[0] == "t"])
            e["img_ids"] = [p[1] for p in parts if p[0] == "i"]
            e["alts"] = [alt_of(i) for i in e["img_ids"] if alt_of(i).strip()]
            e["name"] = e["aria"] or ImgParser.clean([alt_of(p[1]) if p[0] == "i" else p[1] for p in parts])
            e["abs"] = target_of(url, e["href"])
    return events, imgs


def read_flags(url, events, imgs, props=None):
    """Checks on the page as heard. level: fix (a listener is worse off), check (a judgment for the
    person), info (worth a look)."""
    out = []
    add = lambda level, code, msg: out.append({"level": level, "code": code, "msg": msg})

    def short(t):
        if not t:
            return "(no destination)"
        u = urllib.parse.urlparse(t)
        return (u.path or t) + ("#" + u.fragment if u.fragment else "")

    links = [(i, e) for i, e in enumerate(events) if e["t"] == "link"]
    for _, e in links:
        if not e["img_ids"]:
            continue
        name = e["name"]
        if not name.strip() and not e["svg"]:
            why = ("its image has no alt attribute" if any(imgs[i]["eff"] is None for i in e["img_ids"])
                   else "its image has an empty alt and nothing else in the link names it")
            add("fix", "nameless-link", "The link to %s has no name: %s. A screen reader reads the address or the file name." % (short(e["abs"] or e["href"]), why))
        if e["alts"] and e["text"] and not e["aria"]:
            t = norm_text(e["text"])
            for a in e["alts"]:
                na = norm_text(a)
                if na and t and (na == t or (min(len(na), len(t)) >= 3 and (na in t or t in na))):
                    add("fix", "doubled-name", 'The link to %s is read as "%s": the image alt repeats the link text. '
                        "Make the image alt empty and keep the text (WCAG technique H2)." % (short(e["abs"] or e["href"]), name))
                    break
        if name.strip() and not e["text"] and not e["aria"] and len(name.split()) == 1:
            add("info", "single-word-link", 'The link named "%s" is one word. In reading order nearby text may say where it goes; '
                "heard on its own it may not. If the destination is not clear, add words after the printed one: the name "
                "must still contain the words printed on the image (WCAG 2.5.3)." % name)
    for i, im in enumerate(imgs):
        a = (im["eff"] or "").strip()
        if not a:
            continue
        if ROLE_PREFIX.search(a) or LINK_TO.search(a):
            add("fix", "role-word", 'The alt "%s" names what the screen reader already says (an image, a link): drop that phrase.' % a)
        elif ROLE_WORD.search(a) and len(a.split()) <= 4:  # a longer alt describes what a screenshot shows
            add("check", "role-word", 'The alt "%s" starts or ends with icon, button or logo: the role is announced separately; '
                "a logo's alt is the name it stands for." % a)
    prev = None
    for pos, e in links:
        if prev and e["abs"] and e["abs"] == prev[1]["abs"] and pos - prev[0] <= 3 and (e["img_ids"] or prev[1]["img_ids"]):
            add("fix", "adjacent-same-target", 'Two links in a row go to %s: "%s" and "%s". A listener gets two stops for one destination. '
                "Combine them into one link with an empty alt on the image (WCAG technique H2); that is a change to the page or theme markup, not to alt." % (
                    short(e["abs"]), prev[1]["name"], e["name"]))
        prev = (pos, e)
    names = {}
    for _, e in links:
        if e["abs"] and e["name"].strip():
            names.setdefault(norm_text(e["name"]), []).append(e)
    for key, es in names.items():
        if len({e["abs"] for e in es}) > 1 and any(e["img_ids"] for e in es):
            add("check", "same-name-different-target", 'Links named "%s" go to different places: %s. Give each a name that tells them apart.' % (
                es[0]["name"], ", ".join(sorted({short(e["abs"]) for e in es}))))
    for pos, e in enumerate(events):
        if e["t"] != "img":
            continue
        a = (imgs[e["i"]]["eff"] or "").strip()
        na = norm_text(a)
        if not na:
            continue
        for j in (pos - 1, pos + 1):
            if 0 <= j < len(events) and events[j]["t"] in ("text", "h"):
                nb = norm_text(events[j]["text"])
                if nb and (nb == na or (len(nb) >= 4 and nb in na and len(na) <= len(nb) + 20)):
                    msg = 'The alt "%s" repeats the text beside it ("%s"): the listener hears it twice.' % (a, events[j]["text"][:60])
                    if re.match(r"headshot of\b", a, re.I):
                        msg += ' If the site\'s convention asks for "Headshot of ..." keep it; otherwise an empty alt, or a name that adds something, reads once.'
                    else:
                        msg += " Use an empty alt, or say what the text does not."
                    add("check", "repeats-nearby-text", msg)
                    break
    out += instruction_flags(events, imgs, props or {})
    return out


def instruction_flags(events, imgs, props):
    """Instructions a listener cannot follow, around each image: phrases in its alt, its link and the
    text either side that depend on sight (WCAG 1.3.3); a QR code with no link beside it; and the
    instructions a proposal recorded as printed in the image, which only the alt can carry."""
    out, seen = [], set()

    def add(code, key, msg):
        if key not in seen:
            seen.add(key)
            out.append({"level": "check", "code": code, "msg": msg})

    for pos, e in enumerate(events):
        if e["t"] == "img":
            ids = [e["i"]]
        elif e["t"] == "link" and e["img_ids"]:
            ids = e["img_ids"]
        else:
            continue
        near = [events[j] for j in (pos - 1, pos + 1) if 0 <= j < len(events)]
        texts = [("the alt", (imgs[i]["eff"] or "")) for i in ids]
        if e["t"] == "link":
            texts.append(("the image's link", e["text"]))
        texts += [("the text beside an image", n["text"]) for n in near if n["t"] in ("text", "h")]
        for where, t in texts:
            for hit in sensory_hits(t):
                fix = ("Rewrite the alt so it says what to do without it." if where == "the alt" else
                       "Name the thing by its text or link name instead. This is page text, so the change is made in the page.")
                add("sensory-instruction", (where, hit.casefold()),
                    '"%s" in %s only works for someone who can see the page: a listener gets no position, color or shape, '
                    "and may not know which image is meant (WCAG 1.3.3). %s" % (hit, where, fix))
        linked = e["t"] == "link" or any(n["t"] == "link" for n in near)
        printed = [(props.get(imgs[i].get("key")) or {}).get("instructions_in_image") or "" for i in ids]
        # The page text first, so an image and its neighbor that share one paragraph share one key.
        order = [t for w, t in texts if w != "the alt"] + [t for w, t in texts if w == "the alt"] + printed
        qr = next((t for t in order if QR.search(t)), None)
        if qr and not linked:  # keyed by the words, so a paragraph between two images is flagged once
            add("qr-code", ("qr", qr), "A QR code is mentioned next to this image, and no link sits beside it. Scanning one takes a camera "
                "and sight, so the page needs the same destination as a link whose name says where it goes. That is a change to the page.")
        for i, p in zip(ids, printed):
            if p.strip():
                add("instructions-in-image", ("printed", imgs[i].get("key"), p),
                    'The image %s prints the instruction "%s". A listener gets it only from the alt, so the alt must carry it and '
                    "what the reader needs to act on it. If following it takes sight (a code to scan, a part of the picture to "
                    "click), the page also needs it as text or a link." % (imgs[i].get("key") or "", p.strip()))
    return out


def render_read_page(url, events, imgs, flags):
    def alt_note(i):
        im = imgs[i]
        if im["eff"] is None:
            return "no alt attribute"
        return ('"%s"' % im["eff"] if im["eff"] else "empty alt, skipped") + (" (%s)" % im["how"] if im["how"] != "as served" else "")
    lines = ["## " + url, "", "### Reading order", ""]
    for e in events:
        if e["t"] == "landmark":
            lines.append("- region: %s%s" % (e["name"], " (%s)" % e["label"] if e["label"] else ""))
        elif e["t"] == "h":
            lines.append("- heading %d: %s" % (e["level"], e["text"]))
        elif e["t"] == "text":
            lines.append("- text: %s" % (e["text"] if len(e["text"]) <= 90 else e["text"][:90] + "..."))
        elif e["t"] == "img":
            lines.append("- image: %s" % alt_note(e["i"]))
        elif e["t"] == "link":
            via = "; ".join("image: " + alt_note(i) for i in e["img_ids"])
            lines.append('- link "%s" -> %s%s' % (e["name"], e["abs"] or e["href"], "  [%s]" % via if via else ""))
    lines += ["", "### Image links as a list of names, out of context", ""]
    img_links = [e for e in events if e["t"] == "link" and e["img_ids"]]
    if img_links:
        lines += ["| # | Name | Goes to |", "|---|---|---|"] + [
            "| %d | %s | %s |" % (n, e["name"] or "(no name)", e["abs"] or e["href"]) for n, e in enumerate(img_links, 1)]
    else:
        lines.append("No image links on this page.")
    lines += ["", "### Flags", ""]
    lines += ["- **%s** %s: %s" % (f["level"], f["code"], f["msg"]) for f in flags] or ["None."]
    return "\n".join(lines) + "\n"


def cmd_read_through(a):
    inv, props = load(a.inv), load(a.proposals)
    out_path = a.out or beside(a.inv, "read-through.md")
    plist = {p["key"]: p for p in proposals_of(props)}
    recs = {r["key"]: r for r in inv["records"]}
    missing = [k for k in plist if k not in recs]
    if missing:
        die("Proposals name keys that are not in the inventory: %s" % ", ".join(missing[:10]))
    pages, order = {}, []
    for k in plist:
        url = recs[k].get("permalink")
        if url:
            pk = page_key(url)
            if pk not in pages:
                pages[pk], order = {"url": url, "recs": []}, order + [pk]
            pages[pk]["recs"].append(recs[k])
    if a.pages:
        want = {page_key(u.strip()) for u in a.pages.split(",") if u.strip()}
        order = [pk for pk in order if pk in want]
    files = {}
    for spec in a.html or []:
        u, _, f = spec.rpartition("=")
        if not u or not f:
            die("--html takes URL=FILE")
        files[page_key(u)] = f
    if not order:
        die("No pages to read: no proposal belongs to a page address (library items have none).")
    guard_site(inv.get("site") or pages[order[0]]["url"])
    docs, totals, fetched = [], {"fix": 0, "check": 0, "info": 0}, 0
    for pk in order:
        url = pages[pk]["url"]
        try:
            if pk in files:
                with open(files[pk], encoding="utf-8") as f:
                    body = f.read()
            else:
                fetched += 1
                body, _ = http_get(url)
        except (urllib.error.URLError, OSError, ValueError) as e:
            print("%s: not read (%s)" % (url, e), file=sys.stderr)
            docs.append("## %s\n\nNot read: %s\n" % (url, e))
            continue
        events, imgs = read_page(url, body, pages[pk]["recs"], plist)
        flags = read_flags(url, events, imgs, plist)
        for f in flags:
            totals[f["level"]] += 1
        docs.append(render_read_page(url, events, imgs, flags))
        print("%s: %s" % (url, ", ".join("%d %s" % (sum(1 for f in flags if f["level"] == lv), lv) for lv in ("fix", "check", "info")) if flags else "no flags"))
        for f in flags:
            print("  %-5s %s: %s" % (f["level"], f["code"], f["msg"]))
    head = ["# Read-through: %s" % inv.get("site"), "",
            "Each page as a listener meets it, in document order, with the proposed alt text in place of the alt the page serves. "
            "This is built from the page's HTML: it is an approximation of the accessibility tree, not what a screen reader says "
            "(role words such as graphic and link, verbosity settings and CSS-hidden content are not modeled). "
            "Flags: fix = a listener is worse off; check = a judgment for the person; info = worth a look.", ""]
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(head) + "\n" + "\n".join(docs))
    print("read-through: %s (%d page%s, %d fix, %d check, %d info%s)" % (
        out_path, len(order), "" if len(order) == 1 else "s", totals["fix"], totals["check"], totals["info"],
        "; %d request%s" % (fetched, "" if fetched == 1 else "s") if fetched else ""))


# ---------------------------------------------------------------- inventory

MEDIA_FIELDS = "id,alt_text,source_url,media_type,media_details.width,media_details.height,media_details.sizes"


def rest_json(url):
    data, h = http_get(url, max_bytes=MAX_LIST_BYTES)
    return json.loads(data), h


def page_key(url):
    """A page address compared without scheme, query or trailing slash."""
    u = urllib.parse.urlparse(url)
    return u.netloc.lower(), urllib.parse.unquote(u.path).rstrip("/")


web_page_key = page_key


def rest_available(base, robots):
    """(True, "") when the site answers the public WordPress REST API, else (False, why)."""
    probe = "%s/wp-json/wp/v2/pages?per_page=1&_fields=id" % base
    if not robots.allowed(probe):
        return False, "The site's REST API was not read: %s." % robots.stay_out()
    try:
        found, _ = rest_json(probe)
    except urllib.error.HTTPError as e:
        return False, "This site does not offer the public WordPress REST API (HTTP %s)." % e.code
    except (urllib.error.URLError, OSError, ValueError) as e:
        return False, "This site's WordPress REST API could not be read (%s)." % getattr(e, "reason", e)
    if not isinstance(found, list):
        return False, "This site's WordPress REST API answered with something unexpected."
    return True, ""


def rest_find_post(base, types, url):
    """The post at this address: looked up by its last path segment, kept only if its link matches."""
    slug = page_key(url)[1].rsplit("/", 1)[-1]
    if not slug:
        return None
    for ep in types:
        try:
            found, _ = rest_json("%s/wp-json/wp/v2/%s?slug=%s&per_page=100&_fields=id,link,title,content"
                                 % (base, ep, urllib.parse.quote(slug)))
        except urllib.error.HTTPError:
            continue
        for it in found:
            if page_key(it["link"]) == page_key(url):
                return ep, it
    return None


def rest_media(base, ids):
    """Media Library items by ID, 100 per request."""
    media, ids = {}, sorted(i for i in ids if i)
    for k in range(0, len(ids), 100):
        try:
            found, _ = rest_json("%s/wp-json/wp/v2/media?include=%s&per_page=100&_fields=%s"
                                 % (base, ",".join(map(str, ids[k:k + 100])), MEDIA_FIELDS))
        except urllib.error.HTTPError:
            found = []
        for m in found:
            media[m["id"]] = m
    return media


def wp_slug(text):
    """sanitize_title_with_dashes() for a plain file name (WordPress 5.8 formatting.php)."""
    slug = re.sub(r"[^a-z0-9 _-]", "", text.lower().replace(".", "-"))
    return re.sub(r"-+", "-", re.sub(r"\s+", "-", slug)).strip("-")


def rest_media_by_file(base, src):
    """The Media Library item for an image a theme drew without a wp-image-N class: found by the
    slug WordPress derives from the file name, kept only if the item's file is the same one."""
    stem = file_stem(src)
    slug = wp_slug(stem)
    if not slug:
        return None
    # The slug first; a title search when the slug was taken and WordPress added "-2".
    for query in ("slug=%s" % urllib.parse.quote(slug), "search=%s&per_page=20" % urllib.parse.quote(stem)):
        try:
            found, _ = rest_json("%s/wp-json/wp/v2/media?%s&_fields=%s" % (base, query, MEDIA_FIELDS))
        except urllib.error.HTTPError:
            found = []
        for m in found:
            if file_stem(m.get("source_url") or "") == stem:
                return m
    return None


def post_id_in(body_class):
    """The post a rendered WordPress page shows, from the page-id-N or postid-N class on <body>."""
    m = re.search(r"(?:^|\s)(?:page-id|postid)-(\d+)(?:\s|$)", body_class or "")
    return int(m.group(1)) if m else 0


def plain_title(parser, url):
    """The page's own name from its <title>, without the site name most themes append."""
    return re.split(r"\s+[|\u2013\u2014\u00bb-]\s+", parser.title)[0].strip() if parser.title else url


def read_pages(site, urls, a, robots):
    """Fetch pages as a visitor gets them. With `urls`, those pages only; without, the start page
    and the pages of this site it links to, up to --max-pages.
    Returns (pages, pages found and not read, addresses robots.txt closed, addresses that failed,
    listing pages passed over)."""
    queue = list(urls) if urls else [site]
    seen, follow, login = set(queue), not urls, web.login_pattern()
    pages, closed, failed, listings = [], [], [], set()
    while queue and len(pages) < a.max_pages:
        url = queue.pop(0)
        if not robots.allowed(url):
            closed.append(url)
            continue
        try:
            body, h = http_get(url)
        except urllib.error.HTTPError as e:
            failed.append("%s (HTTP %s)" % (url, e.code))
            continue
        except (urllib.error.URLError, OSError, ValueError) as e:
            failed.append("%s (could not fetch: %s)" % (url, getattr(e, "reason", e)))
            continue
        if "html" not in (h.get("Content-Type") or "text/html").lower():
            continue
        if not web.within_site(h.final_url, site):
            failed.append("%s (redirects off the site, to %s)" % (url, h.final_url))
            continue
        if login.search(h.final_url):
            failed.append("%s (sends visitors to a sign-in page)" % url)
            continue
        parser = ImgParser()
        pages.append({"url": url, "final": h.final_url, "parser": parser, "imgs": parser.parse(body),
                      "wordpress": bool(re.search(r"/wp-(?:content|includes)/", body))})
        if follow:
            for href in parser.hrefs:
                link = urllib.parse.urljoin(h.final_url, href)
                c = web.clean_page_url(link, site)
                if c and c not in seen:
                    seen.add(c)
                    queue.append(c)
                elif not c:
                    # Calendars, event listings and archives are generated and can go on without
                    # end, so following links leaves them out. They are counted, so the person
                    # can be told and name one with --urls.
                    listing = web.clean_page_url(link, site, skip=None)
                    if listing:
                        listings.add(listing)
    return pages, (len(queue) if follow else 0), closed, failed, sorted(listings)


def rendered_record(key, page, n, im, st, post=None, item=None):
    """One image as a page delivers it. `post` is (post id, title) when the page is a known post;
    `item` is its Media Library record when one was found."""
    parser, src = page["parser"], urllib.parse.urljoin(page["final"], im["src"])
    aid = attachment_in_class(im["class"])
    post_id, title = post or (post_id_in(parser.body_class), plain_title(parser, page["url"]))
    return {
        "key": key, "kind": "rendered", "source": "pages", "post_id": post_id, "post_title": title,
        "permalink": page["url"], "index": n, "tag_hash": im["tag_hash"], "src": src, "alt_state": st, "alt": im["alt"],
        "attachment_id": item["id"] if item else aid, "wp_image": bool(aid),
        "library_alt": item.get("alt_text") if item else None, "region": im["region"],
        "link_href": im["link_href"], "link_text": im["link_text"], "caption": im.get("caption", ""), "heading": im["heading"],
        "text_before": im["text_before"], "text_after": im["text_after"],
        "sizes": sizes_of(im, src, page["final"], media=item),
    }


def collapse_sitewide(recs, pages_read):
    """An image outside the page content that repeats from page to page (a logo, a footer badge)
    is one thing to fix, so it is listed once with the number of pages it is on."""
    groups, drop = {}, set()
    for r in recs:
        if r["kind"] == "rendered" and r.get("region") != "content":
            groups.setdefault((r["src"], r.get("alt")), []).append(r)
    for group in groups.values():
        pages = {r["permalink"] for r in group}
        # Where the page marks its header and footer, twice is enough. Where it marks nothing,
        # only an image on most pages is taken to be the theme's.
        if len(pages) >= 2 and (group[0].get("region") or len(pages) >= max(3, (pages_read + 1) // 2)):
            group[0]["on_pages"] = len(pages)
            drop.update(r["key"] for r in group[1:])
    return [r for r in recs if r["key"] not in drop]


def pages_inventory(site, urls, a, robots, want):
    """An inventory read from the pages themselves, for a site with no REST API."""
    pages, left, closed, failed, listings = read_pages(site, urls, a, robots)
    recs = []
    for ui, page in enumerate(pages):
        for n, im in enumerate(page["imgs"]):
            if not im["src"] or im["src"].startswith("data:") or is_hidden(im) or is_pixel(im):
                continue
            st = state_of(im["alt"], im["src"])
            if want(st):
                recs.append(rendered_record("u%d-r%d" % (ui, n), page, n, im, st))
    recs = collapse_sitewide(recs, len(pages))
    counts = {"pages": len(pages), "images": len(recs), "pages_found_not_read": left, "listing_pages_not_read": len(listings),
              "closed_by_robots": len(closed), "unresolved_urls": len(failed)}
    note = ("Read from the pages as a visitor gets them, because the site's REST API was not available. Every image is "
            "of kind rendered: the page shows it, and whether it is in the page's own content or drawn by the theme is "
            "judged from the part of the page it sits in (region).")
    return recs, counts, failed, closed, note, any(p["wordpress"] for p in pages)


def rest_inventory(base, urls, a, robots, want):
    """An inventory through the public REST API: each post's rendered content and the Media
    Library. With `urls`, also the images each of those pages delivers outside its content."""
    types = a.types.split(",")
    recs, items, unresolved = [], [], []
    if urls:
        for u in urls:
            hit = rest_find_post(base, types, u)
            if hit:
                items.append(hit)
            else:
                unresolved.append(u)
    else:
        for ep in types:
            page = 1
            while True:
                url = "%s/wp-json/wp/v2/%s?per_page=100&page=%d&_fields=id,link,title,content" % (base, ep, page)
                try:
                    data, h = http_get(url, max_bytes=MAX_LIST_BYTES)
                except urllib.error.HTTPError as e:
                    if e.code == 400:
                        break
                    die("%s -> HTTP %s" % (url, e.code))
                for it in json.loads(data):
                    items.append((ep, it))
                if page >= int(h.get("X-WP-TotalPages", "1")):
                    break
                page += 1
    parsed = []
    for ep, it in items:
        parsed.append((ep, it, ImgParser().parse(it["content"]["rendered"])))
    if urls:
        aids = set()
        for _, _, imgs in parsed:
            for im in imgs:
                aids.add(attachment_in_class(im["class"]))
        media = rest_media(base, aids)
    else:
        media = {}
        page = 1
        while True:
            try:
                data, h = http_get("%s/wp-json/wp/v2/media?per_page=100&page=%d&_fields=%s" % (base, page, MEDIA_FIELDS),
                                   max_bytes=MAX_LIST_BYTES)
            except urllib.error.HTTPError:
                break
            for m in json.loads(data):
                media[m["id"]] = m
            if page >= int(h.get("X-WP-TotalPages", "1")):
                break
            page += 1
    site_host = urllib.parse.urlparse(base).netloc.lower()
    for ep, it, imgs in parsed:
        title = html.unescape(re.sub("<[^>]+>", "", it["title"]["rendered"]))
        for n, im in enumerate(imgs):
            st = state_of(im["alt"], im["src"])
            if not want(st):
                continue
            aid = attachment_in_class(im["class"])
            in_class = bool(aid)
            lib = media.get(aid) if aid else None
            src = urllib.parse.urljoin(it["link"], im["src"])
            # No wp-image-N class: typed HTML, or a shortcode or block that draws a Media Library
            # item (staff listings, galleries). Rendered content cannot tell which; find the item
            # by its file so the person can see both places.
            if not aid and urls and urllib.parse.urlparse(src).netloc.lower() == site_host:
                lib = rest_media_by_file(base, src)
                aid = lib["id"] if lib else 0
            recs.append({
                "key": "p%d-r%d" % (it["id"], n), "kind": "content", "source": "rest", "post_id": it["id"], "post_type": ep,
                "post_title": title, "permalink": it["link"], "index": n, "tag_hash": im["tag_hash"],
                "src": im["src"], "alt_state": st, "alt": im["alt"], "attachment_id": aid, "wp_image": in_class,
                "library_alt": (lib or {}).get("alt_text") if aid else None,
                "link_href": im["link_href"], "link_text": im["link_text"], "caption": im.get("caption", ""), "heading": im["heading"],
                "text_before": im["text_before"], "text_after": im["text_after"],
                "sizes": sizes_of(im, src, it["link"], media=lib),
            })
    # The REST API returns each post's own content. What the theme, a widget or a plugin adds
    # (logo, banners, profile photos, listings) is only in the page a visitor gets. With --urls
    # each named page is read for those images, and for every image when it is not a WordPress
    # post. Without, the home page is read once for what the theme puts on every page.
    theme_only = not urls
    visit = urls or [base + "/"]
    if visit:
        # Compared without the scheme: an http address can redirect to https.
        content_srcs = {page_key(urllib.parse.urljoin(it["link"], im["src"])) for _, it, imgs in parsed for im in imgs}
        post_at = {page_key(it["link"]): (ep, it) for ep, it in items}
        pages, _left, closed, failed, _listings = read_pages(base + "/", visit, a, robots)
        if urls:
            unresolved += failed
        for page in pages:
            ui = visit.index(page["url"])
            ep_it = post_at.get(page_key(page["url"]))
            post = (ep_it[1]["id"], html.unescape(re.sub("<[^>]+>", "", ep_it[1]["title"]["rendered"]))) if ep_it else (0, "")
            for n, im in enumerate(page["imgs"]):
                src = urllib.parse.urljoin(page["final"], im["src"])
                if not im["src"] or im["src"].startswith("data:") or page_key(src) in content_srcs or is_hidden(im) or is_pixel(im):
                    continue
                if theme_only and im["region"] not in REGION_WORDS:
                    continue
                st = state_of(im["alt"], src)
                if not want(st):
                    continue
                aid = attachment_in_class(im["class"])
                item = None
                if aid:
                    item = rest_media(base, [aid]).get(aid)
                elif urllib.parse.urlparse(src).netloc.lower() == site_host:
                    item = rest_media_by_file(base, src)
                rec = rendered_record("u%d-r%d" % (ui, n), page, n, im, st, post=post, item=item)
                rec["source"] = "rest"
                recs.append(rec)
    counts = {"content": sum(1 for r in recs if r["kind"] == "content"), "images": len(recs)}
    if urls:
        counts.update({"pages": len(urls), "rendered_outside_content": sum(1 for r in recs if r["kind"] == "rendered"),
                       "closed_by_robots": len(closed), "unresolved_urls": len(unresolved)})
    else:
        counts.update({"pages": len({r["permalink"] for r in recs}),
                       "media_library_images": sum(1 for m in media.values() if m.get("media_type") == "image"),
                       "media_library_images_empty_alt": sum(1 for m in media.values() if m.get("media_type") == "image" and not (m.get("alt_text") or "").strip())})
    note = ("Read from the public REST API: the rendered content, not the stored markup. Good for drafting, review and a fix "
            "list; build-apply refuses it. Records of kind rendered are drawn by the theme, a widget or a plugin: they change "
            "in that component, or in their Media Library item when the theme uses its alt.")
    return recs, counts, unresolved, closed, note, True


def cmd_inventory(a):
    site = web.normalize_url(a.site)
    base = site.rstrip("/")
    want = lambda st: in_mode(a.mode, st)
    urls = [u.strip() for u in (a.urls or "").split(",") if u.strip()]
    for listing in (a.urls_from, a.pages):
        if listing:
            with open(listing, encoding="utf-8-sig") as f:
                urls += [ln.strip() for ln in f if ln.strip().startswith("http")]
    if a.out and a.out.lower().endswith(".json"):
        out_path = a.out
    else:
        out_path = os.path.join(a.out or os.path.join(sclib.default_out("alt-text"), "%s-%s" % (
            web.site_slug(site), datetime.date.today().isoformat())), "inventory.json")
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    guard_site(site)
    robots = web.Robots(site, ignore=a.ignore_robots)
    source = a.source
    if source in ("auto", "rest"):
        ok, why = rest_available(base, robots)
        if ok:
            source = "rest"
        elif source == "rest":
            die(why + " Run it again without --source rest to read the pages themselves.")
        else:
            print(why + " Reading the pages themselves instead.")
            source = "pages"
    build = rest_inventory if source == "rest" else pages_inventory
    recs, counts, unresolved, closed, note, wordpress = build(base if source == "rest" else site, urls, a, robots, want)
    counts["requests"] = REQUESTS
    doc = {"tool": "site-optimization alt-text inventory 1", "version": sclib.VERSION, "site": base + "/", "generated_gmt": now(),
           "source": source, "options": {"mode": a.mode, "urls": urls or None}, "note": note,
           "unresolved_urls": unresolved, "closed_by_robots": closed, "records": recs, "counts": counts}
    save(doc, out_path)
    c = altlib.alt_counts(recs)
    print("Images to decide: %d on %s. No alt text: %d. Empty alt text: %d. File name or placeholder word: %d.%s" % (
        len(recs), plural(len({r["permalink"] for r in recs}), "page"), c["missing"], c["empty"], c["placeholder"],
        " Described already: %d." % c["filled"] if a.mode != "fill" else ""))
    if counts.get("listing_pages_not_read"):
        print("%s not read: calendars, event listings and archives are left out when following links. "
              "Name one with --urls to include it." % plural(counts["listing_pages_not_read"], "listing page was", "listing pages were"))
    if counts.get("pages_found_not_read"):
        print("Stopped at %d pages; %d more were found and not read. Raise --max-pages to cover them." % (a.max_pages, counts["pages_found_not_read"]))
    if closed:
        print("%s not read because %s. If this is the person's own site, "
              "--ignore-robots reads them." % (plural(len(closed), "page"), robots.stay_out()))
    for u in unresolved:
        print("not read, or not a post on this site (its rendered images are still listed when the page loads): %s" % u, file=sys.stderr)
    if not wordpress:
        print("None of these pages looks like WordPress. The fix list's steps are written for the WordPress editor.")
    print_guidance(site)
    print("Inventory: %s (%s)" % (out_path, plural(REQUESTS, "request")))


def cmd_check(a):
    site = web.normalize_url(a.site)
    ok, why = (True, "Not probed: --insecure or --connect-to is set.") if (SSL_CONTEXT or CONNECT_TO) else web.probe(site)
    print("Site:      %s" % why)
    if ok:
        guard_site(site)
        robots = web.Robots(site, ignore=a.ignore_robots)
        rest_ok, rest_why = rest_available(site.rstrip("/"), robots)
        print("Images:    %s" % ("They can be listed through the site's public WordPress REST API." if rest_ok
                                 else rest_why + " They will be read from the pages themselves."))
    found = guidance(site)
    print("Guidance:  %s" % ("; ".join("%s (%s)" % (name, path) for name, path in found) if found
                             else "no organization profile covers this site; the general writing guide applies."))
    print("Reports:   %s" % sclib.default_out("alt-text"))
    sys.exit(0 if ok else 1)


# ---------------------------------------------------------------- images for viewing

def data_uri_bytes(uri):
    """The bytes of a base64 data: image, or None for any other kind of data: address."""
    m = re.match(r"data:image/[\w.+-]+;base64,(.*)$", uri or "", re.S)
    try:
        return base64.b64decode(m.group(1)) if m else None
    except ValueError:
        return None


def megabytes(n):
    """A file size in words: kilobytes under one megabyte."""
    return "%.1f MB" % (n / 1048576.0) if n >= 1048576 else "%d KB" % max(1, round(n / 1024.0))


def is_image(data, content_type):
    """Whether a response body is an image: a PNG, JPEG, GIF or WebP file by its first bytes, or
    another image type by its Content-Type (an SVG only if it holds an <svg> element). A web
    page is never one, whatever its Content-Type says."""
    if altlib.image_size(data):
        return True
    kind = (content_type or "").split(";", 1)[0].strip().lower()
    head = data[:1024].lstrip().lower()
    if head.startswith((b"<!doctype html", b"<html", b"<head", b"<body", b"<script")):
        return False
    if kind == "image/svg+xml":
        return b"<svg" in data[:4096].lower()
    return kind.startswith("image/")


def fetch_one(order, a, robots, site_host):
    """Try each copy in turn and return (bytes, the copy, notes) for the first that is small
    enough to send; (None, None, notes) when none is. The notes say what was passed over."""
    notes, tried = [], 0
    for c in order:
        if tried >= a.tries:
            break
        url = c["url"]
        if urllib.parse.urlparse(url).netloc.lower() == site_host and not robots.allowed(url):
            notes.append("%s not read: %s" % (urllib.parse.urlparse(url).path, robots.stay_out()))
            continue
        tried += 1
        try:
            data, h = http_get(url, binary=True, max_bytes=a.max_bytes)
        except TooBig as e:
            notes.append("a copy of %s is over the %s limit" % (megabytes(e.size) if e.size else "unknown size", megabytes(a.max_bytes)))
            continue
        except urllib.error.HTTPError as e:
            notes.append("HTTP %s for %s" % (e.code, os.path.basename(urllib.parse.urlparse(url).path)))
            continue
        except (urllib.error.URLError, OSError, ValueError) as e:
            notes.append("could not fetch (%s)" % getattr(e, "reason", e))
            continue
        if not is_image(data, h.get("Content-Type")):
            notes.append("%s is not an image (%s)" % (os.path.basename(urllib.parse.urlparse(url).path) or url,
                                                      h.get("Content-Type") or "no content type"))
            continue
        size = altlib.image_size(data)
        if size and max(size[1], size[2]) > MAX_IMAGE_PIXELS:
            notes.append("a copy is %d by %d pixels, over the %d pixel limit" % (size[1], size[2], MAX_IMAGE_PIXELS))
            continue
        return data, c, notes
    return None, None, notes


def cmd_fetch_images(a):
    inv = load(a.inv)
    out_dir = a.dir or beside(a.inv, "images")
    os.makedirs(out_dir, exist_ok=True)
    want = set(a.keys.split(",")) if a.keys else None
    manifest_path = os.path.join(out_dir, "manifest.json")
    manifest = load(manifest_path) if os.path.exists(manifest_path) else {}
    site_host = urllib.parse.urlparse(inv.get("site") or "").netloc.lower()
    guard_site(inv.get("site") or "")
    robots = web.Robots(inv.get("site") or "", ignore=a.ignore_robots or not site_host)
    by_src = {}
    for r in inv["records"]:
        if want and r["key"] not in want:
            continue
        if r.get("src"):
            by_src.setdefault(abs_src(r, inv), []).append(r)
    saved = had = failed = 0
    skipped = []
    for src, recs in by_src.items():
        keys = [r["key"] for r in recs]
        if all(isinstance(manifest.get(k), dict) and manifest[k].get("file")
               and os.path.exists(os.path.join(out_dir, manifest[k]["file"])) for k in keys):
            had += 1
            continue
        inline = data_uri_bytes(src)
        if inline is not None:
            data, copy, notes = inline, {"url": "", "w": None, "h": None}, []
        else:
            # Every size the page and the Media Library name for this image. An inventory made
            # with WP-CLI lists none, so the file name's size suffix is all there is to go on.
            cands, seen = [], set()
            for r in recs:
                for c in r.get("sizes") or altlib.candidates(src):
                    if c["url"] not in seen:
                        seen.add(c["url"])
                        cands.append(c)
            placed = [c for c in cands if c["url"] == src] or [{"url": src, "w": None, "h": None}]
            order = placed if a.as_placed else altlib.pick_order(cands, a.max, a.min)
            data, copy, notes = fetch_one(order, a, robots, site_host)
        if data is None:
            too_big = any("limit" in n for n in notes)
            entry = {("skipped" if too_big else "error"): "; ".join(notes) or "no copy of the image could be fetched", "source": src}
            if too_big:
                skipped.append((src, entry["skipped"]))
            else:
                failed += 1
        else:
            size = altlib.image_size(data)
            ext = altlib.EXTENSION.get(size[0]) if size else (os.path.splitext(urllib.parse.urlparse(copy["url"] or src).path)[1].lower()[:5] or ".img")
            name = hashlib.sha1(src.encode()).hexdigest()[:12] + ext
            with open(os.path.join(out_dir, name), "wb") as f:
                f.write(data)
            entry = {"file": name, "source": copy["url"] or "inline image", "bytes": len(data)}
            if size:
                entry.update(format=size[0], width=size[1], height=size[2])
                if max(size[1], size[2]) < a.min:
                    notes.append("only a small copy was available (%d by %d pixels), so text in it may not be readable" % (size[1], size[2]))
            else:
                notes.append("not a PNG, JPEG, GIF or WebP file, so it may not open as an image")
            if notes:
                entry["note"] = "; ".join(notes)
            saved += 1
        for k in keys:
            manifest[k] = entry
    save(manifest, manifest_path)
    print("Images saved: %d. Already saved: %d. Skipped for size: %d. Failed: %d. Requests: %d." % (saved, had, len(skipped), failed, REQUESTS))
    for src, why in skipped[:20]:
        print("  skipped: %s (%s). Nobody has looked at this image yet: ask the person what it shows." % (src, why))
    if len(skipped) > 20:
        print("  and %d more; the manifest lists them all." % (len(skipped) - 20))
    print("Manifest: %s" % manifest_path)


# ---------------------------------------------------------------- review page

RECORD_FIELDS = ("key", "kind", "source", "post_id", "post_title", "permalink", "index", "tag_hash", "src", "alt_state", "alt",
                 "library_alt", "attachment_id", "wp_image", "region", "on_pages", "placements", "link_href", "link_text",
                 "caption", "heading", "text_before", "text_after", "alt_in_block_attrs")


def script_json(obj):
    """JSON that is safe inside an inline <script>: <, >, & and the two JavaScript line
    terminators are \\u escapes, so no text in it can close the script or open a comment."""
    out = json_text(obj)
    for ch in ("<", ">", "&", "\u2028", "\u2029"):
        out = out.replace(ch, "\\u%04x" % ord(ch))
    return out


def review_page(tpl, payload):
    """The review page: the template with the data in its script, and the page's Content
    Security Policy allowing that one script by its SHA-256 hash and nothing else."""
    page = clean_text(tpl.replace("/*__DATA__*/null", script_json(payload), 1))
    start = page.index("<script>") + len("<script>")
    body = page[start:page.index("</script>", start)]
    digest = base64.b64encode(hashlib.sha256(body.encode("utf-8")).digest()).decode()
    return page.replace("__SCRIPT_SHA256__", digest, 1)


def cmd_sheet(a):
    inv, props = load(a.inv), load(a.proposals)
    out_path = a.out or beside(a.inv, "alt-review.html")
    images = a.images or (beside(a.inv, "images") if os.path.exists(os.path.join(beside(a.inv, "images"), "manifest.json")) else None)
    plist = proposals_of(props)
    recs = {r["key"]: r for r in inv["records"]}
    missing = [p["key"] for p in plist if p["key"] not in recs]
    if missing:
        die("Proposals name keys that are not in the inventory: %s" % ", ".join(missing[:10]))
    # Each card shows the copy fetch-images saved, so the page works offline and for a local
    # site whose host name only resolves through a port mapping.
    local, unseen, outdir = {}, {}, os.path.dirname(os.path.abspath(out_path))
    if images:
        for k, v in load(os.path.join(images, "manifest.json")).items():
            if not isinstance(v, dict):
                continue
            path = os.path.join(images, v.get("file") or "")
            if v.get("file") and os.path.exists(path):
                local[k] = urllib.parse.quote(os.path.relpath(os.path.abspath(path), outdir).replace(os.sep, "/"))
            else:
                unseen[k] = v.get("skipped") or v.get("error") or "the image could not be fetched"
    rows, flagged = [], 0
    for p in plist:
        r = recs[p["key"]]
        p = dict(p)
        # The flag can be added here and is never removed: text with a name, a number, a date
        # or transcribed words has to be checked by someone who knows the image.
        reasons = altlib.fact_reasons("" if p.get("decorative") else p.get("proposed_alt"), p)
        p["confirm_facts"] = bool(p.get("confirm_facts")) or bool(reasons)
        p["fact_reasons"] = reasons
        flagged += p["confirm_facts"]
        row = {"p": p, "r": {k: r.get(k) for k in RECORD_FIELDS}}
        row["r"]["src"] = abs_src(r, inv)
        row["r"]["local"] = local.get(p["key"])
        row["r"]["unseen"] = unseen.get(p["key"])
        rows.append(row)
    payload = {"site": inv.get("site"), "mode": (props.get("mode") if isinstance(props, dict) else None) or inv.get("options", {}).get("mode", "fill"),
               "id": hashlib.sha1((inv.get("site", "") + inv.get("generated_gmt", "") + os.path.abspath(a.proposals)).encode()).hexdigest()[:10],
               "rows": rows}
    with open(os.path.join(HERE, "review-sheet.html"), encoding="utf-8") as f:
        tpl = f.read()
    write_text(out_path, review_page(tpl, payload))
    print("Review page: %s (%s%s; %d ask the person to check names, numbers or wording)." % (
        out_path, plural(len(rows), "image"), ", %d shown from saved copies" % sum(1 for r in rows if r["r"]["local"]) if images else "", flagged))
    print("The person opens each image, decides, then chooses Save decisions. The file lands in their Downloads folder as alt-decisions-%s.json." % payload["id"])
    if a.open:
        webbrowser.open(pathlib.Path(out_path).resolve().as_uri())


# ---------------------------------------------------------------- what a decision means

def resolve(p):
    """(decision, action, text): what the person decided for one proposal. action is set,
    decorative or none (nothing decided, or skipped)."""
    d = (p.get("decision") or "pending").lower()
    if d == "accept":
        return (d, "decorative", "") if p.get("decorative") else (d, "set", p.get("proposed_alt") or "")
    if d == "edit":
        return d, "set", p.get("final_alt") or ""
    if d == "decorative":
        return d, "decorative", ""
    return d, "none", ""


def decision_problem(p, d, action, text):
    """Why this decision cannot be used as it stands, or None."""
    if d not in ("pending", "skip", "accept", "edit", "decorative"):
        return "%s: unknown decision %r" % (p["key"], d)
    if action == "set" and not text.strip():
        return "%s: approved text is empty" % p["key"]
    if "<" in text or ">" in text:
        return "%s: alt text contains < or >, which WordPress treats as HTML; reword it without them" % p["key"]
    # Accepted as drafted, the text is still the describer's: a name, number, date or
    # transcribed wording in it stands only once the person says they checked it.
    if action == "set" and not p.get("facts_confirmed") and (p.get("confirm_facts") or (d == "accept" and altlib.fact_reasons(text, p))):
        return ("%s: the text has %s and nobody has confirmed it. Ask the person to check it against the image, then "
                "record \"facts_confirmed\": true (the review page does this when its box is ticked)" % (
                    p["key"], " and ".join(altlib.fact_reasons(text, p)) or "a name, number or wording to check"))
    return None


# ---------------------------------------------------------------- fix list

LIST_CSS = """
body{font:1rem/1.55 system-ui,-apple-system,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;color:#1b1b1b;background:#fff;
max-width:60rem;margin:0 auto;padding:1.5rem}
h1{font-size:1.9rem;line-height:1.2;margin:0 0 .5rem}
h2{font-size:1.45rem;margin:2.5rem 0 .5rem;border-top:2px solid #1b1b1b;padding-top:1rem}
h3{font-size:1.15rem;margin:1.75rem 0 .5rem}
a{color:#0b4f9e}a:focus{outline:3px solid #0b4f9e;outline-offset:2px}
.meta{color:#444}.box{border-left:.3rem solid #0b4f9e;background:#f3f7fc;padding:.75rem 1rem;margin:1rem 0}
.fix{border:1px solid #767676;border-radius:.4rem;padding:.25rem 1rem 1rem;margin:1rem 0}
.fix img{max-width:14rem;max-height:10rem;display:block;margin:.5rem 0;border:1px solid #767676}
dl{margin:.5rem 0}dt{font-weight:600;margin-top:.6rem}dd{margin:0 0 0 0;overflow-wrap:anywhere}
.new{font-size:1.1rem;background:#f1f1f1;padding:.4rem .6rem;border-radius:.25rem;display:inline-block}
ol,ul{padding-left:1.4rem}table{border-collapse:collapse;width:100%;margin:.5rem 0 1rem}
th,td{border:1px solid #767676;padding:.35rem .5rem;text-align:left;vertical-align:top;overflow-wrap:anywhere}
th{background:#eef2f7}caption{text-align:left;font-weight:600;padding:.25rem 0}
.skip{position:absolute;left:-999px}.skip:focus{left:1rem;top:1rem;background:#fff;padding:.5rem}
@media print{a{color:#000}.fix{break-inside:avoid}}
"""

REGION_WORDS = {"header": "header", "footer": "footer", "navigation": "menu", "sidebar": "sidebar"}


def change_of(current, new):
    """What happens to this image's alt, in words for the fix list."""
    if current is None and not new:
        return "Add an empty alt"
    if (current or "") == new:
        return "No change: empty is right" if not new else "No change"
    if not new:
        return "Make the alt empty"
    return "Replace" if current else "Add"


def place_of(r):
    """Where the change is made: page (the editor), library (the Media Library), either (the
    page if the image can be selected there, else the library) or template (theme, menu, widget)."""
    kind = r["kind"]
    if kind in ("featured", "gallery", "library"):
        return "library"
    if kind == "rendered":
        return "template" if r.get("region") in REGION_WORDS else "either"
    if r.get("wp_image") is False and r.get("attachment_id"):
        return "either"
    return "page"


def shown_with(r):
    """What sits with the image on the page, so it can be found: link text, caption or heading."""
    for label, key in (("In the link", "link_text"), ("Caption", "caption"), ("Under the heading", "heading")):
        text = " ".join((r.get(key) or "").split())
        if text:
            return "%s: %s" % (label, text if len(text) <= 100 else text[:99] + "…")
    return ""


def admin_links(r, site):
    """(edit this page, open this Media Library item) in wp-admin, each "" when its id is unknown."""
    admin = (site or "").rstrip("/") + "/wp-admin/post.php?post=%d&action=edit"
    return (admin % r["post_id"] if r.get("post_id") else "", admin % r["attachment_id"] if r.get("attachment_id") else "")


def steps_for(r, new, update_library, site, team):
    """The clicks, in order, for one image."""
    name = urllib.parse.unquote(os.path.basename(urllib.parse.urlparse(r.get("src") or "").path)) or "the image"
    edit, lib = admin_links(r, site)
    box = ("Type or paste the new alt text in the box, in place of anything already there." if new else
           "Delete anything in the box and leave it empty. An empty box tells screen readers to pass over the image.")
    in_page = [
        "Sign in to WordPress and open this page for editing%s." % ("" if edit else " (go to the page and choose Edit Page in the bar across the top)"),
        "Click the image in the editor (%s)." % name,
        "Find the box labeled \"Alternative text\". In the block editor it is in the settings panel on the right, under the "
        "Block tab. In the classic editor, click the pencil icon that appears on the image.",
        box,
        "Choose Update (or Save) to save the page.",
    ]
    in_library = [
        "Sign in to WordPress and open this image in the Media Library%s." % (
            "" if lib else " (Media, then Library, then search for \"%s\" and click the image)" % file_stem(r.get("src") or name)),
        "Find the box labeled \"Alternative Text\" (some versions say \"Alt Text\").",
        box,
        "Choose Update if the screen has that button. The pop-up version saves when you click outside the box.",
    ]
    place = place_of(r)
    if place == "template":
        return ["This image is in the site's %s, which the theme, a menu or a widget draws. Editing the page does not change it." % REGION_WORDS[r["region"]],
                "If you manage the site's widgets or menus (Appearance, then Widgets or Menus), look for the image there and set its alt text.",
                "Otherwise send this entry to %s." % team]
    if place == "library":
        return in_library + ["Reload the page and check that the image has the new text. A cache can keep showing the old page for a while."]
    if place == "either":
        return in_page[:2] + ["If the image cannot be clicked in the editor (a featured image, a banner, a staff listing or a gallery draws it), "
                              "skip to the Media Library steps below."] + in_page[2:] + ["Media Library steps:"] + in_library
    steps = list(in_page)
    if not new and r.get("alt") is None:
        steps.append("If a checker still reports this image afterwards, send this entry to %s: the image's code needs an empty alt attribute added by hand." % team)
    if update_library and r.get("attachment_id"):
        steps += ["Then set the same text in the Media Library, so the image carries it wherever it is used next. Open the image there%s." % (
            " with the link under these steps" if lib else " (Media, then Library, then search for \"%s\" and click the image)" % file_stem(r.get("src") or name))] + in_library[1:4]
    return steps


def fix_rows(inv, props, draft):
    """One row per proposal, with everything a later step needs: the fix list, the workbook and
    decisions.json all come from these rows."""
    recs = {r["key"]: r for r in inv["records"]}
    order = {r["key"]: i for i, r in enumerate(inv["records"])}
    site = inv.get("site") or ""
    team = profiles.load(None, site).get("team_name") or "your web team"
    rows, problems = [], []
    for p in proposals_of(props):
        r = recs.get(p["key"])
        if not r:
            problems.append("%s: not in this inventory" % p["key"])
            continue
        d, action, text = resolve(p)
        if d == "pending" and draft:
            action, text = ("decorative", "") if p.get("decorative") else ("set", p.get("proposed_alt") or "")
        elif action != "none":
            bad = decision_problem(p, d, action, text)
            if bad:
                problems.append(bad)
                continue
        text = " ".join(text.split())
        update_library = bool(p.get("update_library")) and bool(r.get("attachment_id"))
        edit, lib = admin_links(r, site)
        change = change_of(r.get("alt"), text) if action != "none" else ""
        rows.append({
            "p": p, "r": r, "decision": d, "action": action, "new_alt": text, "change": change,
            "status": {"pending": "Recommended, not yet approved" if draft else "Not decided", "skip": "Skipped"}.get(d, "Approved"),
            "listed": action != "none" and not change.startswith("No change"), "no_change": change.startswith("No change"),
            "place": place_of(r), "update_library": update_library, "edit_url": edit, "library_url": lib,
            "steps": steps_for(r, text, update_library, site, team) if action != "none" else [],
            "image": abs_src(r, inv), "order": order[p["key"]],
            "needs_check": bool(p.get("confirm_facts") or altlib.fact_reasons(text, p)),
        })
    first = {}
    for row in rows:
        page = row["r"].get("permalink") or ""
        first[page] = min(first.get(page, row["order"]), row["order"])
    rows.sort(key=lambda x: (first[x["r"].get("permalink") or ""], x["order"]))
    return rows, problems, team


def current_alt_words(r):
    if r.get("alt") is None:
        return "(no alt attribute)"
    return r["alt"] if r["alt"].strip() else "Empty (alt=\"\")"


def page_issue(p):
    """What the page itself needs, beyond alt: an instruction printed in the image, or text that
    is too long for alt and belongs in the page."""
    out = []
    if (p.get("instructions_in_image") or "").strip():
        out.append('The image prints the instruction "%s". If following it takes sight (a code to scan, a part of the '
                   "picture to click), put it on the page as text or a link." % p["instructions_in_image"].strip())
    if (p.get("page_text_needed") or "").strip():
        out.append(p["page_text_needed"].strip())
    return " ".join(out)


def _e(text):
    return html.escape(str(text if text is not None else ""), quote=True)


def _a(url, text=None):
    """A link for an http or https address; any other address (javascript:, data:) is shown as
    text, never linked."""
    if not re.match(r"https?://", str(url or ""), re.I):
        return _e(text or url)
    return '<a href="%s">%s</a>' % (_e(url), _e(text or url))


# The fix list runs no script, and this keeps it that way for anything a page put in it.
LIST_CSP = "script-src 'none'; object-src 'none'; base-uri 'none'; form-action 'none'"


def fix_list_html(inv, rows, team, draft, today):
    site = inv.get("site") or ""
    todo = [x for x in rows if x["listed"] and x["place"] != "template"]
    theme = [x for x in rows if x["listed"] and x["place"] == "template"]
    same = [x for x in rows if x["no_change"]]
    open_ = [x for x in rows if x["action"] == "none"]
    pages = []
    for x in todo:
        if x["r"].get("permalink") not in pages:
            pages.append(x["r"].get("permalink"))
    title = "Alt text fix list: %s" % site
    H = ['<!doctype html><html lang="en"><head><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="%s">'
         '<meta name="viewport" content="width=device-width,initial-scale=1"><title>%s</title><style>%s</style></head><body>'
         % (LIST_CSP, _e(title), LIST_CSS),
         '<a class="skip" href="#fixes">Skip to the list</a><main>', "<h1>Alt text fix list</h1>",
         '<p class="meta">%s<br>%s. %s to change on %s.</p>' % (
             _a(site), long_date(today), plural(len(todo) + len(theme), "image"), plural(len(pages), "page"))]
    if draft:
        H.append('<p class="box"><strong>This is a draft.</strong> Entries marked "Recommended, not yet approved" were drafted '
                 "from the image and the page and have not been checked by anyone who knows the image. Check each one, and "
                 "every name, number and date in it, before using it.</p>")
    H.append("<h2>How to use this list</h2><ol>"
             "<li>Work through one page at a time. Each entry shows the image, the alt text it has now, the new alt text, and the steps.</li>"
             "<li>Copy the new alt text exactly. It was approved as written.</li>"
             "<li>You need to be signed in to WordPress with permission to edit the page. The links that open a page or an image for editing ask you to sign in first.</li>"
             "<li>When you have finished, ask for the images to be counted again to see what is left.</li></ol>")
    H.append('<h2 id="fixes">Changes to make</h2>')
    if not todo:
        H.append("<p>Nothing to change in the pages or the Media Library.</p>")
    for page in pages:
        mine = [x for x in todo if x["r"].get("permalink") == page]
        name = mine[0]["r"].get("post_title") or web.page_label(page or "", site)
        H.append("<h3>Page: %s</h3>" % _e(name))
        links = [_a(page, "View the page")] if page else []
        if mine[0]["edit_url"]:
            links.append(_a(mine[0]["edit_url"], "Open the page for editing"))
        H.append("<p>%s</p>" % " &middot; ".join(links))
        for n, x in enumerate(mine, 1):
            r, p = x["r"], x["p"]
            file_name = urllib.parse.unquote(os.path.basename(urllib.parse.urlparse(x["image"]).path)) or "image"
            H.append('<section class="fix" aria-label="%s, image %d: %s">' % (_e(name), n, _e(file_name)))
            H.append("<h4>Image %d of %d: %s</h4>" % (n, len(mine), _e(file_name)))
            if re.match(r"https?://", x["image"]):
                H.append('<img src="%s" alt="%s" loading="lazy">' % (_e(x["image"]), _e(x["new_alt"])))
            H.append("<dl>")
            if shown_with(r):
                H.append("<dt>Find it by</dt><dd>%s</dd>" % _e(shown_with(r)))
            if r.get("link_href") is not None:
                H.append("<dt>The image is a link</dt><dd>It goes to %s. Its alt text is what a screen reader says for the link%s.</dd>" % (
                    _e(r["link_href"] or "(no address)"), "" if not (r.get("link_text") or "").strip() else ", together with the link's own words"))
            if r.get("on_pages"):
                H.append("<dt>Also on</dt><dd>%s. One change fixes them all.</dd>" % plural(r["on_pages"] - 1, "other page"))
            H.append("<dt>Alt text now</dt><dd>%s</dd>" % _e(current_alt_words(r)))
            H.append('<dt>New alt text</dt><dd>%s</dd>' % ('<span class="new">%s</span>' % _e(x["new_alt"]) if x["new_alt"] else
                                                          "None. Leave the box empty: this image is decoration, or the text beside it already says it."))
            if draft:
                H.append("<dt>Status</dt><dd>%s%s</dd>" % (_e(x["status"]), ". Check the names, numbers and wording against the image."
                                                         if x["needs_check"] and x["decision"] == "pending" else ""))
            H.append("<dt>What to do</dt><dd><ol>%s</ol>" % "".join("<li>%s</li>" % _e(s) for s in x["steps"]))
            extra = []
            if x["library_url"] and x["place"] in ("library", "either") or (x["library_url"] and x["update_library"]):
                extra.append(_a(x["library_url"], "Open this image in the Media Library"))
            if extra:
                H.append("<p>%s</p>" % " &middot; ".join(extra))
            H.append("</dd>")
            if p.get("reason"):
                H.append("<dt>Why this text</dt><dd>%s</dd>" % _e(p["reason"]))
            if page_issue(p):
                H.append("<dt>The page also needs</dt><dd>%s</dd>" % _e(page_issue(p)))
            H.append("</dl></section>")
    if theme:
        H.append("<h2>For %s</h2><p>These images come from the site's theme, a menu or a widget. Editing a page does not "
                 "change them. Each is listed once however many pages it is on.</p>" % _e(team))
        H.append('<table><caption>Images outside the page content</caption><thead><tr><th scope="col">Image</th><th scope="col">Where</th>'
                 '<th scope="col">Alt text now</th><th scope="col">New alt text</th><th scope="col">Seen on</th></tr></thead><tbody>')
        for x in theme:
            r = x["r"]
            H.append("<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s%s</td></tr>" % (
                _a(x["image"], os.path.basename(urllib.parse.urlparse(x["image"]).path)), _e(REGION_WORDS[r["region"]].capitalize()),
                _e(current_alt_words(r)), _e(x["new_alt"] or "Empty (decoration)"), _a(r.get("permalink") or site),
                _e(" and %s" % plural(r["on_pages"] - 1, "other page") if r.get("on_pages") else "")))
        H.append("</tbody></table>")
    if same:
        H.append("<h2>Already right</h2><p>%s reviewed and left as %s: the alt text on the page is the approved text.</p>" % (
            plural(len(same), "image was", "images were"), "it is" if len(same) == 1 else "they are"))
    if open_:
        H.append("<h2>Not decided</h2><p>%s not in this list because nobody has decided %s yet, or %s skipped. "
                 "The workbook lists them.</p>" % (plural(len(open_), "image is", "images are"),
                                                    "it" if len(open_) == 1 else "them", "it was" if len(open_) == 1 else "they were"))
    H.append("<h2>About this list</h2><ul>"
             "<li>Each new alt text was drafted from the image and its page, then accepted or corrected by a person. "
             "Nothing here was changed on the site.</li>"
             "<li>Alt text is checked for whether it is right by people, not by tools. Automated checkers only see whether it exists.</li>"
             "<li>The workbook saved beside this page has the same entries in a table.</li>"
             "<li>Made with %s %s.</li></ul></main></body></html>" % (_a(sclib.PROJECT_URL, "site-optimization"), sclib.VERSION))
    return "\n".join(H)


def fix_list_sheets(inv, rows, team, draft, today):
    site = inv.get("site") or ""
    todo = [x for x in rows if x["listed"] and x["place"] != "template"]
    theme = [x for x in rows if x["listed"] and x["place"] == "template"]
    other = [x for x in rows if not x["listed"]]

    def image(x):
        return Link(x["image"], urllib.parse.unquote(os.path.basename(urllib.parse.urlparse(x["image"]).path)) or "image")

    def page(x):
        url = x["r"].get("permalink") or ""
        return Link(url, x["r"].get("post_title") or web.page_label(url, site)) if url else ""

    start = [Styled("Alt text fix list", TITLE), Link(site),
             "%s. %s to change." % (long_date(today), plural(len(todo) + len(theme), "image")), ""]
    if draft:
        start += [Styled("This is a draft", BOLD),
                  "Rows marked \"Recommended, not yet approved\" were drafted from the image and the page and have not been "
                  "checked by anyone who knows the image. Check each one, and every name, number and date in it, before using it.", ""]
    start += [Styled("How to use this workbook", BOLD),
              "1. Open the tab \"Fix list\". There is one row for each image, in page order.",
              "2. Click the link in \"Open for editing\" and sign in to WordPress. If the cell is empty, open the page and choose Edit Page.",
              "3. Follow the steps in the row, and copy the text from \"New alt text\" exactly.",
              "4. An empty \"New alt text\" cell means the box is left empty on purpose: the image is decoration.",
              "5. When you have finished, ask for the images to be counted again to see what is left.",
              "", Styled("What this cannot tell you", BOLD),
              "Whether alt text is right is decided by people. Each text here was drafted from the image and its page, then "
              "accepted or corrected by a person. Automated checkers only see whether alt text exists."]
    head = ["Page", "Image", "Find it by", "Alt text now", "New alt text", "Change", "Steps", "Open for editing",
            "Media Library", "Why this text", "The page also needs"] + (["Status"] if draft else [])
    widths = [30, 26, 34, 34, 44, 18, 70, 18, 18, 40, 40] + ([26] if draft else [])
    fix = []
    for x in todo:
        row = [page(x), image(x), shown_with(x["r"]), current_alt_words(x["r"]), x["new_alt"], x["change"],
               "\n".join("%d. %s" % (n, s) for n, s in enumerate(x["steps"], 1)),
               Link(x["edit_url"], "Edit the page") if x["edit_url"] else "",
               Link(x["library_url"], "Open the image") if x["library_url"] else "",
               x["p"].get("reason") or "", page_issue(x["p"])]
        fix.append(row + ([x["status"]] if draft else []))
    sheets = [("Start here", None, [[t] for t in start], [110]), ("Fix list", head, fix, widths)]
    if theme:
        sheets.append(("For your web team", ["Image", "Where", "Alt text now", "New alt text", "Seen on", "Other pages"],
                       [[image(x), REGION_WORDS[x["r"]["region"]].capitalize(), current_alt_words(x["r"]), x["new_alt"], page(x),
                         (x["r"].get("on_pages") or 1) - 1] for x in theme], [30, 14, 34, 44, 34, 12]))
    if other:
        sheets.append(("No change or not decided", ["Page", "Image", "Alt text now", "Drafted alt text", "Status"],
                       [[page(x), image(x), current_alt_words(x["r"]),
                         "" if x["p"].get("decorative") else (x["p"].get("proposed_alt") or ""),
                         "Reviewed: no change needed" if x["no_change"] else x["status"]] for x in other], [30, 26, 34, 44, 28]))
    return sheets


def decisions_doc(inv, props, rows, draft):
    """Everything about each decision that a later step could need to act on it: which post, which
    image in it, which Media Library item, the alt it had and the alt it should have."""
    out = []
    for x in rows:
        r, p = x["r"], x["p"]
        out.append({
            "key": r["key"], "kind": r["kind"], "source": r.get("source") or "wp-cli",
            "permalink": r.get("permalink"), "post_id": r.get("post_id") or 0, "index": r.get("index"),
            "tag_hash": r.get("tag_hash"), "attachment_id": r.get("attachment_id") or 0, "src": x["image"],
            "region": r.get("region"), "old_alt": r.get("alt"), "old_alt_state": r.get("alt_state"), "library_alt": r.get("library_alt"),
            "decision": x["decision"], "action": x["action"], "new_alt": x["new_alt"] if x["action"] != "none" else None,
            "change": x["change"], "update_library": x["update_library"], "place": x["place"],
            "edit_url": x["edit_url"], "library_url": x["library_url"],
            "proposed_alt": p.get("proposed_alt"), "proposed_decorative": bool(p.get("decorative")),
            "confirm_facts": bool(p.get("confirm_facts")) or x["needs_check"], "facts_confirmed": bool(p.get("facts_confirmed")),
            "viewed": bool(p.get("viewed")), "reason": p.get("reason") or "", "confidence": p.get("confidence") or "",
            "instructions_in_image": p.get("instructions_in_image") or "",
        })
    return {"tool": "site-optimization alt-text decisions 1", "version": sclib.VERSION, "site": inv.get("site"),
            "inventory_generated_gmt": inv.get("generated_gmt"), "generated_gmt": now(), "draft": bool(draft),
            "mode": (props.get("mode") if isinstance(props, dict) else None) or (inv.get("options") or {}).get("mode"),
            "decisions": out}


def cmd_fix_list(a):
    inv, props = load(a.inv), load(a.decisions)
    rows, problems, team = fix_rows(inv, props, a.draft)
    if problems:
        die("Fix these before making the list:\n  " + "\n  ".join(problems))
    if not any(x["action"] != "none" for x in rows):
        die("Nothing is decided yet: every proposal is pending or skipped. The person decides on the review page first, "
            "or pass --draft for a list of recommendations marked as not yet approved.")
    out_dir = a.out or os.path.dirname(os.path.abspath(a.inv))
    os.makedirs(out_dir, exist_ok=True)
    today = datetime.date.today()
    stem = "%s-alt-text-fix-list%s-%s" % (web.site_slug(inv.get("site") or "site"), "-draft" if a.draft else "", today.isoformat())
    paths = {"page": os.path.join(out_dir, stem + ".html"), "workbook": os.path.join(out_dir, stem + ".xlsx"),
             "decisions": os.path.join(out_dir, "decisions.json")}
    write_text(paths["page"], fix_list_html(inv, rows, team, a.draft, today))
    write_xlsx(paths["workbook"], fix_list_sheets(inv, rows, team, a.draft, today), title="Alt text fix list: %s" % inv.get("site"))
    save(decisions_doc(inv, props, rows, a.draft), paths["decisions"])
    listed = [x for x in rows if x["listed"]]
    print("Fix list%s: %s on %s, %d of them for the web team. %d already right. %d not decided or skipped." % (
        " (draft)" if a.draft else "", plural(len(listed), "image"),
        plural(len({x["r"].get("permalink") for x in listed}), "page"), sum(1 for x in listed if x["place"] == "template"),
        sum(1 for x in rows if x["no_change"]), sum(1 for x in rows if x["action"] == "none")))
    print("Page:      " + paths["page"])
    print("Workbook:  " + paths["workbook"])
    print("Decisions: " + paths["decisions"])
    if a.open:
        webbrowser.open(pathlib.Path(paths["page"]).resolve().as_uri())


# ---------------------------------------------------------------- WP-CLI: apply, report, restore

def decisions_from(inv, props):
    recs = {r["key"]: r for r in inv["records"]}
    out, problems = [], []
    lib_targets = {}
    # A content image's attachment id is read from its wp-image-N class, which copied markup can
    # carry onto a different file. An id on more than one file names the wrong image for some
    # of them, so a library write through it is refused.
    files_by_aid = {}
    for r in inv["records"]:
        if r.get("attachment_id") and r.get("src"):
            files_by_aid.setdefault(r["attachment_id"], set()).add(file_stem(r["src"]).lower())
    shared = {}
    for p in proposals_of(props):
        d, action, text = resolve(p)
        if d in ("pending", "skip"):
            continue
        r = recs.get(p["key"])
        if not r:
            problems.append("%s: not in this inventory" % p["key"])
            continue
        if r.get("source") in ("rest", "pages"):
            problems.append("%s: comes from the public inventory, which reads rendered pages and cannot be applied; run alt-inventory.php" % p["key"])
            continue
        bad = decision_problem(p, d, action, text)
        if bad:
            problems.append(bad)
            continue
        upd = bool(p.get("update_library")) and bool(r.get("attachment_id"))
        if upd and r["kind"] == "content" and len(files_by_aid.get(r["attachment_id"], ())) > 1:
            shared.setdefault(r["attachment_id"], []).append(r["key"])
            continue
        if r["kind"] == "content" and action == "decorative" and r["alt_state"] == "empty" and not upd:
            continue  # already alt=""; nothing to write
        if r["kind"] == "content" and action == "set" and (r.get("alt") or "") == text and not upd:
            continue
        if upd or r["kind"] in ("featured", "gallery", "library"):
            prev = lib_targets.get(r.get("attachment_id"))
            if prev is not None and prev != text and action == "set":
                problems.append("Media Library item %s would get two different alts (%r and %r); untick 'also update the library' on one" % (r["attachment_id"], prev, text))
            lib_targets[r.get("attachment_id")] = text
        row = {k: r.get(k) for k in ("key", "kind", "post_id", "index", "tag_hash", "attachment_id", "src", "alt_state", "alt", "library_alt")}
        row.update({"action": action, "new_alt": text, "update_library": upd})
        out.append(row)
    for aid, keys in shared.items():
        problems.append("Media Library item %s: the class wp-image-%s is on %d different files in this inventory, so it may not name the image on the page; untick 'also update the library' on %s" % (
            aid, aid, len(files_by_aid[aid]), ", ".join(keys[:8]) + (" and %d more" % (len(keys) - 8) if len(keys) > 8 else "")))
    return out, problems


def read_text(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def cmd_build_apply(a):
    inv, props = load(a.inv), load(a.decisions)
    decisions, problems = decisions_from(inv, props)
    if problems:
        die("Fix these before building:\n  " + "\n  ".join(problems))
    if not decisions:
        die("Nothing to apply: every decision is skip, pending, or already true on the site.")
    doc = {"tool": "alt-text decisions 1", "site": inv.get("site"), "blog_id": inv.get("blog_id"), "decisions": decisions}
    b64 = base64.b64encode(json_text(doc).encode("utf-8")).decode()
    src = re.sub(r"^<\?php\s*", "", read_text(os.path.join(HERE, "alt-apply.php")), count=1)
    php = "<?php\n$alt_text_decisions = json_decode( base64_decode( '%s' ), true );\n%s" % (b64, src)
    with open(a.out, "w", encoding="utf-8") as f:
        f.write(php)
    kinds = {}
    for d in decisions:
        kinds[(d["kind"], d["action"])] = kinds.get((d["kind"], d["action"]), 0) + 1
    print("wrote %s for %s: %s" % (a.out, inv.get("site"), ", ".join("%s %s x%d" % (k, act, n) for (k, act), n in sorted(kinds.items()))))
    print("library updates: %d" % sum(1 for d in decisions if d["update_library"] or d["kind"] in ("featured", "gallery", "library")))


def cmd_report(a):
    out = load(a.apply_out)
    os.makedirs(a.dir, exist_ok=True)
    stamp = out.get("generated_gmt", now()).replace(":", "")
    lines = ["# Alt text changes: %s" % out.get("site"), "",
             "%s, %s." % ("Applied" if out.get("applied") else "Dry run, nothing written", out.get("generated_gmt")), ""]
    for p in out.get("posts", []):
        if p.get("backup_b64"):
            path = os.path.join(a.dir, "post-%s-before-%s.html" % (p["post_id"], stamp))
            with open(path, "wb") as f:
                f.write(base64.b64decode(p["backup_b64"]))
            p["backup_file"] = path
            del p["backup_b64"]
    lib_before = {str(i["attachment_id"]): i["before"] for i in out.get("library", []) if i.get("status") == "changed"}
    if lib_before:
        save(lib_before, os.path.join(a.dir, "library-alt-before-%s.json" % stamp))

    def status_of(x):
        return x.get("status", "") + ((": " + x["reason"]) if x.get("reason") else "")

    lines += ["## Pages", "", "| Post | Page | Images | Status | Revision | Backup |", "|---|---|---|---|---|---|"]
    for p in out.get("posts", []):
        lines.append("| %s | %s | %s | %s | %s | %s |" % (
            p["post_id"], p.get("permalink", ""), p.get("images", ""), status_of(p),
            p.get("revision_id") or "", os.path.basename(p.get("backup_file", ""))))
    lines += ["", "## Images", "", "| Key | Status | Before | After |", "|---|---|---|---|"]
    # The apply edits each page from its last image back, so offsets stay valid; list them in
    # page order: pages as the run met them, then images in the page, then library-only ones.
    post_pos = {p["post_id"]: n for n, p in enumerate(out.get("posts", []))}

    def page_order(key):
        m = re.match(r"p(\d+)-([a-z])(\d+)$", key or "")
        return (post_pos.get(int(m.group(1)), len(post_pos)), m.group(2) != "i", int(m.group(3))) if m else (len(post_pos) + 1, True, 0)

    def alt_in(tag):
        m = re.search(r"\salt\s*=\s*(\"[^\"]*\"|'[^']*'|[^\s>]+)", tag or "")
        if not m:
            return "(no alt)"
        return html.unescape(m.group(1).strip("\"'")) or "(empty)"

    rows = []
    for r in out.get("results", []):
        rows.append((r["key"], "| %s | %s | %s | %s |" % (r["key"], status_of(r),
                                                          alt_in(r.get("before")).replace("|", "\\|") if r.get("before") else "",
                                                          alt_in(r.get("after")).replace("|", "\\|") if r.get("after") else "")))
    # Gallery, featured and library-only records change only in the Media Library: list them
    # here too, so this table has one row per decided image.
    seen = {r["key"] for r in out.get("results", [])}
    for i in out.get("library", []):
        if i.get("key") and i["key"] not in seen:
            rows.append((i["key"], "| %s | %s (Media Library item %s) | %s | %s |" % (
                i["key"], status_of(i), i["attachment_id"],
                (i["before"] or "(empty)").replace("|", "\\|"), (i["after"] or "(empty)").replace("|", "\\|"))))
    lines += [row for _, row in sorted(rows, key=lambda x: page_order(x[0]))]
    if out.get("library"):
        lines += ["", "## Media Library", "", "| Attachment | Status | Before | After |", "|---|---|---|---|"]
        for i in out["library"]:
            lines.append("| %s | %s | %s | %s |" % (i["attachment_id"], status_of(i),
                                                    i["before"].replace("|", "\\|"), i["after"].replace("|", "\\|")))
    # A dry run's files are named apart, so an apply-result-* path always means a real apply.
    kind = "" if out.get("applied") else "dry-run-"
    log = os.path.join(a.dir, "%schange-log-%s.md" % (kind, stamp))
    with open(log, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    save(out, os.path.join(a.dir, "%s-%s.json" % ("apply-result" if out.get("applied") else "dry-run-result", stamp)))
    bad = [p for p in out.get("posts", []) if p.get("status") in ("failed", "saved-with-differences")]
    print("change log: %s" % log)
    print("posts: %d, images: %d changed/would change, %d skipped; library: %d" % (
        len(out.get("posts", [])), sum(1 for r in out.get("results", []) if r["status"] in ("changed", "would-change")),
        sum(1 for r in out.get("results", []) if r["status"] == "skipped"), len(out.get("library", []))))
    if bad:
        print("ATTENTION: %d post(s) failed or saved with differences; see the log." % len(bad))
        sys.exit(2)


def cmd_build_restore(a):
    res = load(a.apply_result)
    if not res.get("applied"):
        die("That result is from a dry run; there is nothing to restore.")
    posts = []
    for p in res.get("posts", []):
        if p.get("status") not in ("saved", "saved-with-differences"):
            continue
        path = p.get("backup_file")
        if path and not os.path.exists(path):
            # report writes the backups beside the apply result; the recorded path is relative
            # to wherever report ran.
            near = beside(a.apply_result, os.path.basename(path))
            path = near if os.path.exists(near) else path
        if not path or not os.path.exists(path):
            die("Backup for post %s is missing (%s). Restore it from its revisions in wp-admin instead." % (p["post_id"], path))
        with open(path, "rb") as f:
            # applied_sha256 is the content the apply left in the post: the restore leaves a post
            # alone once it holds anything else.
            posts.append({"post_id": p["post_id"], "content_b64": base64.b64encode(f.read()).decode(),
                          "applied_sha256": p.get("applied_sha256")})
    library = [{"attachment_id": i["attachment_id"], "before": i["before"], "after": i["after"]}
               for i in res.get("library", []) if i.get("status") == "changed"]
    if not posts and not library:
        die("Nothing in that result was changed.")
    doc = {"site": res["site"], "blog_id": res.get("blog_id"), "posts": posts, "library": library}
    b64 = base64.b64encode(json_text(doc).encode("utf-8")).decode()
    src = re.sub(r"^<\?php\s*", "", read_text(os.path.join(HERE, "alt-restore.php")), count=1)
    with open(a.out, "w", encoding="utf-8") as f:
        f.write("<?php\n$alt_text_restore_data = json_decode( base64_decode( '%s' ), true );\n%s" % (b64, src))
    print("wrote %s: %d post(s), %d library item(s) for %s" % (a.out, len(posts), len(library), res["site"]))


# ---------------------------------------------------------------- developer extra: checker scores

def cmd_score_compare(a):
    before, after = load(a.before), load(a.after)
    b = {p["url"]: p for p in before.get("pages", [])}
    f = {p["url"]: p for p in after.get("pages", [])}
    urls = [u for u in b if u in f] + [u for u in f if u not in b]
    written = {}
    if a.applied:
        res = load(a.applied)
        link = {p["post_id"]: p.get("permalink") for p in res.get("posts", [])}
        for r in res.get("results", []):
            if r.get("status") == "changed" and link.get(r.get("post_id")):
                m = re.search(r'\balt\s*=\s*"([^"]*)"', r.get("after") or "")
                w = written.setdefault(link[r["post_id"]], [0, 0])
                w[0 if m and m.group(1).strip() else 1] += 1
        # A gallery or featured image changes only through its Media Library item.
        content_keys = {r.get("key") for r in res.get("results", [])}
        for i in res.get("library", []):
            m = re.match(r"p(\d+)-", i.get("key") or "")
            if i.get("status") == "changed" and i.get("key") not in content_keys and m and link.get(int(m.group(1))):
                w = written.setdefault(link[int(m.group(1))], [0, 0])
                w[0 if (i.get("after") or "").strip() else 1] += 1
    vb, va = before.get("versions", {}), after.get("versions", {})
    none = "n/a"

    def label(u):
        p = urllib.parse.urlsplit(u)
        return p.path or "/"

    def lh(p):
        return (p or {}).get("lighthouse") or {}

    def ax(p):
        return (p or {}).get("axe") or {}

    def score(p):
        v = lh(p).get("score")
        return none if v is None else str(v)

    def check(p):
        au = lh(p).get("image_audits", {}).get("image-alt")
        if not au:
            return none
        return {1: "pass", 0: "fail"}.get(au.get("score"), "not applicable")

    def axfail(p):
        rules = ax(p).get("rules")
        return none if rules is None else str(sum(r.get("fail", 0) for r in rules.values()))

    def withtext(p):
        im = ax(p).get("images")
        return none if im is None else "%d of %d" % (im["with_text"], im["total"])

    def arrow(x, y):
        return x if x == y else "%s → %s" % (x, y)

    def delta(pb, pa):
        x, y = lh(pb).get("score"), lh(pa).get("score")
        s = arrow(score(pb), score(pa))
        if x is not None and y is not None and x != y:
            s += " (%+d)" % (y - x)
        return s

    def wrote(w):
        w = w or [0, 0]
        return "%d" % w[0] + (" (+%d set empty)" % w[1] if w[1] else "")

    lines = ["# Image accessibility scores: before and after", "",
             "Checkers: axe-core %s and Lighthouse %s in %s. Before: %s. After: %s%s." % (
                 vb.get("axe_core") or none, vb.get("lighthouse") or "not run", vb.get("chrome") or "Chrome",
                 before.get("generated_gmt"), after.get("generated_gmt"),
                 ", read past the page cache" if after.get("nocache") else "")]
    if (vb.get("axe_core"), vb.get("lighthouse")) != (va.get("axe_core"), va.get("lighthouse")):
        lines += ["", "**The two runs used different checker versions** (after: axe-core %s, Lighthouse %s); "
                  "some differences may come from the checkers, not the page." % (va.get("axe_core"), va.get("lighthouse"))]
    lines += ["", "| Page | Lighthouse accessibility score | Lighthouse image alt check | axe: images and image links failing | Images with alt text | Alt text written for the page |",
              "|---|---|---|---|---|---|"]
    tot = {"lb": [], "la": [], "fb": 0, "fa": 0, "wb": 0, "wa": 0, "n": 0, "written": [0, 0], "cb": 0, "ca": 0}
    for u in urls:
        pb, pa = b.get(u), f.get(u)
        lines.append("| %s | %s | %s | %s | %s | %s |" % (
            label(u), delta(pb, pa), arrow(check(pb), check(pa)), arrow(axfail(pb), axfail(pa)),
            arrow(withtext(pb), withtext(pa)), wrote(written.get(u)) if a.applied else none))
        if pb and pa:
            tot["n"] += 1
            if lh(pb).get("score") is not None and lh(pa).get("score") is not None:
                tot["lb"].append(lh(pb)["score"])
                tot["la"].append(lh(pa)["score"])
            tot["cb"] += check(pb) == "fail"
            tot["ca"] += check(pa) == "fail"
            for k, p in (("b", pb), ("a", pa)):
                rules, im = ax(p).get("rules") or {}, ax(p).get("images") or {}
                tot["f" + k] += sum(r.get("fail", 0) for r in rules.values())
                tot["w" + k] += im.get("with_text", 0)
        tot["written"] = [x + y for x, y in zip(tot["written"], written.get(u, [0, 0]))]
    avg = lambda xs: "%.1f" % (sum(xs) / len(xs)) if xs else none
    lines += ["", "**%d pages scored both times.** Average Lighthouse accessibility score %s; pages failing Lighthouse's "
              "image alt check %s; images and image links failing axe %s; images with alt text %s%s." % (
                  tot["n"], arrow(avg(tot["lb"]), avg(tot["la"])), arrow(str(tot["cb"]), str(tot["ca"])),
                  arrow(str(tot["fb"]), str(tot["fa"])), arrow(str(tot["wb"]), str(tot["wa"])),
                  ("; alt text written for %d images on these pages%s" % (tot["written"][0],
                   ", and %d set to an empty alt" % tot["written"][1] if tot["written"][1] else "")) if a.applied else "")]
    lines += ["", "## What these numbers measure", "",
              "- Both checkers test that each image has a text alternative, not that it is accurate. An empty `alt=\"\"` "
              "(the decorative marker) passes, and so does a file name. An image that had empty alt and now has a "
              "description scores the same before and after; the last two columns show that work.",
              "- Images with alt text counts every image the visitor receives, including galleries and featured "
              "images that take their alt from the Media Library. Alt text written for the page counts each decided "
              "image once, whether the alt went into the page or into its Media Library item (galleries, featured "
              "images); \"set empty\" counts images given `alt=\"\"` on purpose.",
              "- Lighthouse's score covers all of a page's automated accessibility checks, weighted, each one pass or "
              "fail for the whole page. One image without alt fails the image check for the page. Failures that are "
              "not about images (below) keep a page under 100 whatever its alt text.",
              "- axe counts each element: its image rules check `<img>`, image buttons, `role=\"img\"`, SVG, image-map "
              "areas and objects, and flag alt text that repeats the text beside it. Links whose only content is an "
              "image with empty or missing alt have no name at all; axe's link-name rule finds them, and they are "
              "counted here (`image-link-name`). Lighthouse counts them under its link-name check."]
    other = [(u, lh(f.get(u)).get("other_failing", [])) for u in urls if lh(f.get(u)).get("other_failing")]
    if other:
        lines += ["", "## Other Lighthouse failures, after", "",
                  "Checks other than the image checks that still fail. Where a failing element is a link holding an "
                  "image, alt text can fix it; the rest needs a change to the page or the theme.", "",
                  "| Page | Failing check (weight) | Elements | Of which image links (axe) |", "|---|---|---|---|"]
        for u, items in other:
            img_links = ((ax(f.get(u)).get("rules") or {}).get("image-link-name") or {}).get("fail")
            for i in items:
                lines.append("| %s | %s (%s) | %s | %s |" % (label(u), i["id"], i["weight"], i.get("elements", none),
                                                          img_links if i["id"] == "link-name" and img_links is not None else none))
    left = [(u, ax(f.get(u)).get("failing", [])) for u in urls if ax(f.get(u)).get("failing")]
    if left:
        lines += ["", "## Images and image links still failing axe, after", "", "| Page | Rule | Element |", "|---|---|---|"]
        for u, items in left:
            for i in items:
                lines.append("| %s | %s | `%s` |" % (label(u), i["rule"], i["html"].replace("|", "\\|").replace("`", "'")[:160]))
    for p in list(b.values()) + list(f.values()):
        st = ax(p).get("status")
        if st and st >= 400 and not p.get("axe_error"):
            p["axe_error"] = "HTTP %s: the checkers scored an error page, not this page" % st
        fin = ax(p).get("final_url")
        if fin and urllib.parse.urlsplit(fin).hostname != urllib.parse.urlsplit(p["url"]).hostname and not p.get("axe_error"):
            p["axe_error"] = "redirected to %s (a sign-in page?): the checkers scored that page, not this one" % urllib.parse.urlsplit(fin).hostname
    errs = [(u, p) for u in urls for p in (b.get(u), f.get(u)) if p and (p.get("axe_error") or p.get("lighthouse_error"))]
    if errs:
        lines += ["", "## Pages that could not be scored", ""]
        for u, p in errs:
            lines.append("- %s: %s" % (label(u), p.get("axe_error") or p.get("lighthouse_error")))
    with open(a.out, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    print("score report: %s" % a.out)
    print(next(line for line in lines if line.startswith("**")))


# ---------------------------------------------------------------- command line

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    net = argparse.ArgumentParser(add_help=False)
    net.add_argument("--delay", type=float, default=1.0, help="seconds between requests to one host (1.0 suits a live site; 0 for a local one)")
    net.add_argument("--ignore-robots", action="store_true", help="read what robots.txt asks robots to skip; for the person's own site only")
    net.add_argument("--insecure", action="store_true", help="accept a self-signed certificate (local sites)")
    net.add_argument("--connect-to", action="append", metavar="HOST:PORT:ADDR:PORT",
                     help="reach HOST:PORT at ADDR:PORT, keeping the host name (local sites); repeatable")

    s = sub.add_parser("check", parents=[net], help="does the site load, and how will its images be listed")
    s.add_argument("site")
    for name in ("inventory", "rest-inventory"):
        s = sub.add_parser(name, parents=[net], help="list the images with missing, empty or weak alt text")
        s.add_argument("site")
        s.add_argument("-o", "--out", help="a folder for this run's files, or a .json file for the inventory "
                       "(default: Documents/site-optimization/alt-text/<site>-<date>/)")
        s.add_argument("--mode", choices=("fill", "review", "all"), default="fill")
        s.add_argument("--source", choices=("auto", "rest", "pages"), default="rest" if name == "rest-inventory" else "auto",
                       help="rest: the public WordPress REST API; pages: the pages as a visitor gets them; auto: REST if the site has it")
        s.add_argument("--types", default="pages,posts", help="REST post types to read")
        s.add_argument("--urls", help="only these pages, comma-separated, plus the images their rendered pages deliver")
        s.add_argument("--urls-from", help="a file of page addresses, one per line (a column exported from a checker, say)")
        s.add_argument("--pages", help="the same as --urls-from")
        s.add_argument("--max-pages", type=int, default=150, help="most pages to read when following links")
    s = sub.add_parser("summary")
    s.add_argument("inv")
    s.add_argument("--top", type=int, default=10)
    s = sub.add_parser("count", help="images with no alt, empty alt and file-name alt, once or before and after")
    s.add_argument("inv")
    s.add_argument("after", nargs="?")
    s.add_argument("--decisions", help="decisions.json from fix-list, to say how many empty alts were decided as decoration")
    s = sub.add_parser("page", parents=[net])
    s.add_argument("url")
    s.add_argument("-o", "--out")
    s.add_argument("--inv", help="an inventory JSON: show which record each image belongs to (by item, else by file name)")
    s = sub.add_parser("fetch-images", parents=[net])
    s.add_argument("inv")
    s.add_argument("--dir", help="where to save them (default: images/ beside the inventory)")
    s.add_argument("--keys")
    s.add_argument("--max", type=int, default=1024, help="prefer the largest copy no longer than this many pixels")
    s.add_argument("--min", type=int, default=400, help="a copy shorter than this is a thumbnail: try a larger one first")
    s.add_argument("--max-bytes", type=int, default=MAX_IMAGE_BYTES, help="skip a copy larger than this many bytes")
    s.add_argument("--tries", type=int, default=3, help="most copies to request for one image")
    s.add_argument("--as-placed", action="store_true", help="fetch only the copy the page uses")
    s = sub.add_parser("read-through", parents=[net])
    s.add_argument("inv")
    s.add_argument("proposals")
    s.add_argument("-o", "--out", help="default: read-through.md beside the inventory")
    s.add_argument("--pages", help="only these page addresses, comma-separated")
    s.add_argument("--html", action="append", metavar="URL=FILE", help="read this page from a saved file instead of the site; repeatable")
    s = sub.add_parser("sheet")
    s.add_argument("inv")
    s.add_argument("proposals")
    s.add_argument("-o", "--out", help="default: alt-review.html beside the inventory")
    s.add_argument("--images", help="the fetch-images folder (default: images/ beside the inventory, when it exists)")
    s.add_argument("--open", action="store_true", help="open the page in the default browser")
    s = sub.add_parser("fix-list", help="what to change and where to click, as a web page and a workbook")
    s.add_argument("inv")
    s.add_argument("decisions")
    s.add_argument("--out", help="folder for the files (default: beside the inventory)")
    s.add_argument("--draft", action="store_true", help="also list undecided proposals, each marked as a recommendation not yet approved")
    s.add_argument("--open", action="store_true", help="open the page in the default browser")
    s = sub.add_parser("parse")
    s.add_argument("raw")
    s.add_argument("-o", "--out")
    s = sub.add_parser("build-apply")
    s.add_argument("inv")
    s.add_argument("decisions")
    s.add_argument("-o", "--out", default="apply-run.php")
    s = sub.add_parser("report")
    s.add_argument("apply_out")
    s.add_argument("--dir", required=True)
    s = sub.add_parser("build-restore")
    s.add_argument("apply_result")
    s.add_argument("-o", "--out", default="restore-run.php")
    s = sub.add_parser("score-compare")
    s.add_argument("before")
    s.add_argument("after")
    s.add_argument("--applied", help="apply-result JSON from `report`, to show how many alts were written per page")
    s.add_argument("-o", "--out", default="score-report.md")
    a = ap.parse_args()
    set_network(a)
    {"check": cmd_check, "inventory": cmd_inventory, "rest-inventory": cmd_inventory, "summary": cmd_summary, "count": cmd_count,
     "page": cmd_page, "fetch-images": cmd_fetch_images, "read-through": cmd_read_through, "sheet": cmd_sheet,
     "fix-list": cmd_fix_list, "parse": cmd_parse, "build-apply": cmd_build_apply, "report": cmd_report,
     "build-restore": cmd_build_restore, "score-compare": cmd_score_compare}[a.cmd](a)


if __name__ == "__main__":
    main()
