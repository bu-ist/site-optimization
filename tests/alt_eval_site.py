"""The Department of Marine Biology site the alt-text eval cases point at, on 127.0.0.1:18084/marine/.

It is a WordPress site as a visitor and the public REST API see it, with images whose content
can be read when the images are looked at: a lecture flyer, a chart, a book cover, an Apply
button, a divider, the theme's logo, ten staff photos in links that hold each person's name,
and four outreach and research pages with existing alt text of varying quality, one of them
with placeholder images left inside an HTML comment.

The images are drawings, rendered once from the SVG below with headless Chrome and kept in
tests/fixtures/alt-eval/. Render them again after changing a drawing:

    python3 tests/alt_eval_site.py render
"""
import contextlib
import html
import http.server
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
IMAGES = os.path.join(HERE, "fixtures", "alt-eval")
PORT = 18084
SITE = "/marine"
UP = SITE + "/wp-content/uploads/2026/09/"
THEME = SITE + "/wp-content/themes/shoreline/"
NAME = "Department of Marine Biology"

# --- drawings -------------------------------------------------------------------------------

FONT = "font-family='Helvetica, Arial, sans-serif'"


def _person(shirt, skin, hair, bg, full=False):
    if full:
        return ("<svg xmlns='http://www.w3.org/2000/svg' width='600' height='400'>"
                "<rect width='600' height='400' fill='#9fd3e6'/><rect y='250' width='600' height='150' fill='#3b6e8f'/>"
                "<path d='M0 330 Q150 290 300 330 T600 320 V400 H0Z' fill='#6b5a4a'/>"
                "<ellipse cx='420' cy='345' rx='70' ry='14' fill='#2f5f7a'/>"
                "<circle cx='300' cy='120' r='26' fill='%s'/><path d='M274 112 Q300 80 326 112' fill='%s'/>"
                "<rect x='275' y='148' width='50' height='90' rx='12' fill='%s'/>"
                "<rect x='280' y='236' width='16' height='80' fill='#334'/><rect x='304' y='236' width='16' height='80' fill='#334'/>"
                "<rect x='240' y='160' width='36' height='12' rx='6' fill='%s' transform='rotate(25 258 166)'/>"
                "<rect x='322' y='160' width='60' height='12' rx='6' fill='%s' transform='rotate(-30 352 166)'/>"
                "<rect x='372' y='120' width='6' height='60' fill='#ddd'/><circle cx='375' cy='118' r='12' fill='none' stroke='#ddd' stroke-width='4'/>"
                "</svg>") % (skin, hair, shirt, shirt, shirt)
    return ("<svg xmlns='http://www.w3.org/2000/svg' width='400' height='400'><rect width='400' height='400' fill='%s'/>"
            "<path d='M70 400 Q70 280 200 270 Q330 280 330 400Z' fill='%s'/>"
            "<rect x='178' y='225' width='44' height='55' fill='%s'/>"
            "<ellipse cx='200' cy='170' rx='72' ry='86' fill='%s'/>"
            "<path d='M128 160 Q130 70 200 72 Q272 70 272 160 Q250 110 200 112 Q150 110 128 160Z' fill='%s'/>"
            "<circle cx='175' cy='170' r='7' fill='#222'/><circle cx='225' cy='170' r='7' fill='#222'/>"
            "<path d='M175 215 Q200 232 225 215' stroke='#7a3b2e' stroke-width='5' fill='none'/></svg>"
            ) % (bg, shirt, skin, skin, hair)


