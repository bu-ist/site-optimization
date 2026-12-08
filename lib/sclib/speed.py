"""Page speed: load a page the way a phone on an ordinary connection would, and say what on it
an editor can change.

Each page is loaded in a fresh, empty browser profile at phone size with the connection and
processor slowed, so every load is a first visit. The numbers are lab measurements from this
computer. They show what is heavy and what loads late; they are not what any particular
visitor experiences, and the report says so.

What it reports is sorted by who can act: images, embeds, GIFs and video an editor placed go
to the editor with the control to use; scripts, fonts, server time and theme output go to the
web team.
"""

import argparse
import collections
import datetime
import json
import os
import sys
import time
import urllib.parse
from html import escape

from . import LIB, PAGE_CHECKS_JS, VERSION, profiles, run_folder
from . import chrome as browser
from . import crawl as web
from .xlsx import BOLD, TITLE, Link, Styled, write_xlsx

SPEED_JS = os.path.join(LIB, "speed-checks.js")

# The conditions each page is loaded under: a mid-range phone on a slow 4G connection.
PHONE_WIDTH, PHONE_HEIGHT = 390, 844
LATENCY_MS, DOWN_KBPS, UP_KBPS, CPU_SLOWDOWN = 150, 1600, 750, 4
CONDITIONS = ("a phone-sized screen, a connection slowed to %.1f megabits per second with a %d millisecond delay, "
              "and the processor slowed %d times" % (DOWN_KBPS / 1000.0, LATENCY_MS, CPU_SLOWDOWN))

# Cross-site frames run in the page's own process so the requests an embed makes are counted.
BROWSER_ARGS = ("--disable-site-isolation-trials", "--disable-features=IsolateOrigins,site-per-process")

# Google's published Core Web Vitals thresholds (https://web.dev/articles/vitals, read
# 2026-11-27): main content within 2.5 s is good and over 4 s is poor; layout shift of 0.1
# or less is good and over 0.25 is poor.
MAIN_GOOD, MAIN_POOR = 2500, 4000
SHIFT_GOOD, SHIFT_POOR = 0.1, 0.25

KB, MB = 1024, 1024 * 1024
HEAVY_IMAGE, HEAVY_GIF, HEAVY_EMBED, HEAVY_OTHERS = 500 * KB, 500 * KB, 500 * KB, 300 * KB
MIN_WASTE = 100 * KB
SLOW_SERVER_MS, BUSY_MS, MANY_FONTS, MANY_BLOCKING, MANY_ELEMENTS = 2000, 600, 6, 8, 3000

FIX, CHECK, TEAM = "fix", "check", "team"
EDITABLE_KINDS = ("content", "menu", "widget", "banner")

LIMITS = ("These are lab numbers: one computer, one moment, a simulated phone. Real visitors have faster and "
          "slower devices and connections, and many arrive with parts of the site already saved by their "
          "browser. Use the numbers to compare pages and to see what is heavy, not as a score. This check "
          "cannot measure how quickly the page answers a tap or a key press, because nobody is using the page "
          "while it is measured. If your site has enough visitors, Google Search Console's Core Web Vitals "
          "report shows what real visitors experienced.")

EMBED_NAMES = [("youtube", "YouTube video"), ("youtu.be", "YouTube video"), ("vimeo", "Vimeo video"),
               ("google.com/maps", "Google map"), ("maps.google", "Google map"), ("facebook", "Facebook widget"),
               ("twitter", "X (Twitter) widget"), ("instagram", "Instagram post"), ("soundcloud", "SoundCloud player"),
               ("spotify", "Spotify player"), ("calendar.google", "Google calendar"), ("docs.google", "Google document"),
               ("kaltura", "Kaltura video"), ("panopto", "Panopto video"), ("wistia", "Wistia video")]

