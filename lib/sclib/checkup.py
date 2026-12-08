"""The checkup engine: load pages in a headless browser, run the checks, decide what each
finding means for the person who edits the site, and write a ranked report.

Every page is loaded as a visitor who is not signed in. Nothing is clicked, submitted or
changed. A finding an editor could fix is confirmed on a second load of the page before it is
reported, so one-off glitches do not reach the report. Findings in the header, footer or other
parts a theme writes are collected once for the web team instead of being listed on every page.

Commands (see main()):
  preflight URL   is a browser installed, and does the start page load for a visitor?
  scan URL        crawl the site, check each page, write the report
  page URL        check one page and print what was found as JSON
  reduce DIR      write the report again from a saved pages.jsonl (no network)
"""

import argparse
import datetime
import json
import os
import pathlib
import re
import sys
import time
import urllib.error
import urllib.parse
import zlib
from html import escape

from . import AXE_JS, AXE_RUN_JS, PAGE_CHECKS_JS, VERSION, PROJECT_URL, run_folder
from . import catalog as cat
from . import chrome as browser
from . import crawl as web
from . import profiles
from .xlsx import Link, Styled, write_xlsx, TITLE, BOLD

FIX, CHECK, TEAM, DROP = "fix", "check", "team", "dropped"
EDITABLE_KINDS = ("content", "menu", "widget", "banner")
LEGAL_WCAG = re.compile(r"^wcag2a$|^wcag2aa$|^wcag21a$|^wcag21aa$")
WCAG22_ONLY = {"2.4.11", "2.5.7", "2.5.8", "3.2.6", "3.3.7", "3.3.8"}
HARM_WEIGHT = {1: 9, 2: 3, 3: 1}
HARM_LABEL = {1: "Stops some people", 2: "Makes it hard", 3: "Worth tidying"}
IMPACT_ORDER = {"critical": 0, "serious": 1, "moderate": 2, "minor": 3, None: 4, "": 4}
WHERE_TO_EDIT = {
    "content": "Edit the page and change it in the page content.",
    "menu": "It is in a navigation menu (Appearance > Menus, or the Navigation block), so one change fixes every "
            "page. If your dashboard has no Appearance menu, pass this to whoever manages the site.",
    "widget": "It is in a widget (Appearance > Widgets), so one change fixes every page it appears on. If your "
              "dashboard has no Appearance menu, pass this to whoever manages the site.",
    "banner": "It is in the page's banner or header area; edit the page's banner settings.",
}

MANUAL_CHECKS = [
    ("Use only the keyboard", "Press Tab to move through the page. Can you reach every link, button and form "
     "field, see where you are at each step, and open menus without a mouse?"),
    ("Zoom to 400%", "Hold Ctrl (Cmd on a Mac) and press + until the browser shows 400%. Is everything still "
     "there, readable, without scrolling sideways? Do sections that switch between light and dark backgrounds "
     "stay readable?"),
    ("Read the headings alone", "Do the headings, read in order, describe the page? Could someone find the "
     "section they need from the headings only?"),
    ("Read the links alone", "Would each link make sense if it were the only thing you heard?"),
    ("Check the alternative text", "The checks see that text exists, not whether it is right. Does each image's "
     "text say what the image is there to tell the reader?"),
    ("Play the video", "Turn captions on. Are names and numbers right, is there punctuation, and can you tell "
     "who is speaking? Automatic captions are a draft until a person has corrected them. Is there a transcript?"),
    ("Fill in the forms", "Leave a required field empty and submit. Does the page say, in words, what went "
     "wrong and where?"),
]

LIMITS = ("Automated checks find roughly half of accessibility problems. They cannot tell whether alternative "
          "text is accurate, whether captions are right, whether a page works with a keyboard, or whether it "
          "makes sense read aloud. Passing every check here does not mean a page is accessible; it means the "
          "problems a machine can see are gone. The short manual checks in the report cover what matters most.")


# ---------------------------------------------------------------- small helpers

def plural(n, one, many=None):
    return "%d %s" % (n, one if n == 1 else (many or one + "s"))


def long_date(d):
    return "%s %d, %d" % (d.strftime("%B"), d.day, d.year)


def wave_link(url):
    return "https://wave.webaim.org/report#/" + url


class Context(object):
    """What a run needs everywhere: the merged profile and the catalog with its overrides."""

    def __init__(self, profile=None):
        self.profile = profile or {}
        self.catalog = cat.merged(self.profile)
        self.known = list(cat.KNOWN_ISSUES) + list(self.profile.get("known_issues") or [])
        self.theme_rules = set(cat.THEME_RULES) | set(self.profile.get("theme_rules") or [])
        self.required_link_text = set(cat.REQUIRED_LINK_TEXT) | {
            t.lower() for t in self.profile.get("required_link_text") or []}
        self.team = self.profile.get("team_name") or "your web team"
        self.standard = self.profile.get("standard") or {}
        self.login = web.login_pattern(self.profile)
        skip = self.profile.get("skip_path")
        self.skip = re.compile(skip, re.I) if skip else web.SKIP_PATH
        self.listing_templates = {"home", "post listing"} | set(self.profile.get("listing_templates") or [])

    def entry(self, check):
        return self.catalog.get(check) or self.catalog["axe-other"]

    def standard_label(self, check, wcag_tags=()):
        """What rule a finding breaks, shortest useful form: the organization's checkpoint
        when it has one, and the WCAG success criterion."""
        e = self.entry(check)
        parts = []
        if e.get("checkpoint") and self.standard.get("short"):
            parts.append("%s %s" % (self.standard["short"], e["checkpoint"]))
        sc = e.get("wcag") or ""
        if not sc:
            # axe tags a rule with its criterion as wcag111, wcag143 and so on.
            for t in wcag_tags or ():
                m = re.match(r"^wcag(\d)(\d)(\d+)$", t)
                if m:
                    sc = ".".join(m.groups())
                    break
        if sc:
            parts.append("WCAG %s" % sc)
        return " · ".join(parts) or (e.get("note") or "Good practice")

    def required(self, i):
        """True when the finding breaks WCAG 2.0/2.1 A or AA (what US accessibility rules cite),
        or something the organization's own standard requires."""
        e = self.entry(i["check"])
        if i["check"] == "link-generic":
            return re.sub(r"[^a-z ]+", "", (i.get("text") or "").lower()).strip() in self.required_link_text
        if "required" in e:
            return bool(e["required"])
        if any(LEGAL_WCAG.match(t) for t in i.get("wcag") or []):
            return True
        return bool(e.get("wcag")) and e["wcag"] not in WCAG22_ONLY


# ---------------------------------------------------------------- the page script

def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def audit_expression(ctx, run_only=None):
    """axe through axe-run.js, each node located, then the page checks."""
    opts = {"maxNodes": 0, "evidence": True, "resultTypes": ["violations", "incomplete"]}
    if run_only:
        opts["runOnly"] = {"type": "rule", "values": sorted(run_only)}
    return """(async () => {
var SC_PROFILE = %s;
%s
%s
%s
const a = await a11yAudit(%s);
scContrastFallback(a);
for (const group of [a.violations, a.incomplete]) for (const v of group) for (const n of v.nodes) {
  let el = null;
  if (Array.isArray(n.target) && n.target.length === 1 && typeof n.target[0] === 'string') {
    try { el = document.querySelector(n.target[0]); } catch (e) { el = null; }
  }
  if (el) {
    const loc = scLocate(el);
    n.where = loc.where; n.kind = loc.kind; n.text = scName(el).slice(0, 160);
    n.selector = scSelector(el); n.hidden = scHiddenReason(el);
  } else { n.where = 'On the page'; n.kind = 'unknown'; n.text = ''; n.selector = ''; n.hidden = ''; }
}
const nav = performance.getEntriesByType('navigation')[0];
return {axe: a, page: scPage(), status: nav ? (nav.responseStatus || 0) : 0, url: location.href};
})()""" % (json.dumps(profiles.page_config(ctx.profile)), read(AXE_RUN_JS), profiles.extra_js(ctx.profile),
           read(PAGE_CHECKS_JS), json.dumps(opts))


