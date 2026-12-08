"""A small website with known defects, built into a temporary folder and served on 127.0.0.1.

Each page lists what the checkup must report for it: (check, bucket). Anything reported as
"fix" that is not listed is a false positive. /clean/ must produce nothing to fix at all.

Used by tests/test-checkup-live.sh and by tools/measure-accuracy.py.
"""

import base64
import contextlib
import functools
import http.server
import os
import threading
import zlib

OFFLINE_FLAG = "--proxy-server=http://127.0.0.1:9"

PNG = ("data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6"
       "kgAAAABJRU5ErkJggg==")
GIF = base64.b64decode("R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7")

HEAD = """<!DOCTYPE html>
<html lang="en">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>%(title)s | Fixture Department</title>
<link rel="canonical" href="/%(path)s">
<style>
body{margin:0;font:16px/1.5 sans-serif;color:#111;background:#fff}
header,footer,main,aside{padding:12px 20px} a{color:#0b4f9e} nav ul{list-style:none;padding:0;display:flex;flex-wrap:wrap;gap:24px}
nav a{display:inline-block;padding:12px 8px} table{border-collapse:collapse} td,th{border:1px solid #666;padding:4px 8px}
.skip{position:absolute;left:-999px} img{max-width:100%%}
</style></head>
<body class="page page-template-default">
<a class="skip" href="#main">Skip to content</a>
<header role="banner">
  <p><a href="/">Fixture Department</a></p>
  <nav aria-label="Main"><ul class="menu">
    <li class="menu-item"><a href="/">Home</a></li>
    <li class="menu-item"><a href="/about/">About</a></li>
    <li class="menu-item"><a href="/programs/">Programs</a></li>
    <li class="menu-item"><a href="/contact/">Contact</a></li>
    <li class="menu-item"><a href="/clean/">Visiting</a></li>
    <li class="menu-item"><a href="/empty/">Notes</a></li>
    <li class="menu-item"><a href="/old-test-page/">Archive</a></li>
    <li class="menu-item"><a href="/writing/">Writing</a></li>
    <li class="menu-item"><a href="/faq/">Questions</a></li>
    <li class="menu-item"><a href="/private/">Staff only</a></li>
    <li class="menu-item"><a href="https://example.org/social"><img src="%(png)s" width="32" height="32"></a></li>
  </ul></nav>
</header>
<main id="main"><article><h1 class="entry-title">%(title)s</h1><div class="entry-content">
"""

FOOT = """
</div></article></main>
<footer role="contentinfo"><p>Fixture Department, 1 Example Street</p>
<img src="%(png)s" width="60" height="30"></footer>
</body></html>
"""

# (check, bucket) the checkup must report for the page. "fix" = an editor can fix it,
# "check" = a question for a person, "team" = theme or plugin.
SITEWIDE = [("image-alt", "fix"), ("link-name", "fix")]   # the image link in the menu, on every page
TEMPLATE = [("image-alt", "team")]                           # the footer image, on every page