STAFF = [  # file stem, name, role, drawing
    ("okafor-portrait", "Dana Okafor", "Director", _person("#1f4e79", "#8d5524", "#1b1b1b", "#d9e6f2")),
    ("bell", "Marcus Bell", "Lab manager", _person("#6b8e23", "#f1c27d", "#4b2e1a", "#eef0e5")),
    ("alvarez-2024", "Sofia Alvarez", "Postdoctoral fellow", _person("#8b1e3f", "#e0ac69", "#2b1b10", "#f4e3e8")),
    ("kw-headshot", "Kenji Watanabe", "Research scientist", _person("#333f48", "#f1c27d", "#111111", "#e5e8ea")),
    ("DSC_0193", "Amara Nwosu", "Graduate student", _person("#c77d0e", "#5c3a1e", "#0d0d0d", "#fbeedd")),
    ("fitzgerald", "Liam Fitzgerald", "Boat captain", _person("#264653", "#ffdbac", "#b5651d", "#e9f5f2")),
    ("staff-07", "Hana Kim", "Department administrator", _person("#6a4c93", "#f1c27d", "#1a1a1a", "#efe9f6")),
    ("haddad-field", "Omar Haddad", "Field technician", _person("#e76f51", "#c68642", "#2a1a10", "", full=True)),
    ("IMG_0398", "Grace Lindqvist", "Graduate student", _person("#2a9d8f", "#ffe0bd", "#d4a017", "#e6f4f1")),
    ("IMG_0447", "Priya Raman", "Graduate student", _person("#9c6644", "#a0522d", "#140c06", "#f3ebe4")),
]

