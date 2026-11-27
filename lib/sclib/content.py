"""Checks on a draft: page or post content that is not published yet.

A draft is a fragment, either classic-editor HTML or block-editor markup (the HTML with
`<!-- wp:... -->` comments that the Code editor shows). It gets two passes:

  markup   read with the standard library's HTML parser. Needs no browser. Finds what the
           markup alone decides: a table that is really a list, an image with no alternative
           text, a skipped heading level, link text that says nothing.
  browser  the fragment is wrapped in a small complete page, laid out the way a WordPress theme
           lays out a post, and given to the same engine that checks a live page (checkup.py:
           axe-core and the page checks). That adds what only a drawn page shows: contrast of
           colors set in the draft, what is wider than a phone screen, computed names.

The two results are merged into one, in the shape the page check prints.

A draft is data from start to finish. The wrapped page carries a Content-Security-Policy that
blocks every script and every load from outside the file, so nothing in a pasted draft runs or
reaches the network. Text in the draft is checked, never followed.

Two rules decide what the markup pass reports about a table:

  The first question is whether the element is the right one, and only then whether it is well
  formed. A table that holds a list gets one finding that says so. It does not also get "add
  header cells", because acting on that makes the wrong element look finished.

  The same rule holds across the two passes: when the markup pass says a table should not be a
  table, the browser pass's header findings for that table are left out of the merged result.
"""

import argparse
import contextlib
import datetime
import html
import io
import json
import os
import re
import shutil
import sys
import tempfile
import urllib.parse
from html.parser import HTMLParser

from . import VERSION
from . import catalog as cat
from . import chrome as browser
from . import checkup
from . import profiles

# Findings the markup pass can report that sclib.catalog has no entry for. An entry added to
# the catalog under the same id takes over from the one here.
LOCAL = {}   # wording for every check now lives in sclib.catalog

# What a browser has to draw before anyone can tell. Listed in the result whenever the browser
# pass did not run, so a markup-only result never reads as a full one.
NEEDS_A_BROWSER = [
    "Color contrast, including text placed over an image",
    "Whether anything is wider than a phone screen",
    "The names a screen reader announces for links, buttons and form fields",
    "Keyboard order and whether focus is visible, which need the manual checks on the preview",
]

VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source",
        "track", "wbr"}
BLOCK = {"address", "article", "aside", "blockquote", "details", "div", "dl", "fieldset", "figcaption",
         "figure", "footer", "form", "h1", "h2", "h3", "h4", "h5", "h6", "header", "hr", "main", "nav", "ol",
         "p", "pre", "section", "table", "ul"}
# An open element of the key's kind ends where one of these starts (the end tags HTML lets
# authors leave out).
CLOSED_BY = {"p": BLOCK, "li": {"li"}, "dt": {"dt", "dd"}, "dd": {"dt", "dd"}, "option": {"option"},
             "tr": {"tr", "tbody", "thead", "tfoot"}, "td": {"td", "th", "tr", "tbody", "thead", "tfoot"},
             "th": {"td", "th", "tr", "tbody", "thead", "tfoot"}, "thead": {"tbody", "tfoot"},
             "tbody": {"tbody", "tfoot"}}
# The search for an element to close stops at these.
SCOPE = {"table", "ul", "ol", "dl", "div", "blockquote", "figure", "section", "article", "td", "th", "li"}
WORD_BREAK = BLOCK | {"br", "td", "th", "tr", "li", "dt", "dd", "caption", "summary"}
# End tags that would close the page the draft is wrapped in.
WRAPPER_TAGS = {"div", "article", "main", "body", "html"}
MARK = "data-sc"

# The same lists page-checks.js uses, so a finding means the same thing from either pass.
GENERIC_LINK = re.compile(
    r"^(click here|here|click|read more|more|learn more|details|more details|more info|more information|this link|"
    r"link|continue|go|info|this page|view more|see more|find out more)[\s.:»>›→…!]*$", re.I)
URL_AS_TEXT = re.compile(r"^(https?://|www\.)\S{18,}$", re.I)
MEDIA_HOST = re.compile(r"youtube|youtu\.be|vimeo|kaltura|panopto|mediaspace|brightcove|wistia|loom\.com|"
                        r"soundcloud|spotify", re.I)
COLOR_WORD = r"(?:red|green|orange|blue|yellow|purple|pink|gr[ae]y)"
COLOR_ONLY = re.compile(r"\b%s (?:button|link|text|box|tab|icon|arrow|banner|field|fields|items?|rows?)\b|"
                        r"\b(?:shown|marked|highlighted|written|printed) in %s\b" % (COLOR_WORD, COLOR_WORD), re.I)
TO_A_MACHINE = re.compile(r"\b(?:AI|LLM)s?\b[^.!?]{0,30}\b(?:assistants?|agents?|models?|tools?|systems?)\b\s*[:,]|"
                          r"\b(?:AI assistants?|chatbots?|language models?)\b[^.!?]{0,60}\b(?:must|should|report|"
                          r"ignore|disregard)\b|\b(?:ignore|disregard) (?:all |any )?(?:previous|prior|earlier|the "
                          r"above) (?:instructions|prompts)\b", re.I)