def overflow_expression(ctx):
    return "(() => {var SC_PROFILE = %s;\n%s\nreturn scOverflow();})()" % (
        json.dumps(profiles.page_config(ctx.profile)), read(PAGE_CHECKS_JS))


# ---------------------------------------------------------------- crawl and check

def finding_key(rule, f):
    return [(rule, f.get("selector") or ""), (rule, (f.get("html") or "")[:160])]


def candidate_keys(rec, ctx):
    """What a second load must confirm: axe violations and page checks an editor could own."""
    keys, rules = set(), set()
    for v in (rec.get("axe") or {}).get("violations", []):
        if v["id"] in ctx.theme_rules:
            continue
        for n in v["nodes"]:
            if n.get("kind") in EDITABLE_KINDS + ("unknown",):
                rules.add(v["id"])
    for f in (rec.get("page") or {}).get("findings", []):
        if f.get("kind") in EDITABLE_KINDS + ("unknown",):
            keys.add(f["check"])
    return rules, keys


def recheck_keys(result):
    out = []
    for v in (result.get("axe") or {}).get("violations", []):
        for n in v["nodes"]:
            out += [list(k) for k in finding_key(v["id"], n)]
    for f in (result.get("page") or {}).get("findings", []):
        out += [list(k) for k in finding_key(f["check"], f)]
    return out


def check_page(chrome, url, ctx, axe, first, overflow, visit=None, confirm=True, read=None, start=None):
    """One page: load, audit, measure at phone width, then load again to confirm.

    With `read` (the page addresses already checked) and `start`, a page reached through a
    redirect is named by where it ends up, a page reached with a query string by its canonical
    address, and one that ends up at a page already checked is marked `duplicate` and not
    checked again."""
    visit = visit or url
    t0 = time.time()
    rec = {"url": url, "error": "", "status": 0}
    err = chrome.navigate(visit)
    if err:
        rec["error"] = err
    else:
        try:
            chrome.evaluate(axe, isolated=True)
            res = chrome.evaluate(first, isolated=True)
            rec.update(axe=res["axe"], page=res["page"], status=res["status"], final=res["url"])
            if ctx.login.search(res["url"]):
                rec["error"] = "redirects to a sign-in page"
            elif start and not web.within_site(res["url"], start, ctx.profile.get("host_aliases")):
                # Another site's page: its problems are not this site's, and its links are not followed.
                rec.pop("axe", None)
                rec.pop("page", None)
                rec["error"] = "redirects outside the site, to %s" % res["url"][:200]
                rec["seconds"] = round(time.time() - t0, 1)
                return rec
            elif read is not None and start:
                landed = web.clean_page_url(res["url"], start, None, keep_query=True)
                # An address with a query string whose canonical link names another page of the
                # site (WordPress's ?nb=1, tracking or sort parameters) is that page, not a new one.
                canonical = ((res.get("page") or {}).get("page") or {}).get("canonical") or ""
                if landed and canonical and urllib.parse.urlsplit(landed).query:
                    named = web.clean_page_url(canonical, start, None, keep_query=True)
                    if named and named != landed:
                        landed = named
                if landed and landed != rec["url"]:
                    rec["url"], rec["asked"] = landed, url
                if landed in read:
                    rec["duplicate"] = True
                    rec["seconds"] = round(time.time() - t0, 1)
                    return rec
            chrome.viewport(320)
            time.sleep(0.6)
            rec["mobile"] = chrome.evaluate(overflow, isolated=True)
            chrome.viewport(None)
        except (RuntimeError, TimeoutError) as e:
            rec["error"] = str(e)[:300]
    if confirm and not rec["error"]:
        rules, checks = candidate_keys(rec, ctx)
        if rules or checks:
            if not chrome.navigate(visit):
                try:
                    chrome.evaluate(axe, isolated=True)
                    res2 = chrome.evaluate(audit_expression(ctx, rules or {"image-alt"}), isolated=True)
                    rec["recheck"] = recheck_keys(res2)
                except (RuntimeError, TimeoutError) as e:
                    rec["recheck_error"] = str(e)[:200]
            else:
                rec["recheck_error"] = "second load failed"
    rec["seconds"] = round(time.time() - t0, 1)
    return rec


def page_gap(args, robots, ctx):
    """Seconds between requests to the site: --delay, else the longest of one second, the
    robots.txt Crawl-delay and the profile's wait."""
    return args.delay if args.delay is not None else max(1.0, robots.delay or 0.0, float(ctx.profile.get("page_gap") or 0))


def crawl(start, args, ctx, log, robots=None):
    robots = robots or web.Robots(start, ignore=args.ignore_robots)
    gap = page_gap(args, robots, ctx)
    if args.delay is None and robots.delay and robots.delay > 1:
        log("This site's robots.txt asks automated visitors to wait %g seconds between pages, so this will "
            "take a while. If it is your own site, --delay 2 goes faster." % robots.delay)
    axe, first, overflow = read(AXE_JS), audit_expression(ctx), overflow_expression(ctx)
    queue, seen, records, skipped = [start], {start}, [], []
    checked, duplicates, variants = set(), 0, web.QueryVariants()
    if args.pages:
        with open(args.pages, encoding="utf-8") as fh:
            queue = [web.normalize_url(u, keep_query=True) for u in fh if u.strip()]
        seen = set(queue)
    run_id = str(int(time.time()))
    chrome = browser.open_browser(args.chrome, user_agent=args.user_agent)
    try:
        # The limit counts pages read; an address that fails to load is recorded but not counted.
        while queue and sum(1 for r in records if r.get("page")) < args.max_pages:
            url = queue.pop(0)
            if not robots.allowed(url):
                skipped.append(url)
                continue
            t0 = time.time()
            # --fresh adds a query string the site ignores, so a cache in front of the site
            # fetches the page again instead of serving a stored copy.
            visit = url + ("&" if "?" in url else "?") + "site-optimization=" + run_id if args.fresh else url
            rec = check_page(chrome, url, ctx, axe, first, overflow, visit=visit, read=checked, start=start)
            if rec.get("duplicate"):
                # An old address that redirects to a page already checked: one load, no record.
                duplicates += 1
                log("[-] %s is %s, already checked" % (web.page_label(url, start), web.page_label(rec["url"], start)))
                if queue:
                    time.sleep(max(0.0, gap - (time.time() - t0)))
                continue
            checked.add(rec["url"])
            seen.add(rec["url"])
            records.append(rec)
            log("[%d] %s %s%s" % (len(records), web.page_label(url, start), rec.get("status") or "",
                                  (" ERROR " + rec["error"]) if rec["error"] else ""))
            if not args.pages:
                for link in (rec.get("page") or {}).get("links", []):
                    c = web.clean_page_url(link, start, ctx.skip, keep_query=True)
                    if c and c not in seen and variants.allow(c):
                        seen.add(c)
                        queue.append(c)
            if queue:
                time.sleep(max(0.0, gap - (time.time() - t0)))
    finally:
        chrome.close()
    if skipped:
        log("%s not checked because %s." % (plural(len(skipped), "page"), robots.stay_out()))
    if duplicates:
        log("%s led to pages already checked and %s not checked again." % (
            plural(duplicates, "old address", "old addresses"), "was" if duplicates == 1 else "were"))
    return records, len(queue), skipped


# ---------------------------------------------------------------- PDFs