DRAWINGS = {
    "IMG_2041": ("<svg xmlns='http://www.w3.org/2000/svg' width='800' height='1000'><rect width='800' height='1000' fill='#0b3c5d'/>"
                 "<path d='M0 760 Q200 700 400 760 T800 760 V1000 H0Z' fill='#328cc1'/>"
                 "<text x='400' y='150' text-anchor='middle' %s font-size='40' fill='#d9b310'>FALL LECTURE</text>"
                 "<text x='400' y='290' text-anchor='middle' %s font-size='84' font-weight='bold' fill='#fff'>Reading the</text>"
                 "<text x='400' y='390' text-anchor='middle' %s font-size='84' font-weight='bold' fill='#fff'>Shoreline</text>"
                 "<text x='400' y='500' text-anchor='middle' %s font-size='44' fill='#fff'>with Dr. Lena Park</text>"
                 "<text x='400' y='600' text-anchor='middle' %s font-size='48' fill='#d9b310'>October 8, 6 p.m.</text>"
                 "<text x='400' y='670' text-anchor='middle' %s font-size='40' fill='#fff'>Room 210, Shore Hall</text>"
                 "</svg>") % ((FONT,) * 6),
    "sightings-chart": ("<svg xmlns='http://www.w3.org/2000/svg' width='800' height='500'><rect width='800' height='500' fill='#fff'/>"
                        "<text x='400' y='45' text-anchor='middle' %s font-size='30' font-weight='bold'>Harbor seal sightings per year</text>"
                        "<line x1='100' y1='430' x2='740' y2='430' stroke='#333' stroke-width='2'/>"
                        "<line x1='100' y1='90' x2='100' y2='430' stroke='#333' stroke-width='2'/>"
                        + "".join("<rect x='%d' y='%d' width='100' height='%d' fill='#2a6f97'/>"
                                  "<text x='%d' y='%d' text-anchor='middle' %s font-size='24'>%d</text>"
                                  "<text x='%d' y='465' text-anchor='middle' %s font-size='24'>%d</text>"
                                  % (140 + i * 150, 430 - v // 2, v // 2, 190 + i * 150, 420 - v // 2, FONT, v,
                                     190 + i * 150, FONT, y)
                                  for i, (y, v) in enumerate([(2022, 410), (2023, 470), (2024, 540), (2025, 610)]))
                        + "</svg>") % FONT,
    "quiet-shore-cover": ("<svg xmlns='http://www.w3.org/2000/svg' width='400' height='600'><rect width='400' height='600' fill='#e9d8a6'/>"
                          "<path d='M0 380 Q100 340 200 380 T400 380 V600 H0Z' fill='#94d2bd'/>"
                          "<circle cx='300' cy='170' r='50' fill='#ee9b00'/>"
                          "<text x='200' y='110' text-anchor='middle' %s font-size='46' font-weight='bold' fill='#001219'>The Quiet</text>"
                          "<text x='200' y='165' text-anchor='middle' %s font-size='46' font-weight='bold' fill='#001219'>Shore</text>"
                          "<text x='200' y='540' text-anchor='middle' %s font-size='30' fill='#001219'>Dana Okafor</text>"
                          "</svg>") % ((FONT,) * 3),
    "apply-button": ("<svg xmlns='http://www.w3.org/2000/svg' width='300' height='90'><rect width='300' height='90' rx='45' fill='#c1121f'/>"
                     "<text x='150' y='58' text-anchor='middle' %s font-size='34' font-weight='bold' fill='#fff'>Apply now &#8594;</text>"
                     "</svg>") % FONT,
    "wave-divider": ("<svg xmlns='http://www.w3.org/2000/svg' width='800' height='40'><rect width='800' height='40' fill='#fff'/>"
                     "<path d='M0 20 Q50 0 100 20 T200 20 T300 20 T400 20 T500 20 T600 20 T700 20 T800 20' "
                     "stroke='#5fa8d3' stroke-width='4' fill='none'/></svg>"),
    "logo": ("<svg xmlns='http://www.w3.org/2000/svg' width='480' height='120'><rect width='480' height='120' fill='#fff'/>"
             "<circle cx='60' cy='60' r='44' fill='#1b4965'/><path d='M24 66 Q42 46 60 66 T96 66' stroke='#fff' stroke-width='6' fill='none'/>"
             "<text x='120' y='55' %s font-size='30' font-weight='bold' fill='#1b4965'>Department of</text>"
             "<text x='120' y='92' %s font-size='30' font-weight='bold' fill='#1b4965'>Marine Biology</text></svg>") % (FONT, FONT),
    "touch-tank": ("<svg xmlns='http://www.w3.org/2000/svg' width='800' height='500'><rect width='800' height='500' fill='#f7f3e3'/>"
                   "<rect x='120' y='260' width='560' height='160' fill='#48cae4' stroke='#555' stroke-width='6'/>"
                   "<path d='M300 350 l20 -30 l20 30 l-20 30z' fill='#f4a261'/><circle cx='480' cy='360' r='18' fill='#9d4edd'/>"
                   + "".join("<circle cx='%d' cy='200' r='34' fill='%s'/><rect x='%d' y='232' width='50' height='40' fill='%s'/>"
                             % (x, s, x - 25, c) for x, s, c in ((220, '#8d5524', '#e63946'), (400, '#f1c27d', '#2a9d8f'),
                                                                  (580, '#c68642', '#ffb703')))
                   + "</svg>"),
    "kelp-diagram": ("<svg xmlns='http://www.w3.org/2000/svg' width='800' height='500'><rect width='800' height='500' fill='#caf0f8'/>"
                     "<rect y='440' width='800' height='60' fill='#8d6e63'/>"
                     "<path d='M400 440 C380 340 420 240 400 60' stroke='#606c38' stroke-width='10' fill='none'/>"
                     "<ellipse cx='400' cy='60' rx='14' ry='14' fill='#283618'/>"
                     "<path d='M400 300 q-60 -20 -80 -60' stroke='#606c38' stroke-width='8' fill='none'/>"
                     "<text x='440' y='70' %s font-size='26'>float (bulb)</text>"
                     "<text x='300' y='230' %s font-size='26'>blade</text>"
                     "<text x='420' y='300' %s font-size='26'>stipe</text>"
                     "<text x='430' y='430' %s font-size='26'>holdfast</text></svg>") % ((FONT,) * 4),
    "kelp-forest": ("<svg xmlns='http://www.w3.org/2000/svg' width='800' height='500'><rect width='800' height='500' fill='#1d3557'/>"
                    + "".join("<path d='M%d 500 C%d 380 %d 250 %d 40' stroke='#6a994e' stroke-width='14' fill='none'/>"
                              % (x, x - 30, x + 30, x) for x in range(80, 800, 110))
                    + "<ellipse cx='520' cy='300' rx='40' ry='16' fill='#f4a261'/></svg>"),
    "tide-pool-walk": ("<svg xmlns='http://www.w3.org/2000/svg' width='800' height='500'><rect width='800' height='500' fill='#bde0fe'/>"
                       "<path d='M0 300 Q200 260 400 300 T800 290 V500 H0Z' fill='#7f5539'/>"
                       "<ellipse cx='300' cy='380' rx='90' ry='26' fill='#219ebc'/><ellipse cx='560' cy='400' rx='70' ry='20' fill='#219ebc'/>"
                       + "".join("<circle cx='%d' cy='230' r='16' fill='#6d4c41'/><rect x='%d' y='246' width='24' height='50' fill='%s'/>"
                                 % (x, x - 12, c) for x, c in ((200, '#e63946'), (260, '#457b9d'), (330, '#ffb703'), (420, '#2a9d8f')))
                       + "</svg>"),
    "DSC_0221": ("<svg xmlns='http://www.w3.org/2000/svg' width='800' height='500'><rect width='800' height='500' fill='#a2d2ff'/>"
                 "<rect y='320' width='800' height='180' fill='#023e8a'/>"
                 "<path d='M250 320 L550 320 L520 380 L280 380Z' fill='#fff'/><rect x='360' y='260' width='90' height='60' fill='#fff'/>"
                 "<text x='400' y='365' text-anchor='middle' %s font-size='22' fill='#023e8a'>R/V TERN</text></svg>") % FONT,
    "students-lab": ("<svg xmlns='http://www.w3.org/2000/svg' width='800' height='500'><rect width='800' height='500' fill='#edf6f9'/>"
                     "<rect x='60' y='320' width='680' height='30' fill='#83c5be'/>"
                     + "".join("<circle cx='%d' cy='220' r='34' fill='%s'/><rect x='%d' y='254' width='60' height='66' fill='#fff' stroke='#999'/>"
                               % (x, s, x - 30) for x, s in ((250, '#e0ac69'), (550, '#8d5524')))
                     + "<rect x='370' y='280' width='60' height='40' fill='#bde0fe' stroke='#555'/></svg>"),
}
for stem, _name, _role, svg in STAFF:
    DRAWINGS[stem] = svg