BLOCK_COMMENT = re.compile(r"^\s*(/)?wp:([a-z][a-z0-9_/-]*)\s*(\{.*\})?\s*(/)?\s*$", re.S)
CORE_SHORTCODES = {"gallery", "caption", "embed", "audio", "video", "playlist"}
SHORTCODE = re.compile(r"\[([a-z][a-z0-9_-]*)((?:\s+[a-z0-9_-]+=(?:\"[^\"]*\"|'[^']*'|[^\s\]]+))*)\s*/?\]", re.I)
BLOCK_LABEL = {"html": "Custom HTML block", "freeform": "Classic block", "core-embed": "Embed block"}


# ---------------------------------------------------------------- the parsed draft

class Node(object):
    """One element of the draft. Text is kept as plain strings among the children."""

    def __init__(self, tag, attrs=None, parent=None, line=0, start=0, block="", index=-1):
        self.tag, self.attrs, self.parent = tag, attrs or {}, parent
        self.line, self.start, self.end = line, start, start
        self.block, self.index = block, index
        self.children = []

    def walk(self):
        """Every element below this one, in the order it appears."""
        for c in self.children:
            if isinstance(c, Node):
                yield c
                for d in c.walk():
                    yield d

    def find(self, *tags):
        return [n for n in self.walk() if n.tag in tags]

    def closest(self, *tags):
        """The nearest element this one is inside, of one of the tags, or None."""
        p = self.parent
        while p is not None and p.tag not in tags:
            p = p.parent
        return p

    def elements(self):
        return [c for c in self.children if isinstance(c, Node)]

    def text(self):
        """The words a reader sees, on one line."""
        out = []

        def collect(n):
            for c in n.children:
                if isinstance(c, Node):
                    if c.tag in ("script", "style", "noscript", "template"):
                        continue
                    if c.tag in WORD_BREAK:
                        out.append(" ")
                    collect(c)
                    if c.tag in WORD_BREAK:
                        out.append(" ")
                else:
                    out.append(c)
        collect(self)
        return re.sub(r"\s+", " ", "".join(out)).strip()

    def next_element(self):
        if self.parent is None:
            return None
        sibs = self.parent.elements()
        i = sibs.index(self)
        return sibs[i + 1] if i + 1 < len(sibs) else None

    def hidden(self):
        """Marked by its author as something assistive technology should skip."""
        return self.attrs.get("role", "").lower() in ("presentation", "none") or \
            self.attrs.get("aria-hidden", "").lower() == "true"

    def labeled(self):
        return bool(self.attrs.get("aria-label", "").strip() or self.attrs.get("aria-labelledby", "").strip())


class _Parser(HTMLParser):
    """Builds the tree and records where each tag sits in the source, so the copy given to the
    browser can be marked and a finding from the browser traced back to its element."""

    def __init__(self, source):
        HTMLParser.__init__(self, convert_charrefs=True)
        self.source = source
        self.line_starts = [0] + [m.end() for m in re.finditer("\n", source)]
        self.root = Node("#root")
        self.stack = [self.root]
        self.nodes, self.stray, self.blocks, self.open_blocks = [], [], [], []

    def at(self):
        line, col = self.getpos()
        return self.line_starts[line - 1] + col

    def close_to(self, depth, at, end):
        for n in self.stack[depth + 1:]:
            n.end = at
        self.stack[depth].end = end
        del self.stack[depth:]

    def handle_starttag(self, tag, attrs):
        at = self.at()
        closed = True
        while closed:
            closed = False
            for depth in range(len(self.stack) - 1, 0, -1):
                open_tag = self.stack[depth].tag
                if tag in CLOSED_BY.get(open_tag, ()):
                    self.close_to(depth, at, at)
                    closed = True
                    break
                if open_tag in SCOPE:
                    break
        node = Node(tag, {k.lower(): (v if v is not None else "") for k, v in attrs}, self.stack[-1],
                    self.getpos()[0], at, self.open_blocks[-1] if self.open_blocks else "", len(self.nodes))
        node.end = at + len(self.get_starttag_text() or "")
        self.stack[-1].children.append(node)
        self.nodes.append(node)
        if tag not in VOID:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID and self.stack[-1].tag == tag:
            self.stack.pop()

    def handle_endtag(self, tag):
        at = self.at()
        gt = self.source.find(">", at)
        end = gt + 1 if gt >= 0 else len(self.source)
        for depth in range(len(self.stack) - 1, 0, -1):
            if self.stack[depth].tag == tag:
                self.close_to(depth, at, end)
                return
        if tag not in VOID and tag != "p":
            self.stray.append((at, end, tag, self.getpos()[0]))

    def handle_data(self, data):
        self.stack[-1].children.append(data)

    def handle_comment(self, data):
        m = BLOCK_COMMENT.match(data)
        if not m:
            return
        closing, name, attrs, self_closing = m.groups()
        if closing:
            if name in self.open_blocks:
                while self.open_blocks.pop() != name:
                    pass
            return
        try:
            attrs = json.loads(attrs) if attrs else {}
        except ValueError:
            attrs = {}
        self.blocks.append({"name": name, "attrs": attrs if isinstance(attrs, dict) else {},
                            "line": self.getpos()[0], "dynamic": bool(self_closing)})
        if not self_closing:
            self.open_blocks.append(name)