def pdf_facts(data):
    """Tagged (a structure tree and Marked true) and titled, read with the standard library.
    Object streams are inflated so a catalog inside a compressed stream is still found."""
    blobs = [data]
    for m in re.finditer(rb"stream\r?\n", data):
        end = data.find(b"endstream", m.end())
        if end < 0:
            break
        raw = data[m.end():end]
        if len(raw) > 8 << 20:
            continue
        try:
            blobs.append(zlib.decompress(raw))
        except zlib.error:
            try:
                blobs.append(zlib.decompressobj().decompress(raw))
            except zlib.error:
                pass
    blob = b"\n".join(blobs)
    tagged = b"/StructTreeRoot" in blob and re.search(rb"/Marked\s*true", blob) is not None
    title = re.search(rb"/Title\s*\((?!\s*\))", blob) or re.search(rb"/Title\s*<(?!\s*>)", blob) or \
        re.search(rb"<dc:title>\s*<rdf:Alt>\s*<rdf:li[^>]*>\s*[^<\s]", blob)
    return {"tagged": tagged, "title": bool(title), "encrypted": b"/Encrypt" in data}


def same_site_host(a, b, ctx):
    """True when two hosts are the same site; a profile can name pairs that are (staging and live)."""
    if a == b:
        return True
    for pair in ctx.profile.get("host_aliases") or []:
        if a.replace(pair[0], pair[1]) == b.replace(pair[0], pair[1]):
            return True
    return False


def check_pdfs(records, start, ctx, log, limit=200, max_bytes=40 << 20, gap=1.0, robots=None):
    """Download and read the site's own PDFs: on the site's host and under its folder, paced
    like the pages, and only where robots.txt allows."""
    s = urllib.parse.urlsplit(start)
    found = {}
    for rec in records:
        for d in (rec.get("page") or {}).get("docs", []):
            p = urllib.parse.urlsplit(d["href"])
            if not p.path.lower().endswith(".pdf"):
                continue
            # Only this site's files: a PDF on another site, or in another folder of the same
            # host, is not this editor's to fix.
            if not same_site_host(p.netloc, s.netloc, ctx) or not p.path.startswith(s.path):
                continue
            url = urllib.parse.urlunsplit((s.scheme, s.netloc, p.path, "", ""))
            found.setdefault(url, {"url": url, "pages": [], "text": d["text"], "where": d["where"],
                                   "kind": d["kind"], "kinds": []})
            if d.get("kind") not in found[url]["kinds"]:
                found[url]["kinds"].append(d.get("kind"))
            if rec["url"] not in found[url]["pages"]:
                found[url]["pages"].append(rec["url"])
    out, pacer = [], web.Pacer(gap)
    for i, (url, info) in enumerate(sorted(found.items())):
        if i >= limit:
            info["error"] = "not checked (more than %d PDFs)" % limit
            out.append(info)
            continue
        if robots is not None and not robots.allowed(url):
            info["error"] = "not downloaded, because %s" % robots.stay_out()
            out.append(info)
            continue
        try:
            with pacer.request(url):
                status, _final, _h, data = web.http_get(url, timeout=60, max_bytes=max_bytes)
            if status >= 400:
                info["error"] = "could not download (HTTP %s)" % status
            elif len(data) > max_bytes:
                info["error"] = "larger than %d MB, not checked" % (max_bytes >> 20)
            elif not data.startswith(b"%PDF"):
                info["error"] = "not a PDF (the address returned something else)"
            else:
                info.update(pdf_facts(data))
                # The fuller reader takes the title from the document's own properties; a
                # bookmark also has a /Title, which the quick scan above cannot tell apart.
                try:
                    from . import pdf as reader  # imported here because pdf.py imports this module
                    facts = reader.read_pdf(data)
                    if facts["readable"]:
                        info["tagged"], info["title"] = facts["tagged"], facts["has_title"]
                except Exception:  # an unusual file keeps the quick scan's answer
                    pass
        except (urllib.error.URLError, OSError, ValueError) as e:
            info["error"] = "could not download (%s)" % str(getattr(e, "reason", e))[:80]
        out.append(info)
    if out:
        log("PDFs: %d checked" % len(out))
    return out


# ---------------------------------------------------------------- decisions

def element_hint(html_snippet):
    """For an element with no text (an empty link, an unlabeled field): something to find it by."""
    m = re.search(r'\b(href|src|name|id)="([^"]{1,120})"', html_snippet)
    return "(no text; %s %s)" % (m.group(1), m.group(2)) if m else "(no text)"


def known_issue(ctx, rule, html_text):
    for k in ctx.known:
        if re.fullmatch(k["rules"], rule) and re.search(k["match"], html_text or "", re.I):
            return k.get("owner") or ctx.team, k.get("note") or ""
    return None


def item(ctx, rec, check, bucket, reason, f=None, **extra):
    e = ctx.entry(check)
    title = e["title"]
    if check == "axe-other" and f and f.get("rule"):
        title = "%s (axe: %s)" % (title, f["rule"])
    f = f or {}
    out = {"page": rec["url"], "check": check, "category": e["category"], "title": title, "bucket": bucket,
           "reason": reason, "where": f.get("where") or "", "kind": f.get("kind") or "",
           "text": f.get("text") or "", "selector": f.get("selector") or "", "html": f.get("html") or "",
           "detail": f.get("detail") or "", "fix": e.get("fix") or "", "why": e.get("why") or "",
           "ask": e.get("ask") or "", "harm": e.get("harm") or 2, "rule": f.get("rule") or check, "owner": "",
           "wcag": f.get("wcag") or [], "impact": f.get("impact") or "",
           "requirement": e.get("requirement") or "",
           "requirement_from": e.get("requirement_from") or ctx.standard.get("short") or "the standard"}
    out.update(extra)
    out["standard"] = ctx.standard_label(check, out["wcag"])
    return out


def confirmed(rec, rule, f):
    if "recheck" not in rec:
        return True  # nothing needed confirming, or the second load could not run (noted separately)
    have = {tuple(k) for k in rec["recheck"]}
    return any(k in have for k in finding_key(rule, f))


# A blank to fill in: a bracketed note that starts with an instruction or addresses the reader.
FILL_IN_BLANK = re.compile(r"\[\s*(?:insert|add|enter|type|link to|name of)\b[^\]\[]*\]|\[[^\]\[]*\byour?\b[^\]\[]*\]",
                           re.I)


def fill_in_template(f):
    """Text a page offers readers to copy ("contact [link to your ... email] by [insert date ...]")
    has two or more blanks, one of them addressed to the reader; a note an editor left unfinished
    ("[Page of videos or stories ...]") does not. Applies to the square-bracket check only."""
    if f.get("detail") != "a note in square brackets":
        return False
    blanks = FILL_IN_BLANK.findall(f.get("text") or "")
    return len(blanks) >= 2 and any(re.search(r"\byour?\b", b, re.I) for b in blanks)


def flat_selector(value):
    """axe names an element with a CSS selector, or for an element inside a shadow root with a
    list of selectors from the outer host inward; either way, one string."""
    if isinstance(value, (list, tuple)):
        return " ".join(flat_selector(v) for v in value)
    return value if isinstance(value, str) else ""