PAGES = {
    "": ("Home", """
  <p>Welcome to the department. Read about <a href="/about/">who we are</a> and
  <a href="/programs/">what we teach</a>.</p>
  <div class="wp-block-carousel carousel"><p>Slide one</p><p>Slide two</p></div>
  <h2>News</h2>
  <p>Applications for next year open in the fall. Some courses are taught with
  <a href="/goes-away/">our partner school</a>. Plan <a href="/clean/?nb=1">your visit</a>.</p>
""", [("motion-carousel", "check")]),

    "about/": ("About", """
  <p><img src="%(png)s" width="200" height="120"></p>
  <p><img src="%(png)s" width="200" height="120" alt="IMG_2041.jpg"></p>
  <p><img class="headshot" src="%(png)s" width="120" height="120" alt=""></p>
  <p>To apply, <a href="/programs/">click here</a>.</p>
  <h4>Our history</h4>
  <p>Founded long ago.</p>
  <h2></h2>
  <p>- First point about the department<br>- Second point about the department<br>- Third point about the department</p>
  <table><tr><td><img src="%(png)s" width="40" height="40" alt="Portrait of Jane Smith"><p>Jane Smith</p></td><td><p>Professor</p><p>Room 101</p></td></tr></table>
  <table><tr><td>Course</td><td>Credits</td><td>Term</td></tr><tr><td>BI 101</td><td>4</td><td>Fall</td></tr><tr><td>BI 102</td><td>4</td><td>Spring</td></tr></table>
  <p><u>Budget and accounts</u></p>
  <p style="color:#999999">This sentence is pale grey on white.</p>
  <p><iframe src="https://www.youtube.com/embed/abc123" width="300" height="170"></iframe></p>
  <p class="MsoNormal">A paragraph pasted from Word.</p>
  <h3>This heading is really a whole paragraph of text that someone set as a heading because they wanted it to be large and bold on the page, which is a common habit, and it goes on for well over thirty words in total here.</h3>
""", [("image-alt", "fix"), ("alt-filename", "fix"), ("alt-empty-informational", "check"), ("link-generic", "fix"),
      ("heading-order", "fix"), ("empty-heading", "fix"), ("fake-list", "fix"), ("table-layout", "fix"),
      ("table-no-headers", "fix"), ("underline-emphasis", "fix"), ("color-contrast", "fix"), ("inline-style", "fix"),
      ("frame-title", "fix"), ("media-captions", "check"), ("pasted-word", "fix"), ("heading-text-block", "fix")]),

    "programs/": ("Programs", """
  <p>Our new course list is coming soon.</p>
  <h2>Dates</h2>
  <blockquote><h3>Important dates</h3><p>Classes begin in September.</p></blockquote>
  <div role="button" aria-label="Schedule">Schedule</div>
  <table style="width:900px"><tr><th scope="col">Fee</th><th scope="col">Amount</th></tr><tr><td>Lab</td><td>100</td></tr></table>
  <p><img src="/media/spinner.gif" width="120" height="120" alt="Students walking across the quad"></p>
  <p><a href="/docs/handbook.pdf">Student handbook</a> and the <a href="/docs/tagged.pdf">course catalog (PDF)</a>.</p>
  <p><a href="/docs/closed/minutes.pdf">Committee minutes (PDF)</a>, which robots.txt asks robots to leave alone.</p>
  <h1>A second main heading</h1>
  <p><a href="/about/" title="About us">About us</a></p>
""", [("placeholder", "fix"), ("blockquote-style", "check"), ("aria-in-content", "check"), ("mobile-overflow", "fix"),
      ("motion-gif", "check"), ("link-doc-type", "fix"), ("pdf-untagged", "fix"), ("pdf-no-title", "fix"),
      ("heading-h1-in-content", "fix"), ("link-title-redundant", "fix")]),

    "contact/": ("Contact", """
  <form action="/nowhere/" method="get">
    <p><input type="text" name="fullname"></p>
    <p><label for="em">Email</label> <input id="em" type="email" name="email"></p>
    <p><button type="submit"></button></p>
  </form>
""", [("label", "fix"), ("button-name", "fix")]),

    "clean/": ("Visiting", """
  <p>The department is open on weekdays from nine to five. Visitors are welcome and do not
  need an appointment during the term.</p>
  <h2>Getting here</h2>
  <p>Take the number 57 bus to Example Street. <a href="/contact/">Contact the front desk</a>
  if you need step-free access and someone will meet you at the side door.</p>
  <p>Read <a href="/about">about the department</a> or see <a href="/landing/">what the department offers</a>.</p>
  <ul><li>Bicycle racks are beside the main door.</li><li>Paid parking is across the street.</li></ul>
  <figure><img src="%(png)s" width="300" height="200" alt="The department's brick building, seen from Example Street">
  <figcaption>The main entrance.</figcaption></figure>
  <table><caption>Opening hours</caption><tr><th scope="col">Day</th><th scope="col">Hours</th></tr>
  <tr><td>Monday to Friday</td><td>9 to 5</td></tr></table>
""", []),

    "empty/": ("Notes", "", [("blank-page", "fix")]),

    # Another site's page: /goes-away/ redirects here under another host name, so nothing on it
    # may be reported for this site. It is not linked from inside the site.
    "elsewhere/": ("Partner school", """
  <h2></h2>
  <p>This page belongs to a different site and has an empty heading of its own.</p>
""", None),

    # A landing page: the post body is empty and the content sits in a second content area,
    # where the content checks must look too.
    "landing/": ("What we offer", """</div><div class="post-content">
  <p>The department offers courses, workshops and advising for students in every year of study,
  and each one is described on its own page.</p>
  <p style="color: #333333">Advising appointments open two weeks before each term begins.</p>
""", [("inline-style", "fix")]),

    "old-test-page/": ("OLD test page", """
  <p>This page holds text that was used while the site was being built and was never removed
  from the menus, which is why it can still be reached by visitors today.</p>
""", [("page-title-old", "check")]),

    "writing/": ("Writing", """
  <p><strong>Office hours</strong></p>
  <p>The office is open to students every weekday afternoon during the term, and no appointment is needed.</p>
  <p>Our address is <a href="/about/">https://www.example.edu/departments/biology/about-us/</a>.</p>
  <p>See the <a href="/programs/" target="_blank">list of programs</a> for details.</p>
  <p>To register, go to the registration page and fill in the form before Friday.</p>
  <p>An accessible version of this handbook is available on request.</p>
  <p>The department teaches its first-year students in small groups of about twelve, each led by a member of the teaching staff, twice a week. The department teaches its first-year students in small groups of about twelve, each led by a member of the teaching staff, twice a week. The department teaches its first-year students in small groups of about twelve, each led by a member of the teaching staff, twice a week. The department teaches its first-year students in small groups of about twelve, each led by a member of the teaching staff, twice a week. The department teaches its first-year students in small groups of about twelve, each led by a member of the teaching staff, twice a week. The department teaches its first-year students in small groups of about twelve, each led by a member of the teaching staff, twice a week.</p>
  <p>The committee, which meets on the first Tuesday of each month during the term and on other days when the chair decides that there is enough business to justify a meeting, reviews every application that arrives before the deadline. The committee, which meets on the first Tuesday of each month during the term and on other days when the chair decides that there is enough business to justify a meeting, reviews every application that arrives before the deadline. The committee, which meets on the first Tuesday of each month during the term and on other days when the chair decides that there is enough business to justify a meeting, reviews every application that arrives before the deadline. The committee, which meets on the first Tuesday of each month during the term and on other days when the chair decides that there is enough business to justify a meeting, reviews every application that arrives before the deadline. </p>
  <p style="text-align:justify">This paragraph is set so that both edges line up, which leaves uneven gaps between the words on every line and makes it harder to follow for many readers.</p>
  <p style="text-align:center">This paragraph is centered even though it runs to several lines, so each line begins in a different place and the reader has to hunt for the start of the next one every time, which is tiring at any size and worse when the page is zoomed in a long way.</p>
  <p>ALL STUDENTS MUST RETURN THEIR LABORATORY KEYS TO THE FRONT DESK BEFORE THE LAST DAY OF THE TERM WITHOUT EXCEPTION.</p>
  <p><em>This whole passage is set in italics although it is not a title or a phrase that needs emphasis, and it goes on for long enough that the slanted letters become tiring to read, which is the habit this check is here to find in a page.</em></p>
  <video autoplay muted loop width="200" height="100"></video>
  <div class="wp-block-cover has-parallax" style="min-height:80px"><p>Welcome week</p></div>
  <script type="text/plain" src="https://cdn.userway.org/widget.js"></script>
""", [("fake-heading", "check"), ("link-url", "fix"), ("link-new-tab", "fix"), ("unlinked-instruction", "check"),
      ("on-request", "check"), ("read-long-paragraph", "fix"), ("read-long-sentence", "fix"), ("read-justified", "fix"),
      ("read-centered", "fix"), ("read-capitals", "fix"), ("read-italics", "fix"), ("motion-background", "check"),
      ("motion-parallax", "fix"), ("overlay", "team"), ("mobile-overflow", "fix")]),

    "faq/": ("Questions", """
  <h2>Question number 1 about the course</h2>\n  <p>A short answer of a few words.</p>\n  <h2>Question number 2 about the course</h2>\n  <p>A short answer of a few words.</p>\n  <h2>Question number 3 about the course</h2>\n  <p>A short answer of a few words.</p>\n  <h2>Question number 4 about the course</h2>\n  <p>A short answer of a few words.</p>\n  <h2>Question number 5 about the course</h2>\n  <p>A short answer of a few words.</p>\n  <h2>Question number 6 about the course</h2>\n  <p>A short answer of a few words.</p>\n  <h2>Question number 7 about the course</h2>\n  <p>A short answer of a few words.</p>\n  <h2>Question number 8 about the course</h2>\n  <p>A short answer of a few words.</p>\n  <h2>Question number 9 about the course</h2>\n  <p>A short answer of a few words.</p>\n""", [("headings-many", "check")]),

    "private/": ("Staff only", "<p>robots.txt asks robots to stay out of this page.</p>", None),
}