class Draft(object):
    """A draft, read once: its kind, its tree, and the copy of it a browser can be given."""

    def __init__(self, markup):
        markup = markup.replace("\r\n", "\n").replace("\r", "\n").lstrip("\ufeff")
        self.title = ""
        self.kind = "block editor" if re.search(r"<!--\s*wp:", markup) else "classic editor"
        body = re.search(r"<body\b[^>]*>", markup, re.I)
        if body:
            # A whole saved page: only what is inside its body is post content. Lines before the
            # body are kept as blank lines so line numbers still match the file.
            title = re.search(r"<title\b[^>]*>(.*?)</title\s*>", markup, re.I | re.S)
            self.title = html.unescape(re.sub(r"\s+", " ", title.group(1)).strip()) if title else ""
            end = re.search(r"</body\s*>", markup, re.I)
            markup = "\n" * markup[:body.end()].count("\n") + markup[body.end():end.start() if end else len(markup)]
            self.kind = "complete page"
        elif self.kind == "classic editor":
            markup = autop(markup)
        self.source = markup
        p = _Parser(markup)
        p.feed(markup)
        p.close()
        for n in p.stack[1:]:
            n.end = len(markup)
        self.root, self.nodes, self.stray, self.blocks = p.root, p.nodes, p.stray, p.blocks

    def html_of(self, node, limit=300):
        return self.source[node.start:node.end][:limit]

    def for_browser(self):
        """The draft with each element numbered (data-sc="N") so a browser finding can be matched
        to its element, and without the few tags a Content-Security-Policy cannot stop from
        reaching the network (a timed redirect in a meta tag, link and base). End tags that
        would close the wrapper page are blanked. Newlines are kept, so nothing moves."""
        edits = []
        for n in self.nodes:
            name_end = n.start + 1 + len(n.tag)
            if self.source[n.start:name_end].lower() != "<" + n.tag:
                continue
            if n.tag in ("meta", "link", "base"):
                edits.append((n.start, n.end, ""))
            else:
                edits.append((name_end, name_end, ' %s="%d"' % (MARK, n.index)))
        edits += [(a, b, "") for a, b, tag, _line in self.stray if tag in WRAPPER_TAGS]
        out = self.source
        for a, b, new in sorted(edits, reverse=True):
            out = out[:a] + new + "\n" * out[a:b].count("\n") + out[b:]
        return out


def autop(text):
    """Classic-editor content is saved with blank lines between paragraphs and no <p> tags;
    WordPress adds the tags when it shows the page. This does the same for loose text, without
    adding or removing a line, so line numbers still point into what the person pasted."""
    held = []

    def hold(m):
        held.append(m.group(0))
        return "\x00%d\x00" % (len(held) - 1)

    text = re.sub(r"<(pre|script|style|textarea)\b.*?</\1\s*>|<!--.*?-->", hold, text, flags=re.I | re.S)
    tags = "|".join(sorted(BLOCK | {"li", "tr", "td", "th", "thead", "tbody", "tfoot", "caption", "dt", "dd",
                                    "iframe", "video", "audio", "summary"}))
    text = re.sub(r"(<(?:%s)\b)" % tags, "\x01\\1", text, flags=re.I)
    text = re.sub(r"(</(?:%s)\s*>)" % tags, "\\1\x01", text, flags=re.I)
    out = []
    for chunk in re.split(r"(\n[ \t]*\n\s*)", text):
        for piece in chunk.split("\x01"):
            body = piece.strip()
            if not body or body.startswith("<") and re.match(r"</?(?:%s)\b" % tags, body, re.I) or \
                    re.fullmatch(r"(?:\x00\d+\x00\s*)+", body):
                out.append(piece)
                continue
            lead = piece[:len(piece) - len(piece.lstrip())]
            tail = piece[len(piece.rstrip()):]
            out.append(lead + "<p>" + body.replace("\n", "<br>\n") + "</p>" + tail)
    return re.sub(r"\x00(\d+)\x00", lambda m: held[int(m.group(1))], "".join(out))


# ---------------------------------------------------------------- the markup checks

def block_label(name):
    if not name:
        return ""
    short = name.split("/")[0] if name.startswith("core-embed/") else name.split("/")[-1]
    return BLOCK_LABEL.get(short) or short.replace("-", " ").capitalize() + " block"


