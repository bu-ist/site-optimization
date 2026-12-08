"""A small WordPress-like site for the alt-text tests, served on 127.0.0.1.

It has what the alt-text skill has to cope with: images with no alt, empty alt and a file name
as alt; one image in several sizes; an image that is the only thing in a link; a theme logo
and a footer badge on every page; a tracking pixel; a page robots.txt closes; a link to a
calendar, which following links leaves out; and an image file too large to fetch. A stand-in for the WordPress REST API answers /wp-json/wp/v2/pages,
posts and media, and can be switched off to stand for a site without one.

    with alt_fixture.serve() as (base, requests):
        ...

`requests` is the list of paths asked for, query string included. Nothing leaves this computer:
/go/meta.png redirects to 169.254.169.254, which the alt-text scripts refuse without connecting.
"""
import contextlib
import http.server
import json
import random
import re
import struct
import threading
import urllib.parse
import zlib

SITE_NAME = "Department of Marine Biology"
UP = "/wp-content/uploads/"
THEME = "/wp-content/themes/shoreline/"

_png_cache = {}


def png(width, height, noise=False):
    """A valid grayscale PNG of this size. With noise it does not compress, so its file is large."""
    key = (width, height, noise)
    if key not in _png_cache:
        rng = random.Random(width * 100003 + height)
        row = (lambda: bytes(rng.getrandbits(8) for _ in range(width))) if noise else (lambda: b"\x80" * width)
        raw = b"".join(b"\x00" + row() for _ in range(height))

        def chunk(kind, data):
            return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
        _png_cache[key] = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0))
                           + chunk(b"IDAT", zlib.compress(raw, 1 if noise else 9)) + chunk(b"IEND", b""))
    return _png_cache[key]


GIF_PIXEL = b"GIF89a\x01\x00\x01\x00\x80\x00\x00\x00\x00\x00\xff\xff\xff!\xf9\x04\x01\x00\x00\x00\x00,\x00\x00\x00\x00\x01\x00\x01\x00\x00\x02\x02D\x01\x00;"

# Media Library items: id -> (file stem, original width, height, library alt, sizes on disk).
MEDIA = {
    11: ("reef", 2400, 1600, "", {"medium": (300, 200), "large": (1024, 683)}),
    12: ("staff", 1200, 1200, "", {"thumbnail": (150, 150), "large": (1024, 1024)}),
    13: ("boat", 800, 600, "Research boat at the dock", {}),
    14: ("IMG_2041", 1600, 1200, "", {"medium": (300, 225)}),
    15: ("flyer", 1600, 2000, "", {"thumbnail": (150, 150), "large": (819, 1024)}),
    17: ("dana", 900, 900, "", {"thumbnail": (150, 150), "medium": (300, 300)}),
}
# Files outside the Media Library, by path: (width, height, noise).
OTHER = {
    THEME + "logo.png": (240, 60, False),
    THEME + "badge.png": (120, 120, False),
    UP + "scan.png": (360, 360, True),  # about 130 KB that does not compress: over a small byte limit
}


def _files():
    out = dict(OTHER)
    for stem, w, h, _alt, sizes in MEDIA.values():
        out["%s%s.png" % (UP, stem)] = (w, h, False)
        for sw, sh in sizes.values():
            out["%s%s-%dx%d.png" % (UP, stem, sw, sh)] = (sw, sh, False)
    return out


def content(alts=None):
    """Each page's own content (what WordPress stores and the REST API returns), by path.
    `alts` replaces an image's alt by file stem, to stand for the site after an editor's changes:
    a string sets it, None leaves the tag as it was."""
    alts = alts or {}

    def alt(stem, original):
        """The alt attribute for this image: ' alt="..."', or '' for none at all."""
        value = alts.get(stem, original)
        return "" if value is None else ' alt="%s"' % value.replace('"', "&quot;")

    return {
        "/": (2, "Home", """
<h1>Welcome</h1>
<figure class="wp-block-image"><img class="wp-image-11" src="{up}reef-300x200.png" srcset="{up}reef-300x200.png 300w, {up}reef-1024x683.png 1024w, {up}reef.png 2400w" width="300" height="200"{reef}><figcaption>Our study site.</figcaption></figure>
<p>Meet the people behind the work.</p>
<p><a href="/people/"><img class="wp-image-12" src="{up}staff-150x150.png" width="150" height="150"{staff}></a></p>
<p>We go out most weeks.</p>
<img class="wp-image-13" src="{up}boat.png"{boat}>
<p>See <a href="/outreach/">outreach</a>, the <a href="/calendar/">calendar</a> and the <a href="/private/">staff area</a>.</p>
""".format(up=UP, reef=alt("reef", None), staff=alt("staff", ""), boat=alt("boat", "Research boat at the dock"))),
        "/people/": (3, "People", """
<h1>People</h1>
<h2>Faculty</h2>
<img class="wp-image-14" src="{up}IMG_2041-300x225.png"{img}>
<p>The lab in spring.</p>
<h2>Staff</h2>
<p><img src="{up}dana-150x150.png"{dana}> Dana Okafor, Director</p>
""".format(up=UP, img=alt("IMG_2041", "IMG_2041"), dana=alt("dana", None))),
        "/outreach/": (4, "Outreach", """
<h1>Outreach</h1>
<p>Come to the spring lecture.</p>
<img class="wp-image-15" src="{up}flyer-150x150.png"{flyer}>
<p>Field notes from last year.</p>
<img src="{up}scan.png"{scan}>
""".format(up=UP, flyer=alt("flyer", None), scan=alt("scan", None))),
    }