CATALOG = {
    "lcp-lazy": dict(
        title="The main image is told to load late",
        why="The largest thing on the first screen is this image, and it is marked to load only when needed. The "
            "browser holds off fetching it, so the top of the page stays empty longer.",
        fix="If the block or plugin that shows this image has a lazy-load setting, turn it off for this one image. "
            "Otherwise it is a small change for your web team: the first large image on a page should not have "
            "loading=\"lazy\"."),
    "image-oversized": dict(
        title="Images with far more pixels than the page shows",
        why="The browser downloads the whole file and then shrinks it to fit. On a phone connection that is time "
            "and mobile data spent on detail nobody sees.",
        fix="Select the image in the editor and pick a smaller size in the block's settings (Large or Medium "
            "instead of Full Size). If the original is very large, resize it to about 2,000 pixels wide before "
            "you upload it."),
    "image-heavy": dict(
        title="Very large image files",
        why="One file this size can take longer to arrive than the rest of the page put together.",
        fix="Save photographs as JPEG or WebP at about 80 percent quality; a full-width photo rarely needs more "
            "than 300 KB. PNG suits logos and diagrams with flat color, not photographs. Upload the smaller "
            "file and choose it in place of the old one."),
    "gif-heavy": dict(
        title="Large animated GIFs",
        why="An animated GIF is many times larger than the same clip saved as video, and it starts downloading "
            "whether or not anyone watches it.",
        fix="Replace it with a still image, or with a short video that has a play button."),
    "embed-heavy": dict(
        title="Embedded players and widgets that load before anyone asks for them",
        why="Each embedded player downloads its own code as the page loads, whether or not the visitor ever "
            "plays it.",
        fix="Keep one embed on a page where you can and link to the others. Move embeds below the first screen. "
            "If your site offers a \"click to load\" or \"lite\" version of the embed, use it."),
    "video-autoplay": dict(
        title="Video that starts by itself",
        why="A video that plays on arrival is usually the heaviest thing on the page, and it uses a visitor's "
            "mobile data before they have chosen to watch.",
        fix="Turn off autoplay and show a still image with a play button. If the video is only decoration, a "
            "still image does the same job at a fraction of the size."),
    "layout-shift": dict(
        title="The page jumps while it loads",
        why="Content moves after it has appeared, so people lose their place or tap the wrong thing.",
        fix="Something above the content arrives late and pushes it down. If it is an image you placed, insert "
            "it again from the Media Library so its width and height are recorded. If it is an embed, move it "
            "lower on the page."),
    "third-party": dict(
        title="Code loaded from other companies",
        ask="Does your department still use each of these (analytics, chat, advertising, social feeds)?",
        why="Every outside service adds downloads and work for the phone, and each one slows the page for every "
            "visitor whether or not it is still in use.",
        fix="Ask your web team to remove the ones nobody uses."),
    "server-slow": dict(
        title="The server is slow to start answering",
        why="Nothing can appear until the first part of the page arrives.",
        fix="Page caching and server response time are set up by whoever hosts the site."),
    "render-blocking": dict(
        title="Many files must arrive before anything is shown",
        why="The browser shows nothing until these stylesheets and scripts have loaded.",
        fix="A developer can combine, defer or remove some of them in the theme and plugins."),
    "fonts-many": dict(
        title="Many font files",
        why="Each weight and style of a web font is a separate download, and text may stay invisible until its "
            "font arrives.",
        fix="A developer can cut the list to the weights the design uses."),
    "scripts-busy": dict(
        title="Scripts keep the page busy while it loads",
        why="While the browser is working through scripts, taps and typing wait.",
        fix="A developer can find which scripts take the time and load them later or remove them."),
    "dom-large": dict(
        title="A very large page structure",
        why="A page built from thousands of elements is slower to draw and to scroll, and slower for a screen "
            "reader to move through.",
        fix="Long pages can be split; page builders and nested layouts can be simplified by a developer."),
}


def plural(n, one, many=None):
    return "%d %s" % (n, one if n == 1 else (many or one + "s"))


def size(n):
    if n >= MB:
        return "%.1f MB" % (n / float(MB))
    return "%d KB" % round(n / float(KB))


def seconds(ms):
    return "%.1f s" % (ms / 1000.0)


def long_date(d):
    return "%s %d, %d" % (d.strftime("%B"), d.day, d.year)


def main_verdict(ms):
    if not ms:
        return "Not measured"
    if ms <= MAIN_GOOD:
        return "Good"
    return "Needs work" if ms <= MAIN_POOR else "Slow"


def shift_verdict(v):
    if v <= SHIFT_GOOD:
        return "Steady"
    return "Some jumping" if v <= SHIFT_POOR else "Jumps a lot"


def site_of(host):
    """The part of a host name that identifies whose it is: example.edu for www.example.edu."""
    parts = (host or "").lower().split(".")
    if len(parts) <= 2:
        return ".".join(parts)
    two_part = len(parts[-1]) == 2 and parts[-2] in ("co", "ac", "com", "org", "net", "gov", "edu")
    return ".".join(parts[-3:] if two_part else parts[-2:])


def embed_name(src):
    low = src.lower()
    for needle, name in EMBED_NAMES:
        if needle in low:
            return name
    return "Embed from %s" % (urllib.parse.urlsplit(src).hostname or "another site")


# ---------------------------------------------------------------- measuring

def _read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def expression(profile):
    return "(() => {var SC_PROFILE = %s;\n%s\n%s\nconst out = scSpeed(); out.links = scPage().menuLinks; return out;})()" % (
        json.dumps(profiles.page_config(profile)), _read(PAGE_CHECKS_JS), _read(SPEED_JS))


def observer_source():
    """The script installed before each page starts loading (a string constant in speed-checks.js)."""
    src = _read(SPEED_JS)
    a = src.index("const SC_SPEED_OBSERVE = `") + len("const SC_SPEED_OBSERVE = `")
    return src[a:src.index("`;", a)]


