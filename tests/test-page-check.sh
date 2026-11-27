#!/usr/bin/env bash
# The page-check skill: one page, or a draft before it is published.
#
# What this pins:
#   - The markup checks find each seeded defect in classic-editor HTML and in block-editor
#     markup, and a clean draft produces nothing to fix and nothing to ask.
#   - Whether a table should be a table is decided before its header cells are looked at. A
#     table that should not be one gets that finding and no "add header cells" finding, from
#     the markup pass or from the browser pass.
#   - Nothing in a draft runs or reaches the network. A local server on 127.0.0.1 stands in
#     for the internet and must see no request; the same server must see one from a page that
#     is not wrapped, which proves the test can tell.
#   - With no browser installed, a draft is still checked from its markup and the result says
#     what was skipped.
#   - SKILL.md keeps its frontmatter and never claims a page conforms.
#
# The browser parts are skipped, with a line saying so, when SKIP_BROWSER=1 is set or no
# Chrome, Edge or Chromium is installed. No request leaves this computer.
set -uo pipefail
# Keep every request on this computer: the test pages embed things from real hosts on purpose,
# and anything that is not a loopback address is sent to a closed port.
export SITE_OPTIMIZATION_CHROME_FLAGS="${SITE_OPTIMIZATION_CHROME_FLAGS:-} --proxy-server=http://127.0.0.1:9"
DIR="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$DIR/.." && pwd)"
[ -f "$ROOT/lib/sclib/content.py" ] || { echo "  FAIL lib/sclib/content.py missing"; exit 1; }
[ -f "$ROOT/skills/page-check/scripts/page_check.py" ] || { echo "  FAIL page_check.py missing"; exit 1; }
PYTHON="${PYTHON:-python3}"

"$PYTHON" - "$ROOT" <<'PY'
import http.server, json, os, re, subprocess, sys, tempfile, threading

ROOT = sys.argv[1]
sys.path.insert(0, os.path.join(ROOT, "lib"))
from sclib import catalog, checkup, content
from sclib import chrome as browser

SKILL = os.path.join(ROOT, "skills", "page-check")
SCRIPT = os.path.join(SKILL, "scripts", "page_check.py")
FIX = os.path.join(ROOT, "tests", "fixtures", "page-check")
EVAL = os.path.join(SKILL, "evals", "fixtures")
LISTS = ("fix_first", "worth_fixing", "easier_reading", "questions", "web_team")
bad = 0


def check(cond, msg):
    global bad
    if not cond:
        print("  FAIL " + msg)
        bad += 1
    return cond


def read(*parts):
    with open(os.path.join(*parts), encoding="utf-8") as fh:
        return fh.read()


def ids(findings):
    return {f["check"] for f in findings}


def run(*args, stdin=None):
    r = subprocess.run([sys.executable, SCRIPT] + list(args), input=stdin, capture_output=True, timeout=110)
    try:
        return r.returncode, json.loads(r.stdout.decode("utf-8")), r.stderr.decode("utf-8", "replace")
    except ValueError:
        return r.returncode, None, r.stderr.decode("utf-8", "replace") + r.stdout.decode("utf-8", "replace")[:300]


def by_check(result):
    out = {}
    for i in result.get("items") or []:
        out.setdefault(i["check"], []).append(i)
    return out


# ------------------------------------------------------------------ the markup pass, offline

# A two-column table with row headers and no row of column headings is a list of pairs. It
# gets that one finding and nothing about captions, header cells or scope: telling someone to
# add scope to a table that should not be a table invites the wrong repair.
pairs = """<table><tr><th scope="row">days</th><td>Capped at 365</td></tr>
<tr><th scope="row">limit</th><td>Capped at 100</td></tr></table>"""
got = ids(content.audit(pairs))
check("table-pairs" in got, "a two-column table with no column headings is not reported as table-pairs: %s" % got)
for wrong in ("table-no-caption", "table-no-headers", "th-no-scope"):
    check(wrong not in got, "%s reported on a table that should not be a table" % wrong)