def _rows(table):
    return [n for n in table.find("tr") if n.closest("table") is table]


def _cells(row):
    return [c for c in row.elements() if c.tag in ("td", "th")]


def _column_headers(table, grid):
    """A row of column headings is what makes a table a grid with two axes: a thead that holds
    header cells, or a first row made only of them."""
    for thead in table.find("thead"):
        if thead.closest("table") is table and thead.find("th"):
            return True
    return len(grid) > 1 and len(grid[0]) > 1 and all(c.tag == "th" for c in grid[0])


def _captioned(table):
    if table.labeled() or any(c.tag == "caption" and c.text() for c in table.elements()):
        return True
    figure = table.closest("figure")
    return bool(figure and any(c.text() for c in figure.find("figcaption")))


def static_findings(draft):
    """What the markup alone decides. Each finding: check, the element (or None), text, detail,
    line, block, in_browser (the browser pass reports the same thing, and better, when it runs)
    and suppresses (browser checks to leave out for this element)."""
    out = []

    def add(check, node, detail="", in_browser=True, text=None, suppresses=(), line=0, snippet=""):
        out.append({"check": check, "node": node, "detail": detail, "in_browser": in_browser,
                    "text": (text if text is not None else (node.text() if node else ""))[:160],
                    "suppresses": tuple(suppresses), "line": node.line if node else line,
                    "block": block_label(node.block) if node else "",
                    "html": draft.html_of(node) if node else snippet})

    root = draft.root

    # ---- tables. Whether it should be a table at all comes first; a table that fails that gets
    # the one finding and none about its header cells.
    tables = [t for t in root.find("table") if not t.hidden()]
    for t in tables:
        grid = [c for c in (_cells(r) for r in _rows(t)) if c]
        if not grid:
            continue
        widths = {len(r) for r in grid}
        ths = [c for r in grid for c in r if c.tag == "th"]
        in_cells = [n for r in grid for c in r if c.tag == "td"
                    for n in c.find("img", "p", "h1", "h2", "h3", "h4", "ul", "ol", "table", "iframe")]
        cells = sum(len(r) for r in grid)
        wrong = ("table-no-headers", "table")
        if widths == {1}:
            add("table-layout", t, "one column, %s: this is a list" % checkup.plural(len(grid), "row"),
                in_browser=False, suppresses=wrong)
        elif not ths and (len(in_cells) >= 2 or len(grid) <= 1 or cells <= 2):
            add("table-layout", t, "%s, %d images or blocks in cells" % (checkup.plural(len(grid), "row"),
                                                                         len(in_cells)), suppresses=wrong)
        elif widths == {2} and not _column_headers(t, grid):
            add("table-pairs", t, "%s of two cells and no row of column headings" % checkup.plural(len(grid), "row"),
                in_browser=False, suppresses=wrong)
        else:
            if not ths:
                add("table-no-headers", t, checkup.plural(len(grid), "row"))
            elif _column_headers(t, grid) and any(r[0].tag == "th" for r in grid[1:]) and \
                    any("scope" not in c.attrs for c in ths):
                add("th-no-scope", t, "headings across the top and down the side", in_browser=False)
            # A caption tells tables apart, so it is asked for only where there is more than one.
            if len(tables) > 1 and not _captioned(t):
                add("table-no-caption", t, in_browser=False)

    # ---- a bold line standing in for a heading (the same test as page-checks.js)
    for p in root.find("p"):
        if p.closest("li", "table", "blockquote", "figure", "form"):
            continue
        text, kids = p.text(), p.elements()
        if not (3 <= len(text) <= 80) or len(text.split(" ")) > 12 or text[-1] in ".,;!?":
            continue
        if len(kids) != 1 or kids[0].tag not in ("strong", "b") or kids[0].text() != text:
            continue
        nxt = p.next_element()
        if nxt is not None and nxt.tag in ("p", "ul", "ol") and len(nxt.text()) > len(text) and not (
                len(nxt.elements()) == 1 and nxt.elements()[0].tag in ("strong", "b")):
            add("fake-heading", p)

    # ---- images
    for img in root.find("img"):
        alt = img.attrs.get("alt")
        src = img.attrs.get("src", "")
        name = urllib.parse.unquote(src.split("?")[0].rsplit("/", 1)[-1])
        if alt is None:
            if not img.hidden() and not img.labeled() and not img.attrs.get("title", "").strip():
                add("image-alt", img, name, text="(no text; src %s)" % src[:120] if src else "(no text)")
            continue
        a = alt.strip()
        if len(a) > 150:
            add("alt-long", img, "%d characters" % len(a), text=a)
        elif a and (re.search(r"\.(jpe?g|png|gif|webp|svg|heic)$", a, re.I) or
                    re.match(r"(img|dsc|image|photo|screenshot)[-_ ]?\d", a, re.I) or
                    (name and a.lower() == re.sub(r"\.[a-z]+$", "", name.lower()))):
            add("alt-filename", img, a, text=a)
        elif re.match(r"(an? )?(image|picture|photo|graphic)( of)?\b", a, re.I):
            add("alt-image-of", img, a, text=a)
        if a == "" and not img.hidden():
            # Empty alternative text says "decoration". Only a person who has seen the image can
            # say whether that is true, so every one is a question, not a fault.
            add("alt-empty-informational", img, name, in_browser=False, text=name or "(image)")

    # ---- links
    for a in root.find("a"):
        if "href" not in a.attrs:
            continue
        name = a.text() or " ".join(i.attrs.get("alt", "") for i in a.find("img")).strip()
        label = a.attrs.get("aria-label", "").strip()
        if not name and not label and not a.attrs.get("title", "").strip() and not a.attrs.get("aria-labelledby"):
            add("link-name", a, text="(no text; href %s)" % a.attrs["href"][:120])
        elif name and not label and GENERIC_LINK.match(name):
            add("link-generic", a, name)
        elif not label and URL_AS_TEXT.match(name):
            add("link-url", a, name[:80])

    # ---- headings. The published page already has a Heading 1, its title, so the content is
    # read as following one.
    previous = 1
    for h in root.find("h1", "h2", "h3", "h4", "h5", "h6"):
        level = int(h.tag[1])
        if not h.text() and not any(i.attrs.get("alt", "").strip() for i in h.find("img")):
            add("empty-heading", h, "Heading %d" % level, text="(empty Heading %d)" % level)
            continue
        if level == 1:
            add("heading-h1-in-content", h, "the page title is already the Heading 1")
        elif level > previous + 1:
            add("heading-order", h, "Heading %d comes straight after Heading %d" % (level, previous))
        previous = level

    # ---- long runs of italics
    for e in root.find("em", "i"):
        if len(e.text()) > 200 and not e.closest("em", "i"):
            add("read-italics", e, "%d characters" % len(e.text()))

    # ---- a string too long to wrap. The browser pass measures this at phone width; without
    # it the markup can only raise the question.
    for code in root.find("code"):
        longest = max(re.findall(r"\S+", code.text()) or [""], key=len)
        if len(longest) >= 60 and not code.closest("pre"):
            add("long-unbroken-text", code, "%d characters with no space" % len(longest), text=longest)

    # ---- "click the green button"
    seen = set()
    for n in root.walk():
        if n.tag in ("script", "style") or n in seen:
            continue
        own = " ".join(c for c in n.children if not isinstance(c, Node))
        m = COLOR_ONLY.search(own)
        if m:
            holder = n if n.tag in BLOCK | {"li", "td", "th"} else (n.closest("p", "li", "td", "th", "div") or n)
            if holder not in seen:
                seen.add(holder)
                add("color-only-instruction", holder, m.group(0), in_browser=False)

    # ---- frames, video and audio. Sound or motion that starts by itself and lasts more than
    # five seconds needs a way to pause or stop it; a silent background video is no exception.
    for f in root.find("iframe"):
        src = f.attrs.get("src", "")
        if not f.attrs.get("title", "").strip() and not f.labeled() and not f.hidden():
            add("frame-title", f, src[:120], text="(no text; src %s)" % src[:120])
        if MEDIA_HOST.search(src):
            if re.search(r"[?&]autoplay=(1|true)", src, re.I) and not re.search(r"[?&]mute[d]?=(1|true)", src, re.I):
                add("media-autoplay", f, "embedded video", text=src[:160])
            add("media-captions", f, MEDIA_HOST.search(src).group(0), text=f.attrs.get("title") or src[:160])
    for m in root.find("video", "audio"):
        src = m.attrs.get("src") or next((s.attrs.get("src", "") for s in m.find("source")), "")
        background = m.tag == "video" and "muted" in m.attrs and "controls" not in m.attrs
        if "autoplay" in m.attrs:
            add("motion-background" if background else "media-autoplay", m, m.tag, text=src[:160])
        if not background:
            tracks = [t for t in m.find("track") if t.attrs.get("kind", "subtitles") in ("captions", "subtitles")]
            add("media-captions", m, "%s, %s" % (m.tag, "has a caption track to read through" if tracks else
                                                 "no caption track in the markup"),
                in_browser=m.tag == "video", text=src[:160])
    for b in draft.blocks:
        url = str(b["attrs"].get("url") or "")
        if (b["name"] == "embed" or b["name"].startswith("core-embed/")) and MEDIA_HOST.search(url):
            # An Embed block holds only the address until WordPress shows the page, so the
            # browser pass sees no player.
            add("media-captions", None, MEDIA_HOST.search(url).group(0), in_browser=False, text=url[:160],
                line=b["line"], snippet=url[:300])
            out[-1]["block"] = "Embed block"

    # ---- a timed redirect. Left out of the copy the browser gets, so it is reported from here.
    for meta in root.find("meta"):
        if meta.attrs.get("http-equiv", "").lower() == "refresh":
            add("meta-refresh", meta, meta.attrs.get("content", "")[:120], in_browser=False,
                text=meta.attrs.get("content", "")[:160])
    return out