def open_browser(explicit=None, throttle=True):
    c = browser.open_browser(explicit, block_media=False, extra_args=BROWSER_ARGS)
    try:
        c.send("Page.addScriptToEvaluateOnNewDocument", {"source": observer_source()}, session=True)
        c.viewport(PHONE_WIDTH, PHONE_HEIGHT)
        if throttle:
            c.send("Network.emulateNetworkConditions",
                   {"offline": False, "latency": LATENCY_MS, "downloadThroughput": DOWN_KBPS * 1000 / 8.0,
                    "uploadThroughput": UP_KBPS * 1000 / 8.0}, session=True)
            c.send("Emulation.setCPUThrottlingRate", {"rate": CPU_SLOWDOWN}, session=True)
    except Exception:
        c.close()
        raise
    return c


def requests_from(events):
    """Network events for one load, folded into one row per request, plus which frame made it."""
    reqs, frames = collections.OrderedDict(), {}
    for e in events:
        m, p = e.get("method"), e.get("params") or {}
        if m == "Network.requestWillBeSent":
            url = p["request"]["url"]
            if not url.startswith("http"):
                continue
            reqs[p["requestId"]] = {"url": url, "type": p.get("type") or "Other", "frame": p.get("frameId") or "",
                                    "bytes": 0, "status": 0, "mime": ""}
        elif m == "Network.responseReceived" and p.get("requestId") in reqs:
            r = p.get("response") or {}
            reqs[p["requestId"]].update(status=r.get("status") or 0, mime=r.get("mimeType") or "")
        elif m == "Network.loadingFinished" and p.get("requestId") in reqs:
            reqs[p["requestId"]]["bytes"] = int(p.get("encodedDataLength") or 0)
        elif m == "Page.frameNavigated":
            f = p.get("frame") or {}
            frames[f.get("id")] = {"parent": f.get("parentId") or "", "url": f.get("url") or ""}
    return list(reqs.values()), frames


def top_frame(frame_id, frames):
    """The frame directly under the page that `frame_id` sits in, or "" for the page itself."""
    seen = set()
    while frame_id in frames and frames[frame_id]["parent"] and frame_id not in seen:
        seen.add(frame_id)
        parent = frames[frame_id]["parent"]
        if not frames.get(parent, {}).get("parent"):
            return frame_id
        frame_id = parent
    return ""


def measure(chrome, url, profile=None, timeout=90, settle=3.0):
    """One first-visit load of `url`. Returns a record; rec["error"] says why when it failed."""
    rec = {"url": url, "error": ""}
    t0 = time.time()
    try:
        chrome.send("Network.clearBrowserCache", session=True)
        # Start this page with no events: requests the previous page made after its drain
        # (images fetched at desktop width, late beacons) are not this page's.
        chrome.events = []
        err = chrome.navigate(url, timeout=timeout, settle=settle, keep_events=True)
        events = chrome.drain(0.5)
        if err:
            rec["error"] = err
            return rec
        page = chrome.evaluate(expression(profile))
        rec["final"] = chrome.evaluate("location.href")
        rec["canonical"] = chrome.evaluate(
            "(document.querySelector('link[rel~=\"canonical\"][href]') || {}).href || ''") or ""
        # How wide each image is drawn on a desktop screen, so an image that is the right size
        # there is not called oversized because a phone shows it smaller.
        chrome.viewport(None)
        time.sleep(0.4)
        desktop = chrome.evaluate("(() => { const o = {}; for (const i of document.images) if (i.currentSrc) "
                                  "o[i.currentSrc] = Math.max(o[i.currentSrc] || 0, Math.round(i.getBoundingClientRect().width)); "
                                  "return o; })()")
        chrome.viewport(PHONE_WIDTH, PHONE_HEIGHT)
    except (RuntimeError, TimeoutError) as e:
        rec["error"] = str(e)[:300]
        return rec
    reqs, frames = requests_from(events)
    for r in reqs:
        r["embed"] = (frames.get(top_frame(r["frame"], frames)) or {}).get("url", "")
        del r["frame"]
    rec.update(page=page, requests=reqs, desktop=desktop, seconds=round(time.time() - t0, 1))
    return rec