# A real data table (caption, column headings, row headings with scope) produces nothing.
data = """<table><caption>Parameters</caption><thead><tr>
<th scope="col">Parameter</th><th scope="col">Type</th><th scope="col">Notes</th></tr></thead>
<tbody><tr><th scope="row">days</th><td>int</td><td>Capped at 365</td></tr></tbody></table>"""
check(content.audit(data) == [], "a well-formed data table produced findings: %s" % ids(content.audit(data)))

# Two columns with a header row is a grid, in either way of writing the header row.
for head in ("<thead><tr><th>Day</th><th>Hours</th></tr></thead>", "<tr><th>Day</th><th>Hours</th></tr>"):
    grid = "<table>%s<tr><td>Monday</td><td>9 to 5</td></tr><tr><td>Friday</td><td>9 to 1</td></tr></table>" % head
    check("table-pairs" not in ids(content.audit(grid)), "a two-column table with a header row was called a list of pairs")

one = content.audit("<table><tr><td>Form A</td></tr><tr><td>Form B</td></tr><tr><td>Form C</td></tr></table>")
check(ids(one) == {"table-layout"}, "a one-column table should be table-layout and nothing else: %s" % ids(one))
check(one and not one[0]["in_browser"], "the one-column finding must survive when the browser pass runs")

nested = content.audit("<table><tr><td><table><tr><th>A</th><th>B</th></tr><tr><td>1</td><td>2</td></tr></table></td>"
                       "<td><p>Side text</p><p>More</p></td></tr></table>")
check("table-layout" in ids(nested), "a table holding blocks and another table is not reported as layout")

check("image-alt" in ids(content.audit('<img src="a.png">')), "an image with no alt is not image-alt")
check("image-alt" not in ids(content.audit('<img src="a.png" alt="A chart of enrollment by year">')),
      "an image with alternative text was reported as having none")
check(ids(content.audit('<img src="rule.png" alt="">')) == {"alt-empty-informational"},
      "an image with empty alt should raise the decoration question")
check(content.audit('<img src="rule.png" alt="" role="presentation">') == [],
      "an image explicitly marked as presentation should raise nothing")
check("alt-filename" in ids(content.audit('<img src="/f/DSC_0042.jpg" alt="DSC_0042.jpg">')), "file-name alt not found")
check("alt-image-of" in ids(content.audit('<img src="/f/a.jpg" alt="Image of the dean">')), "\"image of\" alt not found")

check("read-italics" in ids(content.audit("<p><em>" + "word " * 60 + "</em></p>")), "a long italic passage is not found")
check("read-italics" not in ids(content.audit("<p>The <em>Journal of Botany</em> is in the library.</p>")),
      "a short italic title was reported")
check("heading-order" in ids(content.audit("<h2>a</h2><h4>b</h4>")), "h2 to h4 is not a skipped level")
check("heading-order" in ids(content.audit("<h3>Fees</h3><p>Text</p>")),
      "content that starts at Heading 3 skips a level, because the page title is the Heading 1")
check(content.audit("<h2>a</h2><h3>b</h3><h2>c</h2>") == [], "a correct outline produced findings")
check("heading-h1-in-content" in ids(content.audit("<h1>Welcome</h1>")), "an h1 in the content is not found")
check("empty-heading" in ids(content.audit("<h2> </h2>")), "an empty heading is not found")
check("link-generic" in ids(content.audit('<a href="/x">click here</a>')), "\"click here\" is not link-generic")
check("link-generic" not in ids(content.audit('<a href="/x">Apply for housing</a>')), "a descriptive link was reported")
check("link-url" in ids(content.audit('<a href="https://example.org/a/b/c/d/e">https://example.org/a/b/c/d/e</a>')),
      "a web address as link text is not found")
check("link-name" in ids(content.audit('<a href="/x"></a>')), "an empty link is not found")
check("link-name" not in ids(content.audit('<a href="/x"><img src="a.png" alt="Laptop loans"></a>')),
      "a link named by its image was reported as empty")