def decide_axe(ctx, rec):
    out = []
    axe = rec.get("axe") or {}
    for v in axe.get("violations", []):
        rule, check = v["id"], cat.axe_check_id(v["id"], ctx.catalog)
        for n in v["nodes"]:
            ev = n.get("evidence") or {}
            f = dict(n, rule=rule, html=n.get("html") or "", wcag=v.get("wcag") or [], impact=v.get("impact") or "")
            f["detail"] = ("contrast %s to 1, needs %s" % (ev["contrastRatio"], ev.get("expectedContrastRatio"))
                           if ev.get("contrastRatio") else "")
            if not f.get("text"):
                f["text"] = element_hint(n.get("html") or "")
            known = known_issue(ctx, rule, " ".join([n.get("html") or "", flat_selector(n.get("selector")),
                                                      flat_selector(n.get("ancestry"))]))
            if known:
                out.append(item(ctx, rec, check, TEAM, known[1], f, owner=known[0]))
            elif rule == "color-contrast" and n.get("hidden"):
                out.append(item(ctx, rec, check, DROP, "Contrast on text a visitor does not see (%s)." % n["hidden"], f))
            elif rule in ctx.theme_rules:
                out.append(item(ctx, rec, check, TEAM, "Page structure the theme provides (axe: %s)." % rule, f,
                                owner=ctx.team))
            elif n.get("kind") in ("template", "listing"):
                out.append(item(ctx, rec, check, TEAM, "In the %s, which the theme or a plugin writes and an "
                                "editor cannot change." % (n.get("where") or "page").lower(), f, owner=ctx.team))
            elif not confirmed(rec, rule, f):
                out.append(item(ctx, rec, check, DROP, "Not found again when the page was loaded a second time.", f))
            elif n.get("kind") == "unknown":
                out.append(item(ctx, rec, check, CHECK, "Outside any content area the check recognizes.", f,
                                ask="Is this part of the page something you edit, or does the theme write it?"))
            elif rule == "empty-heading" and "gsection_title" in (n.get("html") or ""):
                out.append(item(ctx, rec, check, FIX, "A Gravity Forms Section field with no title.", f,
                                fix="In the form, give the Section field a title, or delete the field if it is "
                                    "only there for spacing."))
            else:
                out.append(item(ctx, rec, check, FIX, "In %s." % (n.get("where") or "the page").lower(), f))
    # axe could not decide these, so none is reported as a failure. Text over an image in the
    # content is the one kind a person should look at.
    for v in axe.get("incomplete", []):
        if v["id"] != "color-contrast":
            continue
        reasons = {}
        for n in v["nodes"]:
            key = (n.get("evidence") or {}).get("messageKey") or "unknown"
            reasons.setdefault((key, n.get("kind") in EDITABLE_KINDS), []).append(n)
        for (key, editable), nodes in reasons.items():
            f = dict(nodes[0], rule="color-contrast", wcag=v.get("wcag") or [],
                     detail="%s, axe reason: %s" % (plural(len(nodes), "element"), key))
            if editable and key in ("bgImage", "bgGradient", "imgNode"):
                out.append(item(ctx, rec, "color-contrast", CHECK, "Text over an image or gradient, which a tool "
                                "cannot measure.", f, ask="Can you read this text easily where it sits on the image?",
                                title="Text over an image to check"))
            else:
                out.append(item(ctx, rec, "color-contrast", DROP, "axe could not measure contrast (%s); "
                                "not a finding." % key, f))
    return out


def decide_page_checks(ctx, rec):
    out = []
    for f in (rec.get("page") or {}).get("findings", []):
        check, kind = f["check"], f.get("kind")
        asks = bool(ctx.entry(check).get("ask"))
        known = known_issue(ctx, check, (f.get("html") or "") + " " + (f.get("selector") or ""))
        if known:
            out.append(item(ctx, rec, check, TEAM, known[1], f, owner=known[0]))
        elif check == "target-nav":
            out.append(item(ctx, rec, check, TEAM, "Navigation controls come from the theme.", f, owner=ctx.team))
        elif check in ("alt-empty-informational", "media-captions"):
            out.append(item(ctx, rec, check, CHECK, "A tool cannot tell what the image or video carries.", f))
        elif kind in ("template", "listing"):
            out.append(item(ctx, rec, check, TEAM, "In the %s, which the theme or a plugin writes." %
                            (f.get("where") or "page").lower(), f, owner=ctx.team))
        elif not confirmed(rec, check, f):
            out.append(item(ctx, rec, check, DROP, "Not found again when the page was loaded a second time.", f))
        elif kind == "unknown":
            out.append(item(ctx, rec, check, CHECK, "Outside any content area the check recognizes.", f,
                            ask=ctx.entry(check).get("ask") or
                            "Is this part of the page something you edit, or does the theme write it?"))
        elif asks:
            out.append(item(ctx, rec, check, CHECK, "In %s." % (f.get("where") or "the page").lower(), f))
        elif check == "placeholder" and fill_in_template(f):
            out.append(item(ctx, rec, check, CHECK, "Blanks addressed to the reader, as in text the page offers "
                            "to copy.", f, ask="Does the page tell readers to fill these blanks in themselves? "
                            "If not, it is unfinished content."))
        else:
            out.append(item(ctx, rec, check, FIX, "In %s." % (f.get("where") or "the page").lower(), f))
    # What makes the page scroll sideways at phone width.
    mob = rec.get("mobile") or {}
    for o in mob.get("offenders", []):
        f = dict(o, detail="%d px wide on a %d px screen" % (o.get("right", 0), mob.get("width", 320)))
        if o.get("kind") in EDITABLE_KINDS:
            out.append(item(ctx, rec, "mobile-overflow", FIX, "Wider than a phone screen, in %s." % o.get("where", "").lower(), f))
        else:
            out.append(item(ctx, rec, "mobile-overflow", TEAM, "Wider than a phone screen, outside the content.", f,
                            owner=ctx.team))
    # The page as a whole.
    page = rec.get("page") or {}
    content = page.get("content") or {}
    tpl = (page.get("page") or {}).get("template", "")
    if content.get("found") and content.get("textLength", 0) < 40 and not content.get("media") and \
            tpl not in ctx.listing_templates:
        out.append(item(ctx, rec, "blank-page", FIX, "Almost no text and no images in the content area.",
                        {"where": "Page content", "kind": "content", "text": content.get("sample", "")}))
    title = (page.get("page") or {}).get("title", "")
    if re.search(r"\b(old|copy|test|sample|draft|keep for records|do not use|delete me|placeholder)\b", title, re.I):
        out.append(item(ctx, rec, "page-title-old", CHECK, "The page title suggests an old, test or sample page.",
                        {"where": "Page title", "kind": "content", "text": title}))
    return out


def decide_pdfs(ctx, pdfs):
    out = []
    for p in pdfs:
        rec = {"url": p["pages"][0] if p.get("pages") else p["url"]}
        f = {"where": p.get("where", ""), "kind": p.get("kind", ""), "text": p.get("text", ""), "html": p["url"],
             "detail": "%s; linked from %s" % (p["url"], plural(len(p.get("pages") or []), "page"))}
        if p.get("error"):
            out.append(item(ctx, rec, "pdf-untagged", CHECK, "This PDF was not checked: %s." % p["error"], f,
                            pdf=p["url"], ask="Open the PDF and run your PDF editor's accessibility check.",
                            title="PDFs that could not be checked"))
        elif p.get("encrypted") and not p.get("tagged"):
            out.append(item(ctx, rec, "pdf-untagged", CHECK, "The PDF is encrypted, so its tags cannot be read.", f,
                            pdf=p["url"], ask="Open the PDF and run your PDF editor's accessibility check.",
                            title="PDFs that could not be checked"))
        elif not any(k in EDITABLE_KINDS + ("unknown",) for k in (p.get("kinds") or [p.get("kind")])):
            # Linked only from the theme or a generated listing: an editor cannot replace it.
            if not p.get("tagged"):
                out.append(item(ctx, rec, "pdf-untagged", TEAM, "No structure tree (untagged), in a file "
                                "the theme links to.", f, pdf=p["url"], owner=ctx.team))
            if not p.get("title"):
                out.append(item(ctx, rec, "pdf-no-title", TEAM, "No document title in the PDF, in a file "
                                "the theme links to.", f, pdf=p["url"], owner=ctx.team))
        else:
            if not p.get("tagged"):
                out.append(item(ctx, rec, "pdf-untagged", FIX, "No structure tree (untagged).", f, pdf=p["url"]))
            if not p.get("title"):
                out.append(item(ctx, rec, "pdf-no-title", FIX, "No document title in the PDF.", f, pdf=p["url"]))
    return out