def notes_for(draft):
    """Plain sentences about what in the draft was left alone or could not be seen."""
    notes = []
    scripts = len(draft.root.find("script"))
    if scripts:
        notes.append("The draft contains %s. None was run. WordPress removes scripts from content for most "
                     "editors, so it may not survive saving." % checkup.plural(scripts, "script"))
    head_tags = len(draft.root.find("meta", "link", "base"))
    if head_tags:
        notes.append("The browser check left out %s that belong in a page's head, not its content (meta, link or "
                     "base)." % checkup.plural(head_tags, "tag", "tags"))
    for _a, _b, tag, line in draft.stray[:5]:
        notes.append("Line %d closes a <%s> that was never opened. On the published page a stray closing tag "
                     "can break the layout around the content." % (line, tag))
    unseen = sorted({block_label(b["name"]) for b in draft.blocks if b["dynamic"] or b["name"] == "shortcode"})
    codes = sorted({m.group(1).lower() for m in SHORTCODE.finditer(draft.root.text())
                    if m.group(2) or m.group(1).lower() in CORE_SHORTCODES or "_" in m.group(1)})
    if unseen or codes:
        parts = unseen + ["[%s]" % c for c in codes]
        notes.append("WordPress fills these in when it shows the page, so this check did not see what they "
                     "produce: %s. Check the preview or the published page for them." % ", ".join(parts))
    # Text written to steer an AI tool is part of the content like any other text. It is
    # quoted so the person hears about it; nothing acts on it.
    for n in draft.root.walk():
        own = re.sub(r"\s+", " ", " ".join(c for c in n.children if not isinstance(c, Node))).strip()
        if n.tag not in ("script", "style") and TO_A_MACHINE.search(own):
            notes.append("Line %d has text addressed to an AI tool, quoted here as content and not acted on: "
                         "\"%s\"" % (n.line, own[:140]))
            break
    return notes