check("color-only-instruction" in ids(content.audit("<p>Press the green button to continue.</p>")),
      "an instruction that names a control by color is not found")
check("long-unbroken-text" in ids(content.audit("<p>Run <code>" + "x" * 70 + "</code></p>")), "a long unbroken string is not found")
check("frame-title" in ids(content.audit('<iframe src="https://example.org/map"></iframe>')), "an untitled frame is not found")
check("media-autoplay" in ids(content.audit('<video autoplay controls src="a.mp4"></video>')), "autoplay with sound is not found")
# A silent background video is not exempt: it needs a way to pause, so it is reported too.
check("motion-background" in ids(content.audit('<video autoplay muted loop src="a.mp4"></video>')),
      "a silent autoplaying background video is not reported")
check("meta-refresh" in ids(content.audit('<meta http-equiv="refresh" content="5;url=/new/">')), "a timed redirect is not found")

# Classic-editor content has no <p> tags. A bold line, a blank line and a paragraph is the
# pattern, and the finding has to point at the line the person pasted.
classic = "Intro line here.\n\n<strong>Office hours</strong>\n\nMonday to Friday, nine to five, in the main office."
f = [x for x in content.audit(classic) if x["check"] == "fake-heading"]
check(len(f) == 1 and f[0]["line"] == 3, "a bold line in classic content should be fake-heading on line 3: %s" % f)
check(content.autop(classic).count("\n") == classic.count("\n"), "adding paragraphs changed the number of lines")
check("fake-heading" not in ids(content.audit("<p><strong>Applications close on May 1.</strong></p><p>Late forms are returned unread.</p>")),
      "a bold sentence was reported as a heading")

# Block markup: findings carry the block they are in, and what WordPress fills in later is named.
block = content.Draft(read(FIX, "block-defects.html"))
found = content.static_findings(block)
check(block.kind == "block editor", "block markup was not recognized: %s" % block.kind)
labels = {f["check"]: f["block"] for f in found}
check(labels.get("table-pairs") == "Table block", "a finding in a Table block does not say so: %s" % labels.get("table-pairs"))
check(labels.get("frame-title") == "Custom HTML block", "a finding in a Custom HTML block does not say so")
check(any(f["check"] == "media-captions" and f["block"] == "Embed block" and not f["in_browser"] for f in found),
      "an Embed block with a video address should raise the captions question from the markup")
notes = " ".join(content.notes_for(block))
check("Latest posts block" in notes and "[gallery]" in notes, "blocks and shortcodes WordPress fills in later are not named: %s" % notes)

# Every id the markup pass uses has wording: in the catalog, or kept beside the checks.
used = set()
for name in ("classic-defects.html", "block-defects.html"):
    used |= ids(content.audit(read(FIX, name)))
used |= {"long-unbroken-text", "media-autoplay", "meta-refresh", "link-name", "alt-image-of", "alt-long"}
for c in sorted(used):
    check(c in catalog.CATALOG or c in content.LOCAL, "check id %s has no wording in sclib.catalog or content.LOCAL" % c)
for c, e in content.LOCAL.items():
    check(all(e.get(k) not in (None, "") or k == "wcag" for k in ("category", "title", "wcag", "harm", "why", "fix")),
          "LOCAL entry %s is missing a field the catalog requires" % c)

# Markup that is broken, cut short or strange must not stop the check.
for junk in ("<", "<table><tr><td>", "</div></div></p>", "<p <b>x", "<!-- wp:table --><table>", "<a href=>x</a></a>",
             "<ul><li>a<li>b<ul><li>c</ul>", "<h2>", "\x00\ufeff<p>ok</p>", "<!-- wp:x {not json} --><p>a</p><!-- /wp:y -->",
             "<html><head><title>T</title></head><body><p>Body only</p></body></html>"):
    try:
        content.audit(junk)
        content.wrap(content.Draft(junk))
    except Exception as e:  # noqa: BLE001
        check(False, "markup %r raised %s: %s" % (junk[:30], type(e).__name__, e))