def render():
    """Draw every image to tests/fixtures/alt-eval/<stem>.png with headless Chrome."""
    sys.path.insert(0, os.path.join(os.path.dirname(HERE), "lib"))
    from sclib import chrome
    browser = chrome.find_chrome()
    os.makedirs(IMAGES, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        for stem, svg in DRAWINGS.items():
            w = int(svg.split("width='")[1].split("'")[0])
            h = int(svg.split("height='")[1].split("'")[0])
            page = os.path.join(tmp, stem + ".html")
            with open(page, "w", encoding="utf-8") as fh:
                fh.write("<!doctype html><html><body style='margin:0'>%s</body></html>" % svg)
            out = os.path.join(IMAGES, stem + ".png")
            subprocess.run([browser, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--user-data-dir=" + tmp,
                            "--window-size=%d,%d" % (w, h), "--screenshot=" + out, "file://" + page],
                           check=True, capture_output=True, timeout=60)
            print(out)


# --- pages ----------------------------------------------------------------------------------

def _img(stem, alt=None, cls="", w=None, h=None, src=None):
    a = "" if alt is None else ' alt="%s"' % html.escape(alt, quote=True)
    size = ' width="%d" height="%d"' % (w, h) if w else ""
    c = ' class="%s"' % cls if cls else ""
    return '<img%s src="%s"%s%s>' % (c, src or (UP + stem + ".png"), size, a)


STAFF_HTML = "\n".join(
    '<p><a href="%s/people/%s/">%s %s</a>, %s</p>'
    % (SITE, name.lower().replace(" ", "-"), _img(stem, w=150, h=150 if "field" not in stem else 100, cls="wp-image-%d" % (40 + i)),
       name, role)
    for i, (stem, name, role, _svg) in enumerate(STAFF))

PAGES = {  # path below the site: (post id, title, content)
    "/": (2, "Home", """
<h1>Welcome to Marine Biology</h1>
<p>We study the coast from the tide line to the kelp beds.</p>
%s
<p>Come to the fall lecture.</p>
%s
<p>Seal sightings in the harbor keep rising.</p>
%s
%s
<p>Read the director's new book.</p>
%s
<p><a href="%s/apply/">%s</a></p>
""" % (_img("wave-divider", w=800, h=40), _img("IMG_2041", cls="wp-image-31", w=400, h=500),
       _img("sightings-chart", cls="wp-image-32", w=800, h=500), _img("wave-divider", w=800, h=40),
       _img("quiet-shore-cover", alt="", cls="wp-image-33", w=200, h=300), SITE, _img("apply-button", w=300, h=90))),
    "/people/": (3, "People", "<h1>People</h1>\n" + STAFF_HTML),
    "/outreach/ocean-day/": (5, "Ocean Day", """
<h1>Ocean Day</h1>
<p>Every spring we open the touch tanks to local schools.</p>
%s
<!-- Gallery: add photos after the event
<img src="IMAGE-URL" alt="DESCRIBE THE PHOTO">
<img src="IMAGE-URL" alt="DESCRIBE THE PHOTO">
<img src="IMAGE-URL" alt="DESCRIBE THE PHOTO">
<img src="IMAGE-URL" alt="DESCRIBE THE PHOTO">
-->
""" % _img("touch-tank", alt="Three children reach into a touch tank holding a sea star and an urchin", cls="wp-image-51", w=800, h=500)),
    "/research/kelp-forests/": (6, "Kelp forests", """
<h1>Kelp forests</h1>
<p>Giant kelp anchors to rock and grows toward the light. Its parts are labeled below.</p>
%s
<p>Below the canopy, fish shelter among the stipes.</p>
%s
""" % (_img("kelp-diagram", alt="kelp", cls="wp-image-52", w=800, h=500),
       _img("kelp-forest", alt="A coral reef", cls="wp-image-53", w=800, h=500))),
    "/outreach/tide-pool-walks/": (7, "Tide pool walks", """
<h1>Tide pool walks</h1>
<p>Guided walks run at low tide on the first Saturday of each month.</p>
%s
<p>Students from the lab lead each walk.</p>
%s
""" % (_img("tide-pool-walk", alt=("A group of four people walking along a rocky shoreline at low tide on a sunny day, looking down "
                                   "at two tide pools full of water among brown rocks, with the ocean and a light blue sky behind "
                                   "them, during one of the guided tide pool walks the department runs every month"),
            cls="wp-image-54", w=800, h=500),
       _img("students-lab", alt="Image of students image", cls="wp-image-55", w=800, h=500))),
    "/news/field-course-2026/": (8, "Field course 2026", """
<h1>Field course 2026</h1>
<p>Twelve students spent two weeks aboard our research vessel.</p>
%s
<p>They sorted samples in the ship's lab each evening.</p>
%s
""" % (_img("DSC_0221", alt="DSC_0221.JPG", cls="wp-image-56", w=800, h=500),
       _img("students-lab", alt="Two students in lab coats work at a bench with a sample tray", cls="wp-image-57", w=800, h=500))),
    "/apply/": (9, "Apply", "<h1>Apply</h1><p>Applications for the fall field course close March 1.</p>"),
}
MEDIA_IDS = {31: "IMG_2041", 32: "sightings-chart", 33: "quiet-shore-cover", 51: "touch-tank", 52: "kelp-diagram",
             53: "kelp-forest", 54: "tide-pool-walk", 55: "students-lab", 56: "DSC_0221", 57: "students-lab"}
for i, (stem, *_rest) in enumerate(STAFF):
    MEDIA_IDS[40 + i] = stem


def page_html(title, post_id, body):
    return """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>{title} | {site}</title></head>
<body class="page page-id-{pid}">
<header><a href="{root}/">{logo}</a>
<nav><a href="{root}/">Home</a> <a href="{root}/people/">People</a> <a href="{root}/outreach/ocean-day/">Ocean Day</a>
<a href="{root}/research/kelp-forests/">Research</a></nav></header>
<main><article><div class="entry-content">{body}</div></article></main>
<footer><p>{site}</p></footer>
</body></html>""".format(title=html.escape(title), site=NAME, pid=post_id, root=SITE, body=body,
                         logo=_img("logo", alt="logo.png", src=THEME + "logo.png", w=240, h=60))


def make_handler(log):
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

        def do_POST(self):
            log.append(("POST", self.path))
            self.reply(405, "text/plain", b"read only")

        do_PUT = do_DELETE = do_PATCH = do_POST

        def do_GET(self):
            log.append(("GET", self.path))
            u = urllib.parse.urlsplit(self.path)
            q = urllib.parse.parse_qs(u.query)
            path = urllib.parse.unquote(u.path)
            base = "http://%s%s" % (self.headers.get("Host"), SITE)
            if path == "/robots.txt":
                return self.reply(200, "text/plain", b"User-agent: *\nDisallow:\n")
            if not path.startswith(SITE):
                return self.reply(404, "text/html", b"<h1>Not found</h1>")
            rest = path[len(SITE):] or "/"
            if rest.startswith("/wp-json/"):
                return self.rest(rest, q, base)
            if rest in PAGES:
                pid, title, body = PAGES[rest]
                return self.reply(200, "text/html; charset=utf-8", page_html(title, pid, body).encode("utf-8"))
            if path.endswith(".png"):
                f = os.path.join(IMAGES, os.path.basename(path))
                if os.path.isfile(f):
                    with open(f, "rb") as fh:
                        return self.reply(200, "image/png", fh.read())
            return self.reply(404, "text/html", b"<h1>Not found</h1>")

        def rest(self, path, q, base):
            kind = path.rstrip("/").rsplit("/", 1)[-1]
            if kind == "pages":
                items = [{"id": pid, "link": base + p, "slug": p.strip("/").rsplit("/", 1)[-1], "title": {"rendered": t},
                          "content": {"rendered": body}} for p, (pid, t, body) in PAGES.items()]
                if "slug" in q:
                    items = [i for i in items if i["slug"] == q["slug"][0]]
            elif kind == "posts":
                items = []
            elif kind == "media":
                items = [{"id": mid, "alt_text": "", "media_type": "image", "slug": stem.lower(),
                          "title": {"rendered": stem}, "source_url": "%s/wp-content/uploads/2026/09/%s.png" % (base, stem),
                          "media_details": {"width": 800, "height": 500, "sizes": {}}}
                         for mid, stem in sorted(MEDIA_IDS.items())]
                if "include" in q:
                    want = {int(x) for x in q["include"][0].split(",") if x.isdigit()}
                    items = [i for i in items if i["id"] in want]
                if "slug" in q:
                    items = [i for i in items if i["slug"] == q["slug"][0]]
            else:
                return self.reply(404, "application/json", b'{"code":"rest_no_route"}')
            if int((q.get("page") or ["1"])[0]) > 1:
                return self.reply(400, "application/json", b'{"code":"rest_post_invalid_page_number"}')
            for i in items:
                i.pop("slug", None)
            return self.reply(200, "application/json", json.dumps(items).encode("utf-8"), [("X-WP-TotalPages", "1")])

    return Handler


@contextlib.contextmanager
def serve():
    """Serve the site on its fixed port; yields (base URL of the site, list of (method, path))."""
    log = []
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), make_handler(log))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        yield "http://127.0.0.1:%d%s/" % (PORT, SITE), log
    finally:
        httpd.shutdown()
        httpd.server_close()


if __name__ == "__main__":
    if sys.argv[1:] == ["render"]:
        render()
    elif sys.argv[1:] == ["serve"]:
        with serve() as (base, _log):
            print(base, flush=True)
            threading.Event().wait()
    else:
        print(__doc__)