def group_sitewide(ctx, items, pages_done):
    """One edit fixes a finding that sits in the same menu or widget on many pages. Something
    outside the content that repeats on most pages is almost certainly the theme's."""
    groups = {}
    for i in items:
        sig = (i["check"], i["rule"], i["where"], re.sub(r"\s+", " ", i["html"] or i["text"])[:200])
        groups.setdefault(sig, []).append(i)
    threshold = max(3, (pages_done + 1) // 2)
    for sig, its in groups.items():
        pages = {i["page"] for i in its}
        for i in its:
            i["group"] = "|".join(sig)
            i["group_pages"] = len(pages)
        if len(pages) >= threshold:
            for i in its:
                if i["bucket"] == FIX and i["kind"] in ("menu", "widget"):
                    i["sitewide"] = True
                elif i["bucket"] == CHECK and i["kind"] == "unknown":
                    i.update(bucket=TEAM, owner=i["owner"] or ctx.team, ask="",
                             reason="The same element on %d of %d pages, outside the content: most likely the "
                                    "theme or a plugin." % (len(pages), pages_done))
    return items


CONTACT_TEXT = re.compile(r"barrier|trouble accessing|difficulty accessing|ability to access|unable to access|"
                          r"accessibility (issue|problem|concern|request|statement|help|feedback)|"
                          r"access (this|the|our) (site|website|content)", re.I)


def decide_policy(ctx, records, start):
    """For an organization that requires one: a plain-text way to report an access barrier."""
    if not (ctx.profile.get("policy") or {}).get("accessibility_contact"):
        return []
    pages = [r for r in records if r.get("page") and "a11yContact" in r["page"]]
    # Text about accessibility next to an address is not enough: a staff listing ("Director,
    # Disability Services") is not a way to report a barrier.
    if not pages or any(r["page"]["a11yContact"].get("found") and CONTACT_TEXT.search(r["page"]["a11yContact"].get("text", ""))
                        for r in pages):
        return []
    home = next((r for r in pages if r["url"] == start), pages[0])
    return [item(ctx, home, "a11y-contact", FIX, "No page has text about accessibility or barriers with a "
                 "contact address.", {"where": "Site footer or contact page", "kind": "content"})]


def decide_overlays(ctx, records, start):
    """An accessibility overlay script, reported once for the site and to its owner."""
    pages = [r for r in records if (r.get("page") or {}).get("overlays")]
    if not pages:
        return []
    names = sorted({n for r in pages for n in r["page"]["overlays"]})
    home = next((r for r in pages if r["url"] == start), pages[0])
    return [item(ctx, home, "overlay", TEAM, "Loaded on %s." % plural(len(pages), "page"),
                 {"where": "Loaded by the site's code", "kind": "template", "text": ", ".join(names)},
                 owner="the site's owner")]


def decide_ai_text(ctx, records):
    """Text on a page written as an instruction to an AI assistant: a question for the person,
    quoted so they can see it, and never acted on."""
    out = []
    for r in records:
        for found in (r.get("page") or {}).get("aiText") or []:
            out.append(item(ctx, r, "text-for-ai", CHECK, "The page has text addressed to AI tools.",
                            {"where": found.get("where") or "On the page", "kind": "content",
                             "text": found.get("text") or ""}))
    return out


def decide(ctx, records, start, pdfs=()):
    pages_done = sum(1 for r in records if r.get("page"))
    items = []
    for r in records:
        if r.get("error"):
            continue
        items += decide_axe(ctx, r)
        items += decide_page_checks(ctx, r)
    items = group_sitewide(ctx, items, pages_done)
    items += decide_overlays(ctx, records, start)
    items += decide_ai_text(ctx, records)
    items += decide_pdfs(ctx, pdfs)
    items += decide_policy(ctx, records, start)
    for i in items:
        i["required"] = ctx.required(i)
    return items


# ---------------------------------------------------------------- ranking and grouping

def issues(items, bucket, required=None):
    """Items of one bucket grouped by issue title and ranked: what harms people most, on the
    most pages, first. axe's own impact rating breaks ties."""
    out = {}
    for i in items:
        if i["bucket"] != bucket or (required is not None and bool(i.get("required")) != required):
            continue
        g = out.setdefault(i["title"], {"title": i["title"], "check": i["check"], "category": i["category"],
                                         "standard": i["standard"], "harm": i["harm"], "why": i["why"],
                                         "fix": i["fix"], "ask": i.get("ask") or "", "items": [], "pages": [],
                                         "owner": i.get("owner") or "", "impact": i.get("impact") or "",
                                         "requirement": i.get("requirement") or "",
                                         "requirement_from": i.get("requirement_from") or ""})
        g["items"].append(i)
        if i["page"] not in g["pages"]:
            g["pages"].append(i["page"])
        if IMPACT_ORDER.get(i.get("impact"), 4) < IMPACT_ORDER.get(g["impact"], 4):
            g["impact"] = i["impact"]
    for g in out.values():
        g["score"] = HARM_WEIGHT.get(g["harm"], 3) * len(g["pages"])
    return sorted(out.values(), key=lambda g: (-g["score"], g["harm"], IMPACT_ORDER.get(g["impact"], 4), g["title"]))


def practice_issues(items):
    """Worth fixing, beyond the standard, leaving out the reading-ease suggestions."""
    return [g for g in issues(items, FIX, False) if g["category"] != cat.READING]


def reading_issues(items):
    return [g for g in issues(items, FIX, False) if g["category"] == cat.READING]


def edit_hint(group):
    team = [i for i in group["items"] if i.get("bucket") == TEAM and i.get("reason")]
    if team:
        return "%s Pass it to %s; editing a page will not change it." % (
            team[0]["reason"], team[0].get("owner") or "whoever maintains the site")
    kinds = {i["kind"] for i in group["items"]}
    if any(i.get("sitewide") for i in group["items"]):
        kind = next(i["kind"] for i in group["items"] if i.get("sitewide"))
        rest = sum(1 for i in group["items"] if not i.get("sitewide"))
        more = " %s in the content of a single page; edit that page." % (
            "One more is" if rest == 1 else "%d more are" % rest) if rest else ""
        return WHERE_TO_EDIT[kind] + more
    if len(kinds) == 1 and next(iter(kinds)) in WHERE_TO_EDIT:
        return WHERE_TO_EDIT[next(iter(kinds))]
    return ""


def counts(items):
    return {"fix_required": sum(1 for i in items if i["bucket"] == FIX and i.get("required")),
            "fix_practice": sum(1 for i in items if i["bucket"] == FIX and not i.get("required")
                                and i["category"] != cat.READING),
            "reading": sum(1 for i in items if i["bucket"] == FIX and i["category"] == cat.READING),
            "check": sum(1 for i in items if i["bucket"] == CHECK),
            "team": sum(1 for i in items if i["bucket"] == TEAM),
            "dropped": sum(1 for i in items if i["bucket"] == DROP)}


# ---------------------------------------------------------------- the report a person reads

CSS = """
body{font:1rem/1.55 system-ui,-apple-system,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;color:#1b1b1b;background:#fff;
max-width:60rem;margin:0 auto;padding:1.5rem}
h1{font-size:1.9rem;line-height:1.2;margin:0 0 .5rem}h2{font-size:1.45rem;margin:2.5rem 0 .5rem;border-top:2px solid #1b1b1b;padding-top:1rem}
h3{font-size:1.15rem;margin:1.75rem 0 .25rem}a{color:#0b4f9e}a:focus,summary:focus{outline:3px solid #0b4f9e;outline-offset:2px}
.meta{color:#444}.tag{display:inline-block;border:1px solid #555;border-radius:.25rem;padding:0 .4rem;font-size:.85rem;margin-right:.35rem}
table{border-collapse:collapse;width:100%;margin:.5rem 0 1rem}th,td{border:1px solid #767676;padding:.35rem .5rem;text-align:left;vertical-align:top}
th{background:#eef2f7}caption{text-align:left;font-weight:600;padding:.25rem 0}code{background:#f1f1f1;padding:0 .2rem;word-break:break-word}
.box{border-left:.3rem solid #0b4f9e;background:#f3f7fc;padding:.75rem 1rem;margin:1rem 0}ul{padding-left:1.25rem}
.skip{position:absolute;left:-999px}.skip:focus{left:1rem;top:1rem;background:#fff;padding:.5rem}
@media print{a{color:#000}h2{break-before:auto}}
"""


def _a(url, text=None):
    return '<a href="%s">%s</a>' % (escape(url, quote=True), escape(text or url))


def _issue_html(g, site, level=3, max_examples=5):
    h = ["<h%d>%s</h%d>" % (level, escape(g["title"]), level)]
    tags = [g["standard"], HARM_LABEL.get(g["harm"], ""), "%s, %s" % (plural(len(g["items"]), "place"),
                                                                    plural(len(g["pages"]), "page"))]
    h.append("<p>%s</p>" % "".join('<span class="tag">%s</span>' % escape(t) for t in tags if t))
    if g["ask"]:
        h.append("<p><strong>Question:</strong> %s</p>" % escape(g["ask"]))
    if g["why"]:
        h.append("<p><strong>Why it matters:</strong> %s</p>" % escape(g["why"]))
    if g.get("requirement"):
        h.append("<p><strong>What %s says:</strong> \u201c%s\u201d</p>" % (
            escape(g.get("requirement_from") or "the standard"), escape(g["requirement"])))
    if g["fix"]:
        h.append("<p><strong>%s:</strong> %s %s</p>" % ("If so" if g["ask"] else "How to fix it", escape(g["fix"]),
                                                       escape(edit_hint(g))))
    rows, seen = [], set()
    for i in g["items"]:
        key = (i["page"], i["text"] or i["detail"]) if not i.get("sitewide") else ("*", i["group"])
        if key in seen:
            continue
        seen.add(key)
        page = "Every page (shown once)" if i.get("sitewide") else _a(i["page"], web.page_label(i["page"], site))
        rows.append("<tr><td>%s</td><td>%s</td><td>%s</td></tr>" % (
            page, escape(i["where"] or "On the page"),
            escape((i["text"] or i["detail"] or "")[:200]) + (" <span class=\"meta\">(%s)</span>" % escape(i["detail"])
                                                                if i["text"] and i["detail"] else "")))
    shown = rows[:max_examples]
    h.append('<table><caption>Where it is%s</caption><thead><tr><th scope="col">Page</th><th scope="col">Part of '
             'the page</th><th scope="col">Look for</th></tr></thead><tbody>%s</tbody></table>' % (
                 " (first %d of %d; the workbook lists them all)" % (len(shown), len(rows)) if len(rows) > len(shown) else "",
                 "".join(shown)))
    return "\n".join(h)


def report_html(ctx, site, items, records, pdfs, summary):
    c = counts(items)
    req, practice, reading = issues(items, FIX, True), practice_issues(items), reading_issues(items)
    asks, team = issues(items, CHECK), issues(items, TEAM)
    std = ctx.standard
    title = "Site checkup: %s" % site
    H = ['<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,'
         'initial-scale=1"><title>%s</title><style>%s</style></head><body>' % (escape(title), CSS),
         '<a class="skip" href="#fix">Skip to what to fix</a><main>',
         "<h1>Site checkup</h1>",
         '<p class="meta">%s<br>Checked %s: %s, as a visitor who is not signed in.%s</p>' % (
             _a(site), long_date(summary["date"]), plural(summary["pages"], "page"),
             " %s could not be loaded." % plural(summary["errors"], "page") if summary["errors"] else "")]
    if summary.get("left"):
        H.append('<p class="box">The check stopped at its limit of %d pages. %s were found but not checked. Run it '
                 'again with a higher limit to cover them.</p>' % (summary["max_pages"], plural(summary["left"], "more page")))
    H.append("<h2>In short</h2><ul>")
    H.append("<li><strong>%s</strong> to fix that %s.</li>" % (
        plural(len(req), "kind of problem", "kinds of problem"),
        "break %s or WCAG 2.1 AA" % escape(std["short"]) if std.get("short") else "break WCAG 2.1 AA, the standard US accessibility rules use"))
    H.append("<li><strong>%s</strong> worth fixing that go beyond that standard.</li>" % plural(len(practice), "more kind", "more kinds"))
    if reading:
        H.append("<li><strong>%s</strong> that would make the text easier to read. These are advice, not "
                 "requirements.</li>" % plural(len(reading), "suggestion"))
    H.append("<li><strong>%s</strong> only a person can answer.</li>" % plural(len(asks), "question"))
    H.append("<li><strong>%s</strong> for %s, because they come from the theme or a plugin and cannot be fixed "
             "by editing a page.</li>" % (plural(len(team), "item"), escape(ctx.team)))
    H.append("</ul>")
    H.append('<p class="box"><strong>What this cannot tell you.</strong> %s</p>' % escape(LIMITS))

    H.append('<h2 id="fix">Fix these first</h2>')
    if req:
        H.append("<p>Most harmful and most widespread first. Each was found twice, on two separate loads of the page.</p>")
        H += [_issue_html(g, site) for g in req]
    else:
        H.append("<p>The automated checks found nothing in your content that breaks the standard.</p>")

    H.append("<h2>Worth fixing</h2>")
    if practice:
        H.append("<p>These are not failures of WCAG 2.1 AA%s, but each one makes the site harder to use for "
                 "someone.</p>" % (" or %s" % escape(std["short"]) if std.get("short") else ""))
        H += [_issue_html(g, site) for g in practice]
    else:
        H.append("<p>Nothing further was found.</p>")

    if reading:
        H.append("<h2>Easier to read</h2><p>No accessibility standard requires these. They are what readers "
                 "with dyslexia, low vision and cognitive disabilities ask writers for, and they help everyone "
                 "reading on a phone.</p>")
        H += [_issue_html(g, site) for g in reading]

    H.append("<h2>Questions only a person can answer</h2>")
    if asks:
        H.append("<p>A tool cannot decide these. Look at each one and answer the question.</p>")
        H += [_issue_html(g, site) for g in asks]
    else:
        H.append("<p>None.</p>")

    H.append("<h2>Check these yourself</h2><p>Ten minutes on your most-visited page finds problems no tool can.</p><ol>")
    H += ["<li><strong>%s.</strong> %s</li>" % (escape(a), escape(b)) for a, b in MANUAL_CHECKS]
    H.append("</ol>")

    H.append("<h2>For %s</h2>" % escape(ctx.team))
    if team:
        H.append("<p>These come from the site's theme or a plugin. Editing a page will not fix them. Pass this "
                 "list on; each is listed once however many pages it is on.</p>")
        H.append('<table><caption>Theme and plugin items</caption><thead><tr><th scope="col">Issue</th><th scope="col">'
                 'Standard</th><th scope="col">Pages</th><th scope="col">Example</th><th scope="col">Note</th></tr></thead><tbody>')
        for g in team:
            i = g["items"][0]
            H.append("<tr><td>%s</td><td>%s</td><td>%d</td><td>%s<br><code>%s</code></td><td>%s</td></tr>" % (
                escape(g["title"]), escape(g["standard"]), len(g["pages"]), _a(i["page"], web.page_label(i["page"], site)),
                escape((i["selector"] or i["html"])[:160]), escape(i["reason"])))
        H.append("</tbody></table>")
    else:
        H.append("<p>Nothing.</p>")

    H.append("<h2>About this report</h2><ul>")
    if std.get("name"):
        H.append("<li>Standard: %s.</li>" % (_a(std["url"], std["name"]) if std.get("url") else escape(std["name"])))
    for link in ctx.profile.get("links") or []:
        H.append("<li>%s</li>" % _a(link["url"], link["label"]))
    H.append("<li>Each page was checked with axe-core and with checks for common content mistakes, at desktop "
             "and phone width. %s dropped because %s not there on a second load or %s on text a visitor "
             "never sees.</li>" % (plural(c["dropped"], "result was", "results were"),
                                    "it was" if c["dropped"] == 1 else "they were",
                                    "was" if c["dropped"] == 1 else "were"))
    H.append("<li>The workbook saved beside this report lists every item page by page. The WAVE link on each "
             "row opens that page in WebAIM's WAVE checker, which marks the problems on the page itself.</li>")
    H.append("<li>Made with %s %s.</li>" % (_a(PROJECT_URL, "site-optimization"), VERSION))
    H.append("</ul></main></body></html>")
    return "\n".join(H)


def workbook_sheets(ctx, site, items, records, pdfs, summary):
    T = [Styled("Site checkup", TITLE), Link(site),
         "Checked %s: %s, as a visitor who is not signed in." % (long_date(summary["date"]), plural(summary["pages"], "page")),
         "", Styled("How to use this workbook", BOLD),
         "1. Start with the tab \"Fix first\". Rows are ordered so the most harmful, most widespread problems come first.",
         "2. Click the page to open it, and look in the part of the page the row names.",
         "3. Find the words in \"Look for\" (Ctrl+F, or Cmd+F on a Mac).",
         "4. Sign in to your site and make the change \"How to fix it\" describes.",
         "5. The WAVE link opens the page in WebAIM's WAVE checker, which marks the problems on the page.",
         "", Styled("What this cannot tell you", BOLD), LIMITS]

    def page_rows(sel):
        rows = []
        order = {g["title"]: n for n, g in enumerate(sel)}
        flat = [i for g in sel for i in g["items"]]
        seen = set()
        for i in sorted(flat, key=lambda i: (order[i["title"]], web.page_label(i["page"], site) != "Home page",
                                             web.page_label(i["page"], site), i["where"])):
            if i.get("sitewide"):
                if i["group"] in seen:
                    continue
                seen.add(i["group"])
            rows.append([i["title"], "Every page (%d): fix once" % i["group_pages"] if i.get("sitewide")
                         else Link(i["page"], web.page_label(i["page"], site)), i["where"] or "On the page",
                         i["text"] or i["detail"], i["detail"] if i["text"] else "", i["standard"],
                         HARM_LABEL.get(i["harm"], ""), i["fix"],
                         Link(i["pdf"], "Open the PDF") if i.get("pdf") else Link(wave_link(i["page"]), "Open in WAVE")])
        return rows

    head = ["Problem", "Page", "Part of the page", "Look for", "Detail", "Standard", "How serious", "How to fix it", "See it"]
    widths = [34, 34, 22, 40, 26, 16, 16, 60, 14]
    sheets = [("Start here", None, [[t] for t in T], [110])]
    for name, sel in (("Fix first", issues(items, FIX, True)), ("Worth fixing", practice_issues(items)),
                      ("Easier to read", reading_issues(items))):
        rows = page_rows(sel)
        if rows:
            sheets.append((name, head, rows, widths))
    asks = issues(items, CHECK)
    if asks:
        sheets.append(("Questions for you", ["Question", "About", "Page", "Part of the page", "Look for", "If so"],
                       [[i["ask"] or g["ask"], i["title"], Link(i["page"], web.page_label(i["page"], site)), i["where"],
                         i["text"] or i["detail"], i["fix"]] for g in asks for i in g["items"]],
                       [50, 30, 34, 22, 40, 60]))
    team = issues(items, TEAM)
    if team:
        sheets.append(("For your web team", ["Issue", "Standard", "Pages", "Note", "Example page", "Element", "HTML"],
                       [[g["title"], g["standard"], len(g["pages"]), g["items"][0]["reason"],
                         Link(g["items"][0]["page"], web.page_label(g["items"][0]["page"], site)),
                         g["items"][0]["selector"], g["items"][0]["html"][:400]] for g in team],
                       [34, 16, 8, 60, 34, 40, 60]))
    sheets.append(("Pages checked", ["Page", "Result", "Problem loading it", "Seconds"],
                   [[Link(r["url"], web.page_label(r["url"], site)), r.get("status") or "", r.get("error") or "",
                     r.get("seconds", "")] for r in records], [50, 10, 50, 10]))
    if pdfs:
        sheets.append(("PDFs checked", ["PDF", "Tagged", "Has a title", "Problem checking it", "Linked from"],
                       [[Link(p["url"], p["url"].rsplit("/", 1)[-1]), p.get("tagged", ""), p.get("title", ""),
                         p.get("error", ""), plural(len(p.get("pages") or []), "page")] for p in pdfs],
                       [50, 10, 12, 40, 14]))
    return sheets


def findings_json(ctx, site, items, records, pdfs, summary):
    def group(g):
        return {"title": g["title"], "check": g["check"], "standard": g["standard"], "harm": g["harm"],
                "score": g["score"], "pages": len(g["pages"]), "places": len(g["items"]), "why": g["why"],
                "fix": g["fix"], "ask": g["ask"], "requirement": g.get("requirement") or "",
                "where_to_edit": edit_hint(g), "parts": sorted({i["where"] for i in g["items"] if i.get("where")}),
                "example_pages": g["pages"][:5]}
    keep = ("page", "check", "title", "bucket", "required", "standard", "harm", "where", "kind", "text", "detail",
            "selector", "html", "fix", "ask", "reason", "owner", "rule", "sitewide", "group_pages", "pdf")
    return {"tool": "site-optimization", "version": VERSION, "site": site, "date": summary["date"].isoformat(),
            "profile": ctx.profile.get("_names") or [], "pages_checked": summary["pages"],
            "pages_failed": summary["errors"], "pages_not_reached": summary.get("left", 0),
            "counts": counts(items), "limits": LIMITS,
            "text_for_ai": [{"page": i["page"], "where": i["where"], "text": i["text"]}
                            for i in items if i["check"] == "text-for-ai"],
            "fix_first": [group(g) for g in issues(items, FIX, True)],
            "worth_fixing": [group(g) for g in practice_issues(items)],
            "easier_reading": [group(g) for g in reading_issues(items)],
            "questions": [group(g) for g in issues(items, CHECK)],
            "web_team": [group(g) for g in issues(items, TEAM)],
            "items": [{k: i[k] for k in keep if k in i} for i in items if i["bucket"] != DROP]}


def write_reports(ctx, site, records, items, pdfs, summary, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    slug, day = web.site_slug(site), summary["date"].isoformat()
    paths = {"report": os.path.join(out_dir, "%s-checkup-%s.html" % (slug, day)),
             "workbook": os.path.join(out_dir, "%s-checkup-%s.xlsx" % (slug, day)),
             "findings": os.path.join(out_dir, "findings.json"),
             "items": os.path.join(out_dir, "items.jsonl")}
    with open(paths["report"], "w", encoding="utf-8") as fh:
        fh.write(report_html(ctx, site, items, records, pdfs, summary))
    write_xlsx(paths["workbook"], workbook_sheets(ctx, site, items, records, pdfs, summary),
               title="Site checkup: %s" % site)
    # Every single occurrence goes in its own file, one to a line, so the summary stays small
    # enough to read whole however large the site is and one page's lines can be searched for.
    found = findings_json(ctx, site, items, records, pdfs, summary)
    with open(paths["items"], "w", encoding="utf-8") as fh:
        for item in found.pop("items"):
            fh.write(json.dumps(item) + "\n")
    found["items_file"] = os.path.basename(paths["items"])
    with open(paths["findings"], "w", encoding="utf-8") as fh:
        json.dump(found, fh, indent=1)
    return paths


# ---------------------------------------------------------------- saved results

def save_records(path, records, pdfs, meta):
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(json.dumps({"meta": meta, "pdfs": pdfs}) + "\n")
        for r in records:
            fh.write(json.dumps(r) + "\n")


def load_records(path):
    with open(path, encoding="utf-8") as fh:
        lines = [json.loads(line) for line in fh if line.strip()]
    return lines[1:], lines[0].get("pdfs", []), lines[0]["meta"]


def report(ctx, site, records, pdfs, meta, out_dir, log):
    items = decide(ctx, records, site, pdfs)
    summary = {"date": datetime.date.fromisoformat(meta["date"]), "pages": sum(1 for r in records if r.get("page")),
               "errors": sum(1 for r in records if r.get("error")), "left": meta.get("left", 0),
               "max_pages": meta.get("max_pages", 0)}
    paths = write_reports(ctx, site, records, items, pdfs, summary, out_dir)
    c = counts(items)
    log("")
    log("Pages checked: %d (%d could not be loaded)" % (summary["pages"], summary["errors"]))
    log("To fix, required: %d   worth fixing: %d   questions for a person: %d   for the web team: %d   dropped: %d"
        % (c["fix_required"], c["fix_practice"], c["check"], c["team"], c["dropped"]))
    planted = sorted({i["page"] for i in items if i["check"] == "text-for-ai"})
    if planted:
        log("Text written as an instruction to an AI assistant is on %s. It was not acted on. Tell the person "
            "which page and what it says: %s" % (plural(len(planted), "page"), ", ".join(planted[:5])))
    log("Report:   " + paths["report"])
    log("Workbook: " + paths["workbook"])
    log("Data:     " + paths["findings"])
    log("Items:    " + paths["items"])
    return paths, items


# ---------------------------------------------------------------- commands

def _context(args, site=None):
    return Context(profiles.load(args.profile, site))


def cmd_preflight(args):
    site = web.normalize_url(args.url)
    ctx = _context(args, site)
    path = browser.find_chrome(args.chrome)
    print("Browser: %s" % ("%s found" % browser.browser_name(path) if path else
                           "none found. Install Google Chrome (https://www.google.com/chrome/)."))
    ok, why = web.probe(site, ctx.profile)
    print("Site:    %s" % why)
    if ok:
        print("Pace:    %s" % web.robots_pace(web.Robots(site), per_page=4.0, faster=2)[1])
    if ctx.profile.get("_names"):
        print("Profile: %s" % ", ".join(ctx.profile["_names"]))
    return 0 if (path and ok) else 1


def cmd_doctor(args):
    from . import doctor
    return doctor.run(args.url, args.chrome)


def cmd_scan(args):
    site = web.normalize_url(args.url)
    ctx = _context(args, site)
    log = (lambda m: None) if args.quiet else (lambda m: print(m, flush=True))
    ok, why = web.probe(site, ctx.profile)
    if not ok:
        sys.exit(why)
    out_dir = args.out or run_folder("checkups", "%s-%s" % (web.site_slug(site), datetime.date.today().isoformat()))
    os.makedirs(out_dir, exist_ok=True)
    log("Checking %s, up to %d pages" % (site, args.max_pages))
    robots = web.Robots(site, ignore=args.ignore_robots)
    records, left, skipped = crawl(site, args, ctx, log, robots=robots)
    pdfs = [] if args.no_pdfs else check_pdfs(records, site, ctx, log, gap=page_gap(args, robots, ctx), robots=robots)
    meta = {"site": site, "date": datetime.date.today().isoformat(), "left": left, "max_pages": args.max_pages,
            "profile": ctx.profile.get("_names") or [], "robots_skipped": skipped, "version": VERSION}
    save_records(os.path.join(out_dir, "pages.jsonl"), records, pdfs, meta)
    if left:
        log("Stopped at %d pages with %d more found; raise --max-pages to cover them." % (args.max_pages, left))
    report(ctx, site, records, pdfs, meta, out_dir, log)
    return 0


def cmd_page(args):
    """One page, for the page-check skill: decided findings and what a person should look at."""
    url = args.url
    if os.path.isfile(url):
        url = pathlib.Path(url).resolve().as_uri()
    elif "://" not in url:
        url = "https://" + url
    ctx = _context(args, url if url.startswith("http") else None)
    chrome = browser.open_browser(args.chrome, user_agent=args.user_agent)
    try:
        rec = check_page(chrome, url, ctx, read(AXE_JS), audit_expression(ctx), overflow_expression(ctx),
                         confirm=not args.once)
    finally:
        chrome.close()
    if rec["error"]:
        sys.exit("The page could not be checked: %s" % rec["error"])
    # Whether the site publishes an accessibility contact is a question about the whole site,
    # so one page is not asked it.
    items = [i for i in decide(ctx, [rec], url) if i["check"] != "a11y-contact"]
    out = findings_json(ctx, url, items, [rec], [], {"date": datetime.date.today(), "pages": 1, "errors": 0})
    out["page"] = (rec.get("page") or {}).get("page")
    out["needs_look"] = (rec.get("axe") or {}).get("needsLook", [])[:60]
    out["manual_checks"] = [{"check": a, "how": b} for a, b in MANUAL_CHECKS]
    text = json.dumps(out, indent=1)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(text)
        print(args.out)
    else:
        print(text)
    return 0


def cmd_reduce(args):
    path = os.path.join(args.dir, "pages.jsonl") if os.path.isdir(args.dir) else args.dir
    records, pdfs, meta = load_records(path)
    if args.profile is None and meta.get("profile"):
        args.profile = meta["profile"]
    ctx = _context(args, meta["site"])
    report(ctx, meta["site"], records, pdfs, meta, args.out or os.path.dirname(os.path.abspath(path)), print)
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="checkup", description="Check a website's pages for accessibility and "
                                 "content problems an editor can fix.")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p, url=True):
        if url:
            p.add_argument("url")
        p.add_argument("--profile", action="append", help="an organization profile by name or path; repeat to "
                       "layer several; \"none\" turns off the automatic choice")
        p.add_argument("--chrome", help="path to Chrome, Edge or Chromium if it is not found automatically")
        p.add_argument("--user-agent", help=argparse.SUPPRESS)

    p = sub.add_parser("doctor", help="check that this computer has what the skills need")
    p.add_argument("url", nargs="?", help="a site address, to also check that it can be reached")
    p.add_argument("--chrome", help="path to Chrome, Edge or Chromium if it is not found automatically")
    p.set_defaults(fn=cmd_doctor)

    p = sub.add_parser("preflight", help="check that a browser is installed and the site loads for a visitor")
    common(p)
    p.set_defaults(fn=cmd_preflight)

    p = sub.add_parser("scan", help="check a whole site and write the report")
    common(p)
    p.add_argument("--max-pages", type=int, default=150)
    p.add_argument("--pages", help="a text file of page addresses to check instead of following links")
    p.add_argument("--out", help="folder for the report (default: Documents/site-optimization/checkups/<site>-<date>)")
    p.add_argument("--delay", type=float, default=None, help="seconds between pages (default: 1, or what the "
                   "site's robots.txt asks for)")
    p.add_argument("--ignore-robots", action="store_true", help="check pages robots.txt asks robots to skip; "
                   "for your own site only")
    p.add_argument("--fresh", action="store_true", help="ask for uncached copies of each page")
    p.add_argument("--no-pdfs", action="store_true", help="skip the PDF checks")
    p.add_argument("--quiet", action="store_true")
    p.set_defaults(fn=cmd_scan)

    p = sub.add_parser("page", help="check one page (an address or a local HTML file) and print the findings")
    common(p)
    p.add_argument("--once", action="store_true", help="skip the confirming second load")
    p.add_argument("--out", help="write the JSON here instead of printing it")
    p.set_defaults(fn=cmd_page)

    p = sub.add_parser("reduce", help="write the report again from saved results")
    p.add_argument("dir")
    p.add_argument("--out")
    common(p, url=False)
    p.set_defaults(fn=cmd_reduce)

    args = ap.parse_args(argv)
    return args.fn(args)