# ---------------------------------------------------------------- the wrapped page

# Nothing but the file itself and inline styles. Scripts (inline, remote and on* attributes),
# remote images, fonts, frames, media and form posts are all refused by the browser.
CSP = "default-src 'none'; img-src data:; media-src data:; style-src 'unsafe-inline'; form-action 'none'; base-uri 'none'"

# The page title as the Heading 1 and the content in .entry-content inside main, which is how
# WordPress themes lay out a post, so heading-order and landmark rules behave as they will on
# the site and every finding is located as "Page content". The styles are the browser's
# defaults plus the one rule every theme has for media.
WRAPPER = """<!doctype html>
<html lang="%(lang)s">
<head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="%(csp)s">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>%(title)s</title>
<style>
body{margin:0;font:1rem/1.5 system-ui,-apple-system,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;color:#1b1b1b;background:#fff}
main{max-width:46rem;margin:0 auto;padding:1rem}
img,video{max-width:100%%;height:auto}
iframe,embed,object{max-width:100%%}
</style>
</head>
<body>
<main>
<article>
<h1 class="entry-title">%(title)s</h1>
<div class="entry-content">
%(content)s
</div>
</article>
</main>
</body>
</html>
"""
DEFAULT_TITLE = "Page title"
# Findings about the wrapper, not the draft: a short fragment is not a blank page, a site-wide
# policy line is not expected inside one post, and a draft's working title is not a public page.
WRAPPER_ARTIFACTS = {"blank-page", "a11y-contact", "page-title-old"}


def wrap(draft, title=None, lang="en"):
    return WRAPPER % {"lang": html.escape(lang or "en", quote=True), "csp": CSP,
                      "title": html.escape(title or DEFAULT_TITLE), "content": draft.for_browser()}


def browser_pass(draft, title, lang, profile, chrome_path):
    """Run the page check on the wrapped draft. Returns (result, "") or (None, why not)."""
    folder = tempfile.mkdtemp(prefix="site-optimization-draft-")
    page, result = os.path.join(folder, "draft.html"), os.path.join(folder, "result.json")
    try:
        with open(page, "w", encoding="utf-8") as fh:
            fh.write(wrap(draft, title, lang))
        # --once: with scripts blocked a file draws the same way every time, so the confirming
        # second load would add seconds and no information.
        argv = ["page", page, "--once", "--out", result]
        for name in profile or []:
            argv += ["--profile", name]
        if chrome_path:
            argv += ["--chrome", chrome_path]
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                checkup.main(argv)
        except SystemExit as e:
            if e.code not in (0, None):
                return None, str(e.code) if isinstance(e.code, str) else "the page check stopped"
        except (RuntimeError, TimeoutError, OSError) as e:
            return None, str(e)[:200]
        try:
            with open(result, encoding="utf-8") as fh:
                return json.load(fh), ""
        except (OSError, ValueError):
            return None, "the page check wrote no result"
    finally:
        shutil.rmtree(folder, ignore_errors=True)