ROBOTS = "User-agent: *\nDisallow: /private/\nDisallow: /docs/closed/\n"


def _pdf(tagged):
    """A minimal one-page PDF; `tagged` adds a structure tree, the Marked flag and a title."""
    objs = ["<< /Type /Catalog /Pages 2 0 R%s >>" % (" /StructTreeRoot 5 0 R /MarkInfo << /Marked true >>" if tagged else ""),
            "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 200 200] >>",
            "<< /Title (%s) >>" % ("Course catalog" if tagged else ""),
            "<< /Type /StructTreeRoot >>"]
    out = b"%PDF-1.7\n"
    for n, o in enumerate(objs, start=1):
        out += ("%d 0 obj\n%s\nendobj\n" % (n, o)).encode()
    return out + b"trailer\n<< /Root 1 0 R /Info 4 0 R >>\n%%EOF\n"


def build(root):
    for path, (title, body, _expected) in PAGES.items():
        d = os.path.join(root, path)
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "index.html"), "w", encoding="utf-8") as fh:
            fh.write((HEAD + body + FOOT) % {"title": title, "png": PNG, "path": path})
    with open(os.path.join(root, "robots.txt"), "w", encoding="utf-8") as fh:
        fh.write(ROBOTS)
    os.makedirs(os.path.join(root, "media"), exist_ok=True)
    with open(os.path.join(root, "media", "spinner.gif"), "wb") as fh:
        fh.write(GIF)
    os.makedirs(os.path.join(root, "docs"), exist_ok=True)
    os.makedirs(os.path.join(root, "docs", "closed"), exist_ok=True)
    for name, tagged in (("handbook.pdf", False), ("tagged.pdf", True), ("closed/minutes.pdf", False)):
        with open(os.path.join(root, "docs", name), "wb") as fh:
            fh.write(_pdf(tagged))
    return root