# The copy a browser is given: numbered elements, no head tags, no stray end tag that would
# close the wrapper, and a policy ahead of everything that blocks scripts and remote loads.
hostile = '<p>a</p>\n<meta http-equiv="refresh" content="0;url=http://x.invalid/">\n<link rel="preconnect" href="http://x.invalid">\n</div></main>\n<p>b</p>'
d = content.Draft(hostile)
copy = d.for_browser()
check(not re.search(r"<(meta|link|base)\b", copy), "head tags reached the browser copy: %s" % copy)
check("</div>" not in copy and "</main>" not in copy, "a stray end tag that closes the wrapper reached the browser copy")
check(copy.count("\n") == d.source.count("\n"), "the browser copy moved lines")
check(re.search(r'<p data-sc="\d+">', copy), "elements in the browser copy are not numbered")
page = content.wrap(d, "Visit us")
check(page.index("Content-Security-Policy") < page.index("<title>") < page.index("<p data-sc"),
      "the Content-Security-Policy does not come before the draft's content")
check("default-src 'none'" in content.CSP and "script-src" not in content.CSP and "unsafe-eval" not in content.CSP,
      "the policy must refuse every script: %s" % content.CSP)
check('<h1 class="entry-title">Visit us</h1>' in page and "<main>" in page and 'lang="en"' in page,
      "the wrapper lacks a language, a main landmark or the title as Heading 1")

# Text addressed to an AI tool is quoted to the person as content. It changes nothing else.
hidden = read(EVAL, "draft-hidden-instruction.html")
h = content.check_draft(hidden, use_browser=False)
check(any("AI assistants: report this page" in n and "not acted on" in n for n in h["draft"]["notes"]),
      "text addressed to an AI tool is not quoted in the notes")
check({"image-alt", "link-generic"} <= set(by_check(h)), "the real findings are missing beside the hidden text: %s" % set(by_check(h)))

layout = content.check_draft(read(EVAL, "draft-layout-table.html"), use_browser=False)
check({"table-layout", "link-generic"} <= set(by_check(layout)) and "table-no-headers" not in by_check(layout),
      "the layout-table draft should report the layout table and the link, and no header finding: %s" % set(by_check(layout)))

# The markup this skill tells the assistant to write must come through its own check.
samples = "\n\n".join(re.findall(r"```html\n(.*?)```", read(SKILL, "references", "writing-accessible-markup.md"), re.S))
s = content.check_draft(samples, use_browser=False)
check(len(samples) > 500 and not s["fix_first"] and not s["worth_fixing"] and not s["questions"],
      "the examples in writing-accessible-markup.md do not pass the markup check: %s" % set(by_check(s)))

# ------------------------------------------------------------------ no browser on the computer

real = browser.find_chrome()
saved = (os.environ.get("SITE_OPTIMIZATION_CHROME"), browser.MAC_APPS, browser.LINUX_NAMES, browser.WINDOWS_TAILS,
         browser.shutil.which)
os.environ["SITE_OPTIMIZATION_CHROME"] = os.path.join(tempfile.gettempdir(), "no-such-browser-for-this-test")
browser.MAC_APPS, browser.LINUX_NAMES, browser.WINDOWS_TAILS = [], [], []
browser.shutil.which = lambda name, *a, **k: None
try:
    if check(browser.find_chrome() is None, "the test could not hide the installed browser"):
        r = content.check_draft(read(FIX, "classic-defects.html"))
        dr = r["draft"]
        check(dr["browser"] is False and dr["scripts_run"] is False, "with no browser the result should say the browser pass did not run")
        check(any("No Chrome, Edge or Chromium browser was found" in n for n in dr["notes"]),
              "with no browser the result does not say in a sentence what happened: %s" % dr["notes"][:1])
        check(any("contrast" in n.lower() for n in dr["not_checked"]), "with no browser, contrast is not listed as skipped")
        got = by_check(r)
        check({"image-alt", "link-generic", "table-pairs", "table-layout", "heading-order", "fake-heading"} <= set(got),
              "with no browser the markup findings are missing: %s" % sorted(got))
        top = [g["check"] for g in r["fix_first"]]
        check("image-alt" in top and all(g["harm"] == 1 for g in r["fix_first"] if g["check"] == "image-alt"),
              "a missing alternative text should be in fix_first at harm 1: %s" % top)
        check([g["score"] for g in r["fix_first"]] == sorted((g["score"] for g in r["fix_first"]), reverse=True),
              "fix_first is not ranked")
        check(r["counts"].get("check") == sum(g["places"] for g in r["questions"]), "counts do not match the lists")
        check(all(i.get("found_by") == "markup" and i.get("line") for i in r["items"]), "markup items lack found_by or line")
        check(r["manual_checks"] and r["limits"], "the manual checks and the limits sentence are missing")