def median_run(runs):
    """Of several loads of one page, the one whose main-content time is the median."""
    ok = [r for r in runs if not r["error"]]
    if not ok:
        return runs[0]
    times = sorted(r["page"]["timing"]["main_content"] for r in ok)
    mid = times[(len(times) - 1) // 2]
    best = next(r for r in ok if r["page"]["timing"]["main_content"] == mid)
    best["runs"] = [r["page"]["timing"]["main_content"] for r in ok]
    return best


# ---------------------------------------------------------------- what is heavy

def totals(rec):
    page_site = site_of(urllib.parse.urlsplit(rec["url"]).hostname)
    by_type, others, embeds = collections.Counter(), collections.Counter(), collections.Counter()
    total = 0
    for r in rec["requests"]:
        total += r["bytes"]
        by_type[r["type"]] += r["bytes"]
        host = urllib.parse.urlsplit(r["url"]).hostname or ""
        if r["embed"]:
            embeds[r["embed"]] += r["bytes"]
        elif site_of(host) != page_site:
            others[site_of(host)] += r["bytes"]
    return {"bytes": total, "requests": len(rec["requests"]), "by_type": dict(by_type),
            "others": dict(others), "embeds": dict(embeds),
            "fonts": sum(1 for r in rec["requests"] if r["type"] == "Font")}


def finding(rec, check, bucket, place=None, detail="", saves=0, text=""):
    e = CATALOG[check]
    place = place or {}
    return {"page": rec["url"], "check": check, "bucket": bucket, "title": e["title"], "why": e["why"],
            "fix": e["fix"], "ask": e.get("ask", ""), "where": place.get("where") or "", "kind": place.get("kind") or "",
            "selector": place.get("selector") or "", "html": place.get("html") or "", "detail": detail,
            "text": text, "saves": int(saves)}


def owner(place):
    return FIX if (place or {}).get("kind") in EDITABLE_KINDS else TEAM


def decide(rec):
    """Findings for one measured page."""
    if rec["error"]:
        return []
    page, out = rec["page"], []
    t = rec.setdefault("totals", totals(rec))
    weight = {}
    for r in rec["requests"]:
        weight[r["url"]] = max(weight.get(r["url"], 0), r["bytes"])
    timing, lcp = page["timing"], page.get("lcp") or {}

    if lcp.get("lazy"):
        out.append(finding(rec, "lcp-lazy", owner(lcp), lcp, "appeared after %s" % seconds(lcp["time"]),
                           text=lcp.get("text") or lcp.get("url", "").rsplit("/", 1)[-1]))

    for img in page["images"]:
        b = weight.get(img["src"], 0)
        name = urllib.parse.unquote(urllib.parse.urlsplit(img["src"]).path.rsplit("/", 1)[-1])
        label = img["alt"] or name
        if name.lower().endswith(".gif") and b >= HEAVY_GIF:
            out.append(finding(rec, "gif-heavy", owner(img), img, "%s, %s" % (name, size(b)), b * 0.8, label))
            continue
        nat_w, nat_h = img["natural"]
        shown_w = max(img["shown"][0], rec["desktop"].get(img["src"], 0))
        need_w = shown_w * 2          # sharp on a high-density screen
        if nat_w and shown_w and nat_w > need_w * 1.5:
            waste = b * (1 - (need_w / float(nat_w)) ** 2)
            if waste >= MIN_WASTE:
                # A file the theme chose from a set of sizes is the theme's to fix.
                bucket = TEAM if img["responsive"] else owner(img)
                out.append(finding(rec, "image-oversized", bucket, img,
                                   "%s is %d pixels wide and %s; the page shows it at most %d pixels wide"
                                   % (name, nat_w, size(b), shown_w), waste, label))
                continue
        if b >= HEAVY_IMAGE:
            out.append(finding(rec, "image-heavy", owner(img), img, "%s, %s" % (name, size(b)), b * 0.5, label))

    for f in page["frames"]:
        b = t["embeds"].get(f["src"], 0)
        if b >= HEAVY_EMBED:
            out.append(finding(rec, "embed-heavy", owner(f), f, "%s, %s" % (embed_name(f["src"]), size(b)), b,
                               f.get("title") or embed_name(f["src"])))

    for v in page["videos"]:
        if v["autoplay"]:
            b = weight.get(v["src"], 0) or sum(r["bytes"] for r in rec["requests"] if r["type"] == "Media")
            out.append(finding(rec, "video-autoplay", owner(v), v, "%s loaded while the page was measured" % size(b)
                               if b else "", b, urllib.parse.unquote(v["src"].rsplit("/", 1)[-1])))

    if timing["shift"] > SHIFT_GOOD:
        worst = (page.get("shifts") or [{}])[0]
        out.append(finding(rec, "layout-shift", owner(worst), worst,
                           "%s (score %.2f; 0.1 or less is steady)" % (shift_verdict(timing["shift"]).lower(), timing["shift"])))

    big = sorted(t["others"].items(), key=lambda kv: -kv[1])
    if sum(t["others"].values()) >= HEAVY_OTHERS:
        out.append(finding(rec, "third-party", CHECK, {"where": "Loaded by the page's code", "kind": "template"},
                           "; ".join("%s %s" % (h, size(b)) for h, b in big[:6] if b >= 10 * KB),
                           sum(t["others"].values())))
    if timing["first_byte"] >= SLOW_SERVER_MS:
        out.append(finding(rec, "server-slow", TEAM, None, "%s before the first part of the page arrived, on the "
                           "slowed connection" % seconds(timing["first_byte"])))
    if len(page["blocking"]) >= MANY_BLOCKING and timing["main_content"] > MAIN_GOOD:
        out.append(finding(rec, "render-blocking", TEAM, None, plural(len(page["blocking"]), "file")))
    if t["fonts"] >= MANY_FONTS:
        out.append(finding(rec, "fonts-many", TEAM, None, "%s, %s" % (plural(t["fonts"], "font file"),
                                                                     size(t["by_type"].get("Font", 0)))))
    if timing["blocked"] >= BUSY_MS:
        out.append(finding(rec, "scripts-busy", TEAM, None, "busy for %s on the slowed processor" % seconds(timing["blocked"])))
    if page["elements"] >= MANY_ELEMENTS:
        out.append(finding(rec, "dom-large", TEAM, None, "%d elements" % page["elements"]))
    return out


def grouped(items, bucket):
    """One bucket's findings grouped by problem, the group that saves the most first."""
    out = collections.OrderedDict()
    for i in items:
        if i["bucket"] != bucket:
            continue
        g = out.setdefault(i["check"], dict(i, items=[], pages=[], saves=0))
        g["items"].append(i)
        g["saves"] += i["saves"]
        if i["page"] not in g["pages"]:
            g["pages"].append(i["page"])
    return sorted(out.values(), key=lambda g: (-g["saves"], -len(g["pages"]), g["title"]))


# ---------------------------------------------------------------- reports

def _a(url, text=None):
    return '<a href="%s">%s</a>' % (escape(url, quote=True), escape(text or url))


def _group_html(g, site):
    h = ["<h3>%s</h3>" % escape(g["title"])]
    facts = ["%s, %s" % (plural(len(g["items"]), "place"), plural(len(g["pages"]), "page"))]
    if g["saves"] >= 50 * KB:
        facts.append("about %s that need not load" % size(g["saves"]))
    h.append("<p>%s</p>" % "".join('<span class="tag">%s</span>' % escape(f) for f in facts))
    if g["ask"]:
        h.append("<p><strong>Question:</strong> %s</p>" % escape(g["ask"]))
    h.append("<p><strong>Why it matters:</strong> %s</p>" % escape(g["why"]))
    h.append("<p><strong>%s:</strong> %s</p>" % ("If not" if g["ask"] else "What to do", escape(g["fix"])))
    rows = "".join("<tr><td>%s</td><td>%s</td><td>%s</td></tr>" % (
        _a(i["page"], web.page_label(i["page"], site)), escape(i["where"] or "The whole page"),
        escape(" ".join(x for x in (i["text"][:80], ("(%s)" % i["detail"]) if i["detail"] else "") if x)))
        for i in g["items"][:12])
    more = " (first 12 of %d; the workbook lists them all)" % len(g["items"]) if len(g["items"]) > 12 else ""
    h.append('<table><caption>Where it is%s</caption><thead><tr><th scope="col">Page</th><th scope="col">Part of '
             'the page</th><th scope="col">What</th></tr></thead><tbody>%s</tbody></table>' % (more, rows))
    return "\n".join(h)


def report_html(site, records, items, meta):
    from .checkup import CSS
    done = [r for r in records if not r["error"]]
    slow = [r for r in done if r["page"]["timing"]["main_content"] > MAIN_GOOD]
    fixes, asks, team = grouped(items, FIX), grouped(items, CHECK), grouped(items, TEAM)
    title = "Page speed: %s" % web.page_label(site, site) if len(records) == 1 else "Page speed: %s" % site
    H = ['<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8">',
         '<meta name="viewport" content="width=device-width, initial-scale=1">',
         "<title>%s</title><style>%s</style></head><body>" % (escape(title), CSS),
         '<a class="skip" href="#main">Skip to the report</a><main id="main">',
         "<h1>%s</h1>" % escape(title),
         '<p class="meta">Measured %s on %s.</p>' % (long_date(meta["date"]), _a(site)),
         "<h2>In short</h2><ul>"]
    if not done:
        H.append("<li>No page could be measured. %s</li>" % escape(records[0]["error"] if records else ""))
    else:
        H.append("<li>%s measured as a first visit on %s.</li>" % (plural(len(done), "page"), escape(CONDITIONS)))
        if slow:
            H.append("<li>On %s the main content took longer than 2.5 seconds to appear, which is the point where "
                     "a page starts to feel slow.</li>" % ("this page" if len(done) == 1 else "%d of them" % len(slow)))
        else:
            H.append("<li>The main content appeared within 2.5 seconds on %s.</li>" % (
                "this page" if len(done) == 1 else "every page"))
        saves = sum(g["saves"] for g in fixes)
        if fixes:
            H.append("<li>%s you can change yourself%s.</li>" % (
                plural(len(fixes), "thing"), ", worth about %s of downloads" % size(saves) if saves >= 100 * KB else ""))
        else:
            H.append("<li>Nothing heavy was found in the parts of the page you edit.</li>")
        if team:
            H.append("<li>%s for your web team.</li>" % plural(len(team), "note"))
    failed = [r for r in records if r["error"]]
    if failed:
        H.append("<li>%s could not be measured (listed at the end).</li>" % plural(len(failed), "page"))
    H.append("</ul>")
    H.append('<div class="box"><h2 style="border:0;margin:0;padding:0;font-size:1.15rem">What these numbers are'
             "</h2><p>%s</p></div>" % escape(LIMITS))

    if done:
        H.append('<h2>Each page</h2><table><caption>Pages measured, slowest first</caption><thead><tr>'
                 '<th scope="col">Page</th><th scope="col">Main content appears</th><th scope="col">While loading'
                 '</th><th scope="col">Download size</th><th scope="col">Files</th></tr></thead><tbody>')
        for r in sorted(done, key=lambda r: -r["page"]["timing"]["main_content"]):
            t = r["page"]["timing"]
            H.append("<tr><td>%s</td><td>%s (%s)</td><td>%s</td><td>%s</td><td>%d</td></tr>" % (
                _a(r["url"], web.page_label(r["url"], site)), seconds(t["main_content"]) if t["main_content"] else "",
                main_verdict(t["main_content"]), shift_verdict(t["shift"]), size(r["totals"]["bytes"]),
                r["totals"]["requests"]))
        H.append("</tbody></table>")
        H.append("<p>\"Main content appears\" is when the largest thing on the first screen is drawn: 2.5 seconds "
                 "or less is good, over 4 seconds is slow. \"While loading\" says whether the page holds still.</p>")

    for heading, groups, empty in (
            ("What you can change", fixes, "Nothing heavy was found in the content, menus or widgets."),
            ("Questions for you", asks, ""), ("For your web team", team, "")):
        if not groups and not empty:
            continue
        H.append("<h2>%s</h2>" % heading)
        if heading == "For your web team" and groups:
            H.append("<p>These come from the theme, plugins or the server. You cannot change them by editing a "
                     "page; pass this section on.</p>")
        H.append("\n".join(_group_html(g, site) for g in groups) if groups else "<p>%s</p>" % empty)

    if failed:
        H.append("<h2>Pages that could not be measured</h2><ul>%s</ul>" % "".join(
            "<li>%s: %s</li>" % (_a(r["url"]), escape(r["error"])) for r in failed))
    H.append("<h2>About this report</h2><ul>")
    H.append("<li>Each page was loaded in %s with nothing saved from earlier visits, under these conditions: %s."
             "</li>" % (escape(meta.get("browser") or "the browser on this computer"), escape(CONDITIONS)))
    if meta.get("runs", 1) > 1:
        H.append("<li>The page was loaded %d times and the middle result is shown.</li>" % meta["runs"])
    H.append("<li>\"Download size\" counts what arrived while the page loaded and for three seconds after. It "
             "does not count what loads later as a visitor scrolls.</li>")
    H.append("<li>The thresholds for main content (2.5 and 4 seconds) and for jumping (0.1 and 0.25) are the "
             "ones Google publishes for its %s.</li>" % _a("https://web.dev/articles/vitals", "Core Web Vitals"))
    H.append("<li>The workbook saved beside this report lists every item and each page's largest files.</li>")
    H.append("<li>Made with site-optimization %s.</li>" % VERSION)
    H.append("</ul></main></body></html>")
    return "\n".join(H)


def workbook_sheets(site, records, items, meta):
    done = [r for r in records if not r["error"]]
    start = [Styled("Page speed", TITLE), Link(site),
             "Measured %s: %s, each as a first visit on %s." % (long_date(meta["date"]), plural(len(done), "page"), CONDITIONS),
             "", Styled("How to use this workbook", BOLD),
             "1. \"What you can change\" lists what is heavy in the parts of a page you edit, biggest saving first.",
             "2. Click the page to open it and look in the part of the page the row names.",
             "3. \"For your web team\" is for whoever looks after the theme, plugins and hosting.",
             "", Styled("What these numbers are", BOLD), LIMITS]
    sheets = [("Start here", None, [[t] for t in start], [110])]
    sheets.append(("Pages", ["Page", "Main content appears (s)", "Verdict", "While loading", "Download size (KB)",
                             "Files", "First response (s)", "Busy with scripts (s)", "Problem measuring it"],
                   [[Link(r["url"], web.page_label(r["url"], site))] + (
                       [round(r["page"]["timing"]["main_content"] / 1000.0, 1), main_verdict(r["page"]["timing"]["main_content"]),
                        shift_verdict(r["page"]["timing"]["shift"]), round(r["totals"]["bytes"] / float(KB)),
                        r["totals"]["requests"], round(r["page"]["timing"]["first_byte"] / 1000.0, 1),
                        round(r["page"]["timing"]["blocked"] / 1000.0, 1), ""] if not r["error"] else
                       ["", "", "", "", "", "", "", r["error"]]) for r in records],
                   [50, 14, 14, 16, 14, 8, 12, 14, 40]))
    head = ["Problem", "Page", "Part of the page", "What", "Detail", "Could save (KB)", "What to do"]
    for name, bucket in (("What you can change", FIX), ("Questions for you", CHECK), ("For your web team", TEAM)):
        rows = [[i["title"], Link(i["page"], web.page_label(i["page"], site)), i["where"] or "The whole page",
                 i["text"], i["detail"], round(i["saves"] / float(KB)) if i["saves"] else "", i["ask"] or i["fix"]]
                for g in grouped(items, bucket) for i in g["items"]]
        if rows:
            sheets.append((name, head, rows, [34, 34, 22, 34, 50, 12, 60]))
    files = []
    for r in done:
        for q in sorted(r["requests"], key=lambda q: -q["bytes"])[:15]:
            files.append([Link(r["url"], web.page_label(r["url"], site)), q["url"][:300], q["type"],
                          round(q["bytes"] / float(KB)), "inside an embed" if q["embed"] else ""])
    if files:
        sheets.append(("Largest files", ["Page", "File", "Kind", "Size (KB)", "Note"], files, [40, 80, 12, 10, 16]))
    return sheets


def results_json(site, records, items, meta):
    def group(g):
        return {"title": g["title"], "check": g["check"], "pages": len(g["pages"]), "places": len(g["items"]),
                "saves_bytes": g["saves"], "why": g["why"], "fix": g["fix"], "ask": g["ask"],
                "example_pages": g["pages"][:5]}
    keep = ("page", "check", "bucket", "title", "where", "kind", "text", "detail", "saves", "selector", "html", "fix", "ask")
    return {"tool": "site-optimization page-speed", "version": VERSION, "site": site, "date": meta["date"].isoformat(),
            "conditions": CONDITIONS, "limits": LIMITS, "runs": meta.get("runs", 1),
            "pages": [{"url": r["url"], "error": r["error"]} if r["error"] else
                      {"url": r["url"], "error": "", "timing_ms": r["page"]["timing"],
                       "main_content": main_verdict(r["page"]["timing"]["main_content"]),
                       "while_loading": shift_verdict(r["page"]["timing"]["shift"]),
                       "bytes": r["totals"]["bytes"], "requests": r["totals"]["requests"],
                       "bytes_by_type": r["totals"]["by_type"], "runs_ms": r.get("runs") or [],
                       "main_element": {k: (r["page"].get("lcp") or {}).get(k) for k in
                                        ("tag", "url", "where", "kind", "lazy", "text")}}
                      for r in records],
            "you_can_change": [group(g) for g in grouped(items, FIX)],
            "questions": [group(g) for g in grouped(items, CHECK)],
            "web_team": [group(g) for g in grouped(items, TEAM)],
            "items": [{k: i[k] for k in keep} for i in items]}


def write_reports(site, records, items, meta, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    stem = os.path.join(out_dir, "%s-speed-%s" % (web.site_slug(site), meta["date"].isoformat()))
    with open(stem + ".html", "w", encoding="utf-8") as fh:
        fh.write(report_html(site, records, items, meta))
    write_xlsx(stem + ".xlsx", workbook_sheets(site, records, items, meta), title="Page speed: %s" % site)
    with open(os.path.join(out_dir, "speed.json"), "w", encoding="utf-8") as fh:
        json.dump(results_json(site, records, items, meta), fh, indent=1)
    return stem + ".html", stem + ".xlsx"


# ---------------------------------------------------------------- commands

def _log(args):
    return (lambda *_a: None) if args.quiet else (lambda m: print(m, file=sys.stderr, flush=True))


def _finish(site, records, args, runs, product):
    items = [i for r in records for i in decide(r)]
    for r in records:
        if not r["error"]:
            r.setdefault("totals", totals(r))
    meta = {"date": datetime.date.today(), "runs": runs, "browser": product}
    out = args.out or run_folder("speed", "%s-%s" % (web.site_slug(site), meta["date"].isoformat()))
    html_path, xlsx_path = write_reports(site, records, items, meta, out)
    done = [r for r in records if not r["error"]]
    print("Pages measured: %d%s" % (len(done), ", %d failed" % (len(records) - len(done)) if len(done) != len(records) else ""))
    for r in done:
        t = r["page"]["timing"]
        print("  %s: main content %s (%s), %s, %s" % (web.page_label(r["url"], site), seconds(t["main_content"]),
                                                    main_verdict(t["main_content"]).lower(),
                                                    shift_verdict(t["shift"]).lower(), size(r["totals"]["bytes"])))
    print("You can change: %d   Questions: %d   Web team: %d" % (
        len(grouped(items, FIX)), len(grouped(items, CHECK)), len(grouped(items, TEAM))))
    print("Report:   %s\nWorkbook: %s\nData:     %s" % (html_path, xlsx_path, os.path.join(out, "speed.json")))
    return 0 if done else 1


def cmd_page(args):
    url = web.normalize_url(args.url, keep_query=True)
    profile = profiles.load(args.profile, url)
    log = _log(args)
    chrome = open_browser(args.chrome, throttle=not args.no_slowdown)
    try:
        runs = []
        for n in range(max(1, args.runs)):
            if n:
                time.sleep(1.0)
            runs.append(measure(chrome, url, profile))
            log("load %d: %s" % (n + 1, runs[-1]["error"] or seconds(runs[-1]["page"]["timing"]["main_content"])))
        product = browser.browser_name(chrome.path)
    finally:
        chrome.close()
    return _finish(url, [median_run(runs)], args, len(runs), product)


def cmd_site(args):
    start = web.normalize_url(args.url)
    profile = profiles.load(args.profile, start)
    log = _log(args)
    robots = web.Robots(start, ignore=args.ignore_robots)
    gap = args.delay if args.delay is not None else max(1.0, robots.delay or 0.0)
    if args.list:
        with open(args.list, encoding="utf-8") as fh:
            queue = [web.normalize_url(u, keep_query=True) for u in fh if u.strip()]
    else:
        queue = [start]
    records, seen, skipped, variants = [], set(queue), 0, web.QueryVariants()
    measured = set()
    chrome = open_browser(args.chrome, throttle=not args.no_slowdown)
    try:
        while queue and len(records) < args.pages:
            url = queue.pop(0)
            if url in measured:
                continue
            if not robots.allowed(url):
                skipped += 1
                continue
            t0 = time.time()
            rec = measure(chrome, url, profile)
            if not rec["error"] and not web.within_site(rec.get("final") or url, start, profile.get("host_aliases")):
                rec = {"url": url, "error": "redirects outside the site, to %s" % (rec.get("final") or "")[:200]}
            elif not rec["error"] and urllib.parse.urlsplit(url).query and rec.get("canonical"):
                # An address with a query string whose canonical link names another page of the
                # site (WordPress's ?nb=1, for one) is that page, measured once.
                named = web.clean_page_url(rec["canonical"], start, keep_query=True)
                if named and named != url:
                    rec["url"] = named
            if rec["url"] in measured:
                rec = None
            else:
                measured.add(rec["url"])
                records.append(rec)
                log("[%d] %s %s" % (len(records), web.page_label(url, start),
                                    rec["error"] or seconds(rec["page"]["timing"]["main_content"])))
            if rec and not args.list and not rec["error"]:
                # The pages the site's own menu puts first are the ones most visitors open.
                for link in rec["page"].get("links") or []:
                    c = web.clean_page_url(link, start, keep_query=True)
                    if c and c not in seen and variants.allow(c):
                        seen.add(c)
                        queue.append(c)
            if queue and len(records) < args.pages:
                time.sleep(max(0.0, gap - (time.time() - t0)))
        product = browser.browser_name(chrome.path)
    finally:
        chrome.close()
    if skipped:
        log("%s not measured because %s." % (plural(skipped, "page"), robots.stay_out()))
    return _finish(start, records, args, 1, product)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="speed", description="Measure how a page loads on a phone and list what an "
                                 "editor can change to make it faster.")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p):
        p.add_argument("url")
        p.add_argument("--out", help="folder for the report (default: Documents/site-optimization/speed/<site>-<date>)")
        p.add_argument("--profile", action="append", help="an organization profile by name or path")
        p.add_argument("--chrome", help="path to Chrome, Edge or Chromium if it is not found automatically")
        p.add_argument("--no-slowdown", action="store_true", help="measure at this computer's full speed")
        p.add_argument("--quiet", action="store_true")

    p = sub.add_parser("page", help="measure one page")
    common(p)
    p.add_argument("--runs", type=int, default=3, help="how many times to load it (default 3; the middle result is used)")
    p.set_defaults(fn=cmd_page)

    p = sub.add_parser("site", help="measure the home page and the pages in its menu")
    common(p)
    p.add_argument("--pages", type=int, default=5, help="how many pages to measure (default 5)")
    p.add_argument("--list", help="a text file of page addresses to measure instead")
    p.add_argument("--delay", type=float, default=None, help="seconds between pages (default: 1, or what the "
                   "site's robots.txt asks for)")
    p.add_argument("--ignore-robots", action="store_true", help="for your own site only")
    p.set_defaults(fn=cmd_site)

    args = ap.parse_args(argv)
    return args.fn(args)