def expected(base):
    """{page url: [(check, bucket), ...]} including what every page shares."""
    out = {}
    for path, (_t, _b, exp) in PAGES.items():
        if exp is not None:
            out[base + path] = list(exp) + SITEWIDE + TEMPLATE
    return out


class _Quiet(http.server.SimpleHTTPRequestHandler):
    requests = []

    def log_message(self, *args):
        pass

    def do_GET(self):
        type(self).requests.append((self.path, self.headers.get("User-Agent", "")))
        if self.path.startswith("/goes-away/"):
            # The same server under another name is another site as far as the checks can tell.
            self.send_response(302)
            self.send_header("Location", "http://localhost:%d/elsewhere/" % self.server.server_address[1])
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        super().do_GET()


@contextlib.contextmanager
def serve(root):
    """Serve `root` on a free port; yields (base URL, list of (path, user agent) requests seen).

    The pages embed a video from a real host on purpose. While the site is served, any browser
    started from this process sends everything that is not a loopback address to a closed
    port, so no test request leaves this computer."""
    flags = os.environ.get("SITE_OPTIMIZATION_CHROME_FLAGS", "")
    if OFFLINE_FLAG not in flags:
        os.environ["SITE_OPTIMIZATION_CHROME_FLAGS"] = (flags + " " + OFFLINE_FLAG).strip()
    _Quiet.requests = []
    handler = functools.partial(_Quiet, directory=root)
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    try:
        yield "http://127.0.0.1:%d/" % httpd.server_address[1], _Quiet.requests
    finally:
        httpd.shutdown()
        httpd.server_close()