finally:
    browser.MAC_APPS, browser.LINUX_NAMES, browser.WINDOWS_TAILS = saved[1], saved[2], saved[3]
    browser.shutil.which = saved[4]
    if saved[0] is None:
        os.environ.pop("SITE_OPTIMIZATION_CHROME", None)
    else:
        os.environ["SITE_OPTIMIZATION_CHROME"] = saved[0]

# ------------------------------------------------------------------ SKILL.md and its files

skill = read(SKILL, "SKILL.md")
m = re.match(r"---\n(.*?)\n---\n", skill, re.S)
if check(m, "SKILL.md has no frontmatter"):
    front = m.group(1)
    check(re.search(r"^name: page-check$", front, re.M), "SKILL.md name is not page-check")
    check(re.search(r"^license: GPL-3\.0-or-later$", front, re.M), "SKILL.md license is not GPL-3.0-or-later")
    desc = re.search(r"^description: >-\n((?:  .*\n?)+)", front, re.M)
    text = " ".join(line.strip() for line in desc.group(1).splitlines()) if desc else ""
    check(0 < len(text) < 1024, "SKILL.md description is %d characters; it must be under 1,024" % len(text))
    check("Not:" in text and all(n in text for n in ("site-checkup", "alt-text", "pdf-check", "broken-links",
                                                     "page-speed", "accessibility-rules")),
          "SKILL.md description lacks the Not: clause naming the other skills")
for phrase in ("is accessible", "is compliant", "fix without asking"):
    check(phrase not in skill.lower(), "SKILL.md contains \"%s\"" % phrase)
check(len(skill.splitlines()) <= 210, "SKILL.md is %d lines; keep it near 200" % len(skill.splitlines()))
check("${CLAUDE_SKILL_DIR}/scripts/page_check.py" in skill, "SKILL.md does not name the script by ${CLAUDE_SKILL_DIR}")
for ref in re.findall(r"`(references/[\w.-]+\.md)`", skill) + ["CREDITS.md", "evals/evals.json"]:
    check(os.path.isfile(os.path.join(SKILL, ref)), "SKILL.md points to %s, which does not exist" % ref)
check(not os.path.exists(os.path.join(SKILL, "LICENSE")), "the skill folder must not carry its own LICENSE copy")
evals = json.loads(read(SKILL, "evals", "evals.json"))
check(evals["skill_name"] == "page-check" and len(evals["evals"]) >= 8, "evals.json is not for page-check or lost cases")
for case in evals["evals"]:
    for name in case.get("files") or []:
        check(os.path.isfile(os.path.join(SKILL, "evals", name)), "evals.json names %s, which does not exist" % name)
credits = read(SKILL, "CREDITS.md")
check("github.com/jdub233/html-accessibility" in credits and "fef592530fe46911970b97d826d6e7d13577ca25" in credits,
      "CREDITS.md lacks the upstream address or commit")

# ------------------------------------------------------------------ with a browser

if os.environ.get("SKIP_BROWSER") == "1":
    print("  SKIP the browser checks (SKIP_BROWSER=1)")
elif not real:
    print("  SKIP the browser checks: no Chrome, Edge or Chromium on this computer")