def page_html(path, title, post_id, body, alts=None):
    alts = alts or {}
    logo = alts.get("logo", "logo.png")
    badge = alts.get("badge")
    return """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>{title} | {site}</title>
<link rel="stylesheet" href="/wp-includes/css/dist/block-library/style.min.css"></head>
<body class="page page-id-{post_id}">
<header><a href="/"><img src="{theme}logo.png" alt="{logo}"></a>
<nav><a href="/">Home</a> <a href="/people/">People</a> <a href="/outreach/">Outreach</a></nav></header>
<main><article><div class="entry-content">{body}</div></article></main>
<footer><img src="{theme}badge.png"{badge}> <img src="/pixel.gif" width="1" height="1"></footer>
</body></html>""".format(title=title, site=SITE_NAME, post_id=post_id, theme=THEME, body=body, logo=logo,
                         badge="" if badge is None else ' alt="%s"' % badge)


def media_item(base, mid):
    stem, w, h, alt, sizes = MEDIA[mid]
    return {"id": mid, "alt_text": alt, "media_type": "image", "slug": stem.lower(), "title": {"rendered": stem},
            "source_url": "%s%s%s.png" % (base, UP, stem),
            "media_details": {"width": w, "height": h, "sizes": {
                name: {"source_url": "%s%s%s-%dx%d.png" % (base, UP, stem, sw, sh), "width": sw, "height": sh}
                for name, (sw, sh) in sizes.items()}}}


def make_handler(rest, alts, log):
    files, pages = _files(), content(alts)

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, status, kind, body, extra=()):
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            for k, v in extra:
                self.send_header(k, v)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def do_HEAD(self):
            self.do_GET()

        def do_GET(self):
            log.append(self.path)
            u = urllib.parse.urlsplit(self.path)
            q = urllib.parse.parse_qs(u.query)
            base = "http://%s" % self.headers.get("Host")
            path = urllib.parse.unquote(u.path)
            if path == "/robots.txt":
                return self.reply(200, "text/plain", b"User-agent: *\nDisallow: /private/\n")
            if path.startswith("/wp-json/"):
                if not rest:
                    return self.reply(404, "application/json", b'{"code":"rest_no_route"}')
                return self.rest(path, q, base)
            if path in pages:
                post_id, title, body = pages[path]
                return self.reply(200, "text/html; charset=utf-8", page_html(path, title, post_id, body, alts).encode("utf-8"))
            if path == "/private/":
                return self.reply(200, "text/html; charset=utf-8", page_html(path, "Staff area", 9, "<h1>Staff area</h1>").encode("utf-8"))
            if path == "/pixel.gif":
                return self.reply(200, "image/gif", GIF_PIXEL)
            # A sign-in page served under an image's name, with and without an image type; a
            # redirect to the cloud metadata address; a page that redirects to another host.
            if path in ("/fake.png", "/fake-html.png"):
                kind = "image/png" if path == "/fake.png" else "text/html; charset=utf-8"
                return self.reply(200, kind, b"<!doctype html><title>Sign in</title><form></form>")
            if path == "/go/meta.png":
                return self.reply(302, "text/html", b"", [("Location", "http://169.254.169.254/latest/meta-data/")])
            if path == "/go/away/":
                return self.reply(302, "text/html", b"", [("Location", base.replace("127.0.0.1", "localhost") + "/people/")])
            if path in files:
                return self.reply(200, "image/png", png(*files[path]))
            return self.reply(404, "text/html", b"<h1>Not found</h1>")

        def rest(self, path, q, base):
            kind = path.rstrip("/").rsplit("/", 1)[-1]
            if kind == "pages":
                items = [{"id": pid, "link": base + p, "slug": p.strip("/").rsplit("/", 1)[-1], "title": {"rendered": title},
                          "content": {"rendered": body}} for p, (pid, title, body) in pages.items()]
                if "slug" in q:
                    items = [i for i in items if i["slug"] == q["slug"][0]]
            elif kind == "posts":
                items = []
            elif kind == "media":
                items = [media_item(base, mid) for mid in sorted(MEDIA)]
                if "include" in q:
                    want = {int(x) for x in q["include"][0].split(",") if x.isdigit()}
                    items = [i for i in items if i["id"] in want]
                if "slug" in q:
                    items = [i for i in items if i["slug"] == q["slug"][0]]
                if "search" in q:
                    items = [i for i in items if q["search"][0].lower() in i["slug"]]
            else:
                return self.reply(404, "application/json", b'{"code":"rest_no_route"}')
            if int((q.get("page") or ["1"])[0]) > 1:
                return self.reply(400, "application/json", b'{"code":"rest_post_invalid_page_number"}')
            for i in items:
                i.pop("slug", None)
            return self.reply(200, "application/json", json.dumps(items).encode("utf-8"), [("X-WP-TotalPages", "1")])

    return Handler


@contextlib.contextmanager
def serve(rest=True, alts=None):
    """Serve the site on a free port; yields (base URL without a trailing slash, requests seen)."""
    log = []
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), make_handler(rest, alts, log))
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        yield "http://127.0.0.1:%d" % httpd.server_address[1], log
    finally:
        httpd.shutdown()
        httpd.server_close()


def image_requests(log):
    """The image files asked for, without the folder."""
    return [re.sub(r"^.*/", "", p) for p in log if p.endswith(".png")]