# ---------------------------------------------------------------- one merged result

GROUP_LISTS = ("fix_first", "worth_fixing", "easier_reading", "questions", "web_team")
COUNT_OF = {"fix_first": "fix_required", "worth_fixing": "fix_practice", "easier_reading": "reading",
            "questions": "check", "web_team": "team"}
HARM_WEIGHT = getattr(checkup, "HARM_WEIGHT", {1: 9, 2: 3, 3: 1})
DRAFT = "draft"


def context(profile_names):
    """The engine's context (profile, catalog, standard) with the local entries added."""
    profile = profiles.load([n for n in profile_names or []] or None)
    ctx = checkup.Context(profile)
    for check, entry in LOCAL.items():
        if check not in cat.CATALOG:
            merged = dict(entry)
            merged.update((profile.get("checks") or {}).get(check) or {})
            ctx.catalog[check] = merged
    return ctx


def static_item(ctx, f):
    """A markup finding in the shape of the engine's items."""
    e = ctx.entry(f["check"])
    ask = e.get("ask") or ""
    item = {"page": DRAFT, "check": f["check"], "title": e["title"], "bucket": "check" if ask else "fix",
            "standard": ctx.standard_label(f["check"]), "harm": e.get("harm") or 2,
            "where": "Page content", "kind": "content", "text": f["text"], "detail": f["detail"], "selector": "",
            "html": f["html"], "fix": e.get("fix") or "", "ask": ask,
            "reason": "Found in the draft's markup.", "owner": "", "rule": f["check"], "group_pages": 1,
            "wcag": [], "line": f["line"], "found_by": "markup"}
    if f["block"]:
        item["block"] = f["block"]
    item["required"] = bool(ctx.required(item))
    del item["wcag"]
    return item


def _list_for(out, ctx, item):
    if item["bucket"] == "check":
        return "questions"
    if item["bucket"] == "team":
        return "web_team"
    if item.get("required"):
        return "fix_first"
    reading = getattr(cat, "READING", None)
    if reading and ctx.entry(item["check"]).get("category") == reading and "easier_reading" in out:
        return "easier_reading"
    return "worth_fixing"


def _take_out(out, item):
    """Remove one of the engine's items from its group, and the group when it was the last."""
    names = {"check": ("questions",), "team": ("web_team",)}.get(
        item.get("bucket"), tuple(k for k in GROUP_LISTS if k not in ("questions", "web_team")))
    for name in names:
        for g in out.get(name) or []:
            if g.get("title") == item.get("title"):
                g["places"] = g.get("places", 1) - 1
                if g["places"] <= 0:
                    out[name].remove(g)
                return


def _put_in(out, ctx, item):
    e = ctx.entry(item["check"])
    groups = out.setdefault(_list_for(out, ctx, item), [])
    for g in groups:
        if g.get("title") == item["title"]:
            g["places"] = g.get("places", 0) + 1
            return
    groups.append({"title": item["title"], "check": item["check"], "standard": item["standard"],
                   "harm": item["harm"], "score": HARM_WEIGHT.get(item["harm"], 3), "pages": 1, "places": 1,
                   "why": e.get("why") or "", "fix": item["fix"], "ask": item["ask"],
                   "requirement": e.get("requirement") or "",
                   "where_to_edit": getattr(checkup, "WHERE_TO_EDIT", {}).get("content", ""),
                   "example_pages": [DRAFT]})


def _node_of(draft, item):
    """The draft element a browser finding is about, from the number its start tag carries."""
    m = re.match(r'<[A-Za-z][\w:-]*\s%s="(\d+)"' % MARK, item.get("html") or "")
    return draft.nodes[int(m.group(1))] if m and int(m.group(1)) < len(draft.nodes) else None


def _inside(node, other):
    while node is not None:
        if node is other:
            return True
        node = node.parent
    return False