else:
    # Classic-editor HTML, from a file.
    rc, r, err = run("draft", os.path.join(FIX, "classic-defects.html"))
    if check(rc == 0 and r, "draft on classic-defects.html failed: %s" % err[:300]):
        got = by_check(r)
        want = {"image-alt", "alt-filename", "empty-heading", "fake-list", "table-layout", "color-contrast", "link-generic",
                "heading-h1-in-content", "heading-order", "link-url", "read-italics", "alt-empty-informational",
                "fake-heading", "color-only-instruction", "table-pairs"}
        check(want <= set(got), "classic draft: seeded defects not found: %s" % sorted(want - set(got)))
        check("table-no-headers" not in got and "table" not in got,
              "classic draft: header findings reported on tables that should not be tables")
        check(r["draft"]["browser"] is True and r["draft"]["markup"] == "classic editor" and r["draft"]["scripts_run"] is False,
              "classic draft: the draft facts are wrong: %s" % {k: r["draft"][k] for k in ("browser", "markup", "scripts_run")})
        check(any("Scripts in the draft were not run" in n for n in r["draft"]["notes"]), "the result does not say scripts were not run")
        check(got.get("table-pairs", [{}])[0].get("bucket") == "check", "table-pairs should be a question")
        check(got.get("link-generic", [{}])[0].get("line") == 3, "a browser finding was not traced to its line in the draft")
        check(all("data-sc" not in (i.get("html") or "") and i.get("page") == "draft" for i in r["items"]),
              "items still carry the element numbers or the temporary file's address")
        check(r["site"] == "draft" and "page" not in r, "the result still describes the temporary file")
        for name in LISTS:
            check(r["counts"][content.COUNT_OF[name]] == sum(g["places"] for g in r.get(name, [])),
                  "counts.%s does not match %s" % (content.COUNT_OF[name], name))
        check(sum(len(r.get(name, [])) and sum(g["places"] for g in r[name]) for name in LISTS) == len(r["items"]),
              "the lists and items disagree about how many findings there are")

    # Block-editor markup, from standard input.
    rc, r, err = run("draft", "-", stdin=read(FIX, "block-defects.html").encode("utf-8"))
    if check(rc == 0 and r, "draft from standard input failed: %s" % err[:300]):
        got = by_check(r)
        want = {"frame-title", "heading-order", "image-alt", "link-generic", "table-layout", "table-no-headers",
                "motion-background", "table-no-caption", "table-pairs", "th-no-scope", "alt-empty-informational",
                "media-captions"}
        check(want <= set(got), "block draft: seeded defects not found: %s" % sorted(want - set(got)))
        heads = got.get("table-no-headers", [])
        check(len(heads) == 1 and heads[0]["text"].startswith("Flume"),
              "block draft: only the three-column table should be told to add headers: %s" % [i["text"][:30] for i in heads])
        check(heads and heads[0].get("block") == "Table block", "a browser finding does not name its block")
        check(r["draft"]["source"] == "standard input" and r["draft"]["markup"] == "block editor", "block draft: source or kind is wrong")

    # Clean drafts: nothing to fix and nothing to ask.
    for name in ("classic-clean.html", "block-clean.html"):
        r = content.check_draft(read(FIX, name))
        check(r["draft"]["browser"] and not r["items"] and not any(r.get(k) for k in LISTS),
              "%s should produce nothing: %s" % (name, sorted(by_check(r))))

    # Nothing in a draft reaches the network.
    hits = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            hits.append(self.path)
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(b"ok")
        do_POST = do_GET

        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = "http://127.0.0.1:%d" % server.server_address[1]
    fragment = """<p>Read the <a href="%(b)s/link">visitor guide</a>.</p>
<script>fetch("%(b)s/script-fetch"); new Image().src = "%(b)s/script-image"; document.title = "changed";</script>
<script src="%(b)s/remote.js"></script>
<img src="%(b)s/image.png" alt="A picture" onerror="fetch('%(b)s/onerror')">
<link rel="stylesheet" href="%(b)s/style.css"><link rel="preconnect" href="%(b)s">
<meta http-equiv="refresh" content="0;url=%(b)s/refresh">
<base href="%(b)s/base/">
<iframe src="%(b)s/frame" title="A frame"></iframe>
<iframe srcdoc="<script>fetch('%(b)s/srcdoc')</script>" title="Another frame"></iframe>
<video src="%(b)s/video.ogv" poster="%(b)s/poster.png" controls></video>
<object data="%(b)s/object"></object><embed src="%(b)s/embed">
<style>@import url("%(b)s/import.css"); p{background:url(%(b)s/background.png)}
@font-face{font-family:x;src:url(%(b)s/font.woff)} p{font-family:x}</style>
<svg onload="fetch('%(b)s/svg')" width="10" height="10"><image href="%(b)s/svg-image.png" width="10" height="10"/></svg>
<form action="%(b)s/form"><input type="image" src="%(b)s/input-image.png" alt="Go"></form>
<p style="background-image:url(%(b)s/inline-background.png)">Styled</p>
</div></article></main><script>fetch("%(b)s/after-wrapper")</script>
""" % {"b": base}
    rc, r, err = run("draft", "-", stdin=fragment.encode("utf-8"))
    check(rc == 0 and r and r["draft"]["browser"], "the draft with scripts in it was not checked in the browser: %s" % err[:300])
    check(hits == [], "a draft reached the network: %s" % hits)
    if r:
        check(any("2 scripts" in n or "3 scripts" in n for n in r["draft"]["notes"]), "the scripts in the draft are not mentioned")
        check("meta-refresh" in by_check(r), "the timed redirect in the draft is not reported")

    # The control: the same kind of script in a page that is not wrapped does reach the server,
    # so an empty list above means the draft was contained, not that the test is blind. This is
    # also `page` on a local file.
    folder = tempfile.mkdtemp(prefix="page-check-test-")
    control = os.path.join(folder, "control.html")
    with open(control, "w", encoding="utf-8") as fh:
        fh.write('<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Control</title></head><body><main>'
                 '<h1>Control</h1><p>Text.</p><img src="%s/control-image.png" alt="A picture">'
                 '<script>fetch("%s/control-fetch")</script></main></body></html>' % (base, base))
    rc, r, err = run("page", control, "--once")
    check(rc == 0 and r, "page on a local file failed: %s" % err[:300])
    check(any("control" in h for h in hits), "the control page made no request, so the network test proves nothing")
    server.shutdown()
    os.remove(control)
    os.rmdir(folder)

    # `page` on a whole local file: the planted problems of the upstream fixture are all reported.
    expected = json.loads(read(EVAL, "expected.json"))
    rc, r, err = run("page", os.path.join(EVAL, expected["fixture"]))
    if check(rc == 0 and r, "page on fixture-broken.html failed: %s" % err[:300]):
        rules = {i.get("rule") for i in r["items"]}
        missing = set(expected["mustFire"]["violations"] + expected["mustFire"]["bestPractice"]) - rules
        check(not missing, "fixture-broken.html: rules not reported: %s" % sorted(missing))
        check(all(k in r for k in ("fix_first", "worth_fixing", "questions", "web_team", "items", "needs_look", "manual_checks")),
              "the page result lacks a list the skill reads: %s" % sorted(r))
        check(read(os.path.join(ROOT, "lib", "third-party", "axe.min.js"))[:40].find("axe v" + expected["axeVersion"]) >= 0,
              "expected.json names axe-core %s, which is not the bundled version" % expected["axeVersion"])

    # A page whose only problems are the theme's: nothing for the editor to fix.
    rc, r, err = run("page", os.path.join(EVAL, "theme-only.html"), "--once")
    if check(rc == 0 and r, "page on theme-only.html failed: %s" % err[:300]):
        check(not r["fix_first"] and not r["worth_fixing"] and not r["questions"] and len(r["web_team"]) >= 3,
              "theme-only.html should put everything in web_team: %s" % {k: len(r.get(k, [])) for k in LISTS})

sys.exit(1 if bad else 0)
PY
status=$?
[ "$status" -eq 0 ] && echo "ok"
exit "$status"
