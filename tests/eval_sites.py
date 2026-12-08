"""The small local websites the eval cases point at, each on a fixed port of 127.0.0.1.

Eval prompts are plain text with no placeholders, so every site has an address that does not
change: 18081 is the test site the checkup tests use, 18082 a site with known broken links,
18083 a heavy page and a plain one for the speed check, and 18084 the Department of Marine
Biology site in tests/alt_eval_site.py for the alt-text cases.

    with eval_sites.serve_all(tmp) as bases:
        ...
"""
import contextlib
import functools
import http.server
import os
import struct
import threading
import zlib

import alt_eval_site
import fixture_site

PORTS = {"checkup": 18081, "links": 18082, "speed": 18083, "alt": alt_eval_site.PORT}

# --- broken links ---------------------------------------------------------------------------

LINK_SHELL = """<!doctype html><html lang="en"><head><meta charset="utf-8"><title>%(title)s</title></head><body>
<header><nav><ul class="menu">
<li class="menu-item"><a href="/">Home</a></li>
<li class="menu-item"><a href="/about/">About</a></li>
<li class="menu-item"><a href="/news/">News</a></li>
<li class="menu-item"><a href="/events/">Events</a></li>
</ul></nav></header>
<main><article><h1>%(title)s</h1><div class="entry-content">%(body)s</div></article></main>
<footer class="site-footer"><p>Theme by a design studio. <a href="/theme-credits/">Site credits</a></p></footer>
</body></html>"""

LINK_PAGES = {
    "": ("Home", '<p>Welcome. Read <a href="/about/">about us</a> or find someone in the '
                 '<a href="/staff-directory/">staff directory</a>.</p>'),
    "about/": ("About", '<p>We work with <a href="/partner/">our partner lab</a>. Read the '
                        '<a href="/reports/2019.pdf">2019 annual report</a>.</p>'),
    "news/": ("News", '<p><img src="/media/old-banner.jpg" alt="Spring open house" width="600" height="200"></p>'
                      '<p>Back to the <a href="/">home page</a>.</p>'),
}


class _Links(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _partner(self):
        if self.path.startswith("/partner/"):
            self.send_response(503)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return True
        return False

    def do_GET(self):
        if not self._partner():
            super().do_GET()

    def do_HEAD(self):
        if not self._partner():
            super().do_HEAD()


def build_links(root):
    for path, (title, body) in LINK_PAGES.items():
        d = os.path.join(root, path)
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "index.html"), "w", encoding="utf-8") as fh:
            fh.write(LINK_SHELL % {"title": title, "body": body})
    return root


# --- page speed -----------------------------------------------------------------------------

def _png(path, width, height, seed):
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


SPEED_SHELL = ("<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\"><meta name=\"viewport\" "
               "content=\"width=device-width, initial-scale=1\"><title>%s</title></head><body><header><nav>"
               "<ul class=\"menu\"><li class=\"menu-item\"><a href=\"/\">Home</a></li><li class=\"menu-item\">"
               "<a href=\"/plain/\">Visiting</a></li></ul></nav></header><main><article><div class=\"entry-content\">%s"
               "</div></article></main></body></html>")
HEAVY = ("<h1>Welcome to the department</h1>"
         "<p><img src=\"/hero.png\" loading=\"lazy\" alt=\"Students on the lawn\" style=\"width:100%\"></p>"
         "<p>Some text about the department.</p>"
         "<p><img src=\"/wide.png\" width=\"160\" height=\"60\" alt=\"The department's building\"></p>"
         "<script>setTimeout(function(){var d=document.createElement('div');d.style.height='320px';"
         "d.textContent='Registration for the spring term is open';"
         "document.querySelector('.entry-content').prepend(d)},900)</script>")
PLAIN = "<h1>Visiting</h1><p>Office hours are Monday to Friday, 9 to 5.</p>"


def build_speed(root):
    os.makedirs(os.path.join(root, "plain"), exist_ok=True)
    with open(os.path.join(root, "index.html"), "w", encoding="utf-8") as fh:
        fh.write(SPEED_SHELL % ("Home", HEAVY))
    with open(os.path.join(root, "plain", "index.html"), "w", encoding="utf-8") as fh:
        fh.write(SPEED_SHELL % ("Visiting", PLAIN))
    _png(os.path.join(root, "hero.png"), 500, 380, 7)     # about 570 KB, shown full width
    _png(os.path.join(root, "wide.png"), 1200, 120, 11)   # about 430 KB, shown 160 pixels wide
    return root


# --- serving --------------------------------------------------------------------------------

@contextlib.contextmanager
def serve_all(tmp):
    """Build and serve the four sites; yields {name: base URL}. Fails if a port is taken."""
    roots = {"checkup": fixture_site.build(os.path.join(tmp, "checkup")),
             "links": build_links(os.path.join(tmp, "links")),
             "speed": build_speed(os.path.join(tmp, "speed"))}
    handlers = {"checkup": fixture_site._Quiet, "links": _Links, "speed": fixture_site._Quiet}
    servers, bases = [], {}
    try:
        for name, root in roots.items():
            httpd = http.server.ThreadingHTTPServer(("127.0.0.1", PORTS[name]),
                                                    functools.partial(handlers[name], directory=root))
            threading.Thread(target=httpd.serve_forever, daemon=True).start()
            servers.append(httpd)
            bases[name] = "http://127.0.0.1:%d/" % PORTS[name]
        with alt_eval_site.serve() as (bases["alt"], _log):
            yield bases
    finally:
        for httpd in servers:
            httpd.shutdown()
            httpd.server_close()