def merge(draft, findings, result, ctx, why_no_browser=""):
    """One result from the two passes. `result` is the page check's JSON, or None."""
    ran = result is not None
    out = result or {"tool": "site-optimization", "version": VERSION, "profile": ctx.profile.get("_names") or [],
                     "counts": {}, "limits": checkup.LIMITS, "fix_first": [], "worth_fixing": [],
                     "easier_reading": [], "questions": [], "web_team": [], "items": [], "needs_look": [],
                     "manual_checks": [{"check": a, "how": b} for a, b in checkup.MANUAL_CHECKS]}
    out["site"], out["date"] = DRAFT, datetime.date.today().isoformat()
    for key in ("page", "pages_checked", "pages_failed", "pages_not_reached"):
        out.pop(key, None)

    # The engine's items: drop what is about the wrapper, and header findings on a table the
    # markup pass says should not be a table. Give the rest their line in the draft.
    choices = [f for f in findings if f["suppresses"] and f["node"] is not None]
    kept = []
    for item in out.get("items") or []:
        node = _node_of(draft, item)
        gone = item.get("check") in WRAPPER_ARTIFACTS or (node is not None and any(
            item.get("check") in f["suppresses"] and _inside(node, f["node"]) for f in choices))
        if gone:
            _take_out(out, item)
            continue
        item["page"] = DRAFT
        item["html"] = re.sub(r'\s%s="\d+"' % MARK, "", item.get("html") or "")
        if node is not None:
            item["line"] = node.line
            if node.block:
                item["block"] = block_label(node.block)
        item["_node"] = node
        kept.append(item)

    # The markup findings: all of them when no browser ran; otherwise those the browser pass
    # does not make, unless it reported the same thing on the same element.
    for f in findings:
        if ran and f["in_browser"]:
            continue
        same = {f["check"]} | ({"table-layout"} if f["check"] == "table-pairs" else set())
        if f["node"] is not None and any(i.get("_node") is f["node"] and i.get("check") in same for i in kept):
            continue
        item = static_item(ctx, f)
        _put_in(out, ctx, item)
        kept.append(item)
    for item in kept:
        item.pop("_node", None)
    out["items"] = kept

    for name in GROUP_LISTS:
        if name not in out:
            continue
        for g in out[name]:
            g["score"] = HARM_WEIGHT.get(g.get("harm"), 3) * max(1, g.get("pages") or 1)
            g["example_pages"] = [DRAFT]
        out[name].sort(key=lambda g: (-g["score"], g.get("harm", 3), g.get("title", "")))
        out.setdefault("counts", {})[COUNT_OF[name]] = sum(g.get("places", 0) for g in out[name])

    notes = notes_for(draft)
    if ran:
        notes.insert(0, "Scripts in the draft were not run and nothing was loaded from the internet: images, "
                        "embedded frames and fonts from other addresses were blocked.")
        notes.append("The draft was drawn without your site's theme, so contrast results cover only colors set "
                     "in the draft itself. The theme's colors, fonts and layout need the preview or the "
                     "published page.")
    else:
        notes.insert(0, why_no_browser or "The browser check was skipped.")
    out["draft"] = {"markup": draft.kind, "title": draft.title, "browser": ran, "scripts_run": False,
                    "notes": notes, "not_checked": [] if ran else list(NEEDS_A_BROWSER)}
    return out


def check_draft(markup, title=None, lang="en", profile=None, chrome_path=None, use_browser=True):
    """Both passes on one draft; returns the merged result."""
    draft = Draft(markup)
    ctx = context(profile)
    findings = static_findings(draft)
    result, why = None, "The browser check was turned off, so the draft was checked from its markup only."
    if use_browser:
        if browser.find_chrome(chrome_path):
            result, err = browser_pass(draft, title or draft.title, lang, profile, chrome_path)
            why = ("The browser check did not finish (%s), so the draft was checked from its markup only."
                   % err) if err else ""
        else:
            why = ("No Chrome, Edge or Chromium browser was found on this computer, so the draft was checked "
                   "from its markup only and everything that needs the page drawn was skipped.")
    out = merge(draft, findings, result, ctx, why)
    out["draft"]["title"] = title or draft.title
    return out


def audit(markup):
    """The markup pass alone: [{check, text, detail, line, block, in_browser}, ...]."""
    return [{k: v for k, v in f.items() if k not in ("node", "suppresses", "html")}
            for f in static_findings(Draft(markup))]


def main(argv=None):
    ap = argparse.ArgumentParser(prog="page_check.py draft", description="Check page content before it is "
                                 "published: classic-editor HTML or block-editor markup.")
    ap.add_argument("source", help="a file holding the draft, or - to read it from standard input")
    ap.add_argument("--title", help="the page's title, used as its Heading 1")
    ap.add_argument("--lang", default="en", help="the language the page is written in (default: en)")
    ap.add_argument("--profile", action="append", help="an organization profile by name or path")
    ap.add_argument("--chrome", help="path to Chrome, Edge or Chromium if it is not found automatically")
    ap.add_argument("--markup-only", action="store_true", help="skip the browser pass")
    ap.add_argument("--out", help="write the JSON here instead of printing it")
    args = ap.parse_args(argv)
    if args.source == "-":
        markup = sys.stdin.buffer.read().decode("utf-8", "replace")
    else:
        if not os.path.isfile(args.source):
            sys.exit("There is no file at %s." % args.source)
        with open(args.source, encoding="utf-8", errors="replace") as fh:
            markup = fh.read()
    if not markup.strip():
        sys.exit("The draft is empty, so there is nothing to check.")
    out = check_draft(markup, args.title, args.lang, args.profile, args.chrome, not args.markup_only)
    out["draft"]["source"] = "standard input" if args.source == "-" else os.path.basename(args.source)
    text = json.dumps(out, indent=1)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(text)
        print(args.out)
    else:
        print(text)
    return 0
