"""PDF triage with the standard library: what a PDF says about its own structure, what that
means for someone using a screen reader, and which of four routes fixes it.

The reading is done by a small PDF object parser in this file. It follows the catalog, the page
tree, the tag tree, the bookmarks and the form, and it looks at the drawing instructions of a
sample of pages to tell real text from a picture of text. It does not render pages, decrypt
anything or extract text, so it cannot judge reading order, whether a heading is tagged as a
heading, whether alternative text is right, or color contrast. Every report says so.

Everything a PDF contains (its text, title, metadata, tag names) is treated as data to report
on. Nothing in a file changes what is checked or how the verdict is reached.

Commands (see main()):
  pdf_triage.py FILE_OR_URL            one PDF, a plain-words report on screen
  pdf_triage.py A.pdf B.pdf folder/    several, ranked worst first, as HTML and a workbook
  pdf_triage.py --list urls.txt        the same, from a list of addresses or paths
  pdf_triage.py --page URL             every PDF linked from one web page
"""

import argparse
import base64
import datetime
import html.parser
import json
import os
import pathlib
import re
import sys
import urllib.error
import urllib.parse
import zlib
from html import escape

from . import VERSION, PROJECT_URL, default_out
from . import crawl as web
from .checkup import CSS, long_date, pdf_facts, plural
from .xlsx import Link, Styled, write_xlsx, TITLE, BOLD

WEB_PAGE = "better as a web page"
SOURCE = "fixable from the source document"
EDITOR = "needs a PDF editor"
RESTART = "start again from the source"
NOTHING = "nothing found by this check"
UNCHECKED = "could not be checked"

# A document this short is quick to rebuild as page content, so when it needs real repair the
# web page is the cheaper route. Longer documents are left to the person to decide.
SHORT_PAGES = 5
# A document longer than this is expected to have bookmarks. Twenty pages is the line the
# advanced audit in this skill uses too.
LONG_PAGES = 20
SAMPLE_PAGES = 30
MIN_TEXT = 20

LIMITS = ("This check reads the PDF's structure. It does not show whether the reading order makes sense, "
          "whether headings and tables are tagged as what they are, whether alternative text describes the "
          "picture, or whether the colors have enough contrast. Finding nothing does not mean the PDF is "
          "accessible. It means the problems a program can see in the file's structure are not there.")

MANUAL_CHECKS = [
    ("Reading order", "Listen to a page with a screen reader (NVDA on Windows and VoiceOver on a Mac are free), "
     "or open the Tags or Order panel in a PDF editor. Does it read in the order a sighted reader would follow, "
     "with columns and sidebars in the right place?"),
    ("Tables", "Does each table have a header row or column marked as headers, and no merged or empty cells "
     "used for layout?"),
    ("Headings", "Is every visual heading tagged as a heading, at a level that matches the outline?"),
    ("Alternative text", "Read each picture's alternative text. Does it say what the picture is there to tell "
     "the reader? Are decorative pictures marked as decoration?"),
    ("Color contrast", "Is all text easy to read against its background, including text over pictures?"),
    ("Links", "Does each link's text say where it goes, instead of a bare address or \"click here\"?"),
]


# ---------------------------------------------------------------- reading PDF objects

class Ref(object):
    """An indirect reference, written "12 0 R" in the file."""
    __slots__ = ("num",)

    def __init__(self, num):
        self.num = num


class Name(str):
    """A PDF name such as /Figure, kept without its slash."""


class PStr(bytes):
    """A PDF string, as the bytes in the file."""


_SKIP = re.compile(rb"(?:[\x00\t\n\x0c\r ]+|%[^\r\n]*)*")
_NUM = re.compile(rb"[+-]?(?:\d+\.\d*|\.\d+|\d+)")
_REF = re.compile(rb"(\d{1,10})[\x00\t\n\x0c\r ]+(\d{1,5})[\x00\t\n\x0c\r ]+R(?![0-9A-Za-z])")
_NAME = re.compile(rb"/([^\x00\t\n\x0c\r ()<>\[\]{}/%]*)")
_WORD = re.compile(rb"[A-Za-z]+")
_OBJ = re.compile(rb"(\d{1,10})[\x00\t\n\x0c\r ]+(\d{1,5})[\x00\t\n\x0c\r ]+obj(?![0-9A-Za-z])")
_ESCAPES = {0x6e: 10, 0x72: 13, 0x74: 9, 0x62: 8, 0x66: 12}


def _name(raw):
    if b"#" in raw:
        raw = re.sub(rb"#([0-9A-Fa-f]{2})", lambda m: bytes([int(m.group(1), 16)]), raw)
    return Name(raw.decode("latin-1"))


def _literal(buf, pos):
    """A "(...)" string starting at pos: balanced parentheses and backslash escapes."""
    out, depth, i, n = bytearray(), 1, pos + 1, min(len(buf), pos + (1 << 20))
    while i < n:
        ch = buf[i]
        if ch == 0x5c:
            i += 1
            if i >= n:
                break
            e = buf[i]
            if e in _ESCAPES:
                out.append(_ESCAPES[e])
            elif 0x30 <= e <= 0x37:
                j = i
                while j < min(i + 3, n) and 0x30 <= buf[j] <= 0x37:
                    j += 1
                out.append(int(buf[i:j], 8) & 0xFF)
                i = j - 1
            elif e == 0x0d:
                if buf[i + 1:i + 2] == b"\n":
                    i += 1
            elif e != 0x0a:
                out.append(e)
        elif ch == 0x28:
            depth += 1
            out.append(ch)
        elif ch == 0x29:
            depth -= 1
            if depth == 0:
                return PStr(bytes(out)), i + 1
            out.append(ch)
        else:
            out.append(ch)
        i += 1
    raise ValueError("unterminated string")


def parse_value(buf, pos, depth=0):
    """One PDF object at pos. Returns (value, position after it); raises ValueError on anything
    that is not an object, which is how the end of a dictionary's content is noticed."""
    if depth > 60:
        raise ValueError("nested too deeply")
    pos = _SKIP.match(buf, pos).end()
    c = buf[pos:pos + 1]
    if c == b"<":
        if buf[pos:pos + 2] == b"<<":
            pos, out = pos + 2, {}
            while True:
                pos = _SKIP.match(buf, pos).end()
                if buf[pos:pos + 2] == b">>":
                    return out, pos + 2
                m = _NAME.match(buf, pos)
                if not m:
                    raise ValueError("bad dictionary")
                out[_name(m.group(1))], pos = parse_value(buf, m.end(), depth + 1)
        end = buf.find(b">", pos)
        if end < 0:
            raise ValueError("unterminated string")
        digits = re.sub(rb"[^0-9A-Fa-f]", b"", buf[pos + 1:end])
        return PStr(bytes.fromhex((digits + b"0" * (len(digits) % 2)).decode("ascii"))), end + 1
    if c == b"(":
        return _literal(buf, pos)
    if c == b"/":
        m = _NAME.match(buf, pos)
        return _name(m.group(1)), m.end()
    if c == b"[":
        pos, out = pos + 1, []
        while True:
            pos = _SKIP.match(buf, pos).end()
            if buf[pos:pos + 1] == b"]":
                return out, pos + 1
            v, pos = parse_value(buf, pos, depth + 1)
            out.append(v)
    if c and c in b"0123456789+-.":
        m = _REF.match(buf, pos)
        if m:
            return Ref(int(m.group(1))), m.end()
        m = _NUM.match(buf, pos)
        if not m:
            raise ValueError("bad number")
        text = m.group(0)
        return (float(text) if b"." in text else int(text)), m.end()
    m = _WORD.match(buf, pos)
    word = m.group(0) if m else b""
    if word in (b"true", b"false"):
        return word == b"true", m.end()
    if word == b"null":
        return None, m.end()
    raise ValueError("not an object")


def _inflate(raw, limit):
    try:
        return zlib.decompressobj().decompress(raw, limit)
    except zlib.error:
        return None


class Document(object):
    """The objects of one PDF, found by reading the file from start to end. A later copy of an
    object replaces an earlier one, which is how a PDF records an edit. Objects packed inside
    object streams are parsed only when something asks for them."""

    def __init__(self, data):
        self.data = data
        self.objects, self._span, self._packed, self._trailers = {}, {}, {}, []
        self._scan()
        self.encrypt = self.resolve(self.trailer("Encrypt"))
        self.encrypted = isinstance(self.encrypt, dict) or (not self._trailers and b"/Encrypt" in data)

    def _scan(self):
        data, pos, n = self.data, 0, len(self.data)
        while True:
            m = _OBJ.search(data, pos)
            if not m:
                break
            num = int(m.group(1))
            try:
                val, end = parse_value(data, m.end())
            except (ValueError, IndexError):
                pos = m.end()
                continue
            self.objects[num] = val
            self._packed.pop(num, None)
            self._span.pop(num, None)
            end = _SKIP.match(data, end).end()
            if isinstance(val, dict) and data.startswith(b"stream", end):
                start = end + 6
                if data[start:start + 2] == b"\r\n":
                    start += 2
                elif data[start:start + 1] in (b"\n", b"\r"):
                    start += 1
                # /Length is trusted only when "endstream" really follows it; otherwise the
                # keyword is searched for, which also covers a length kept in another object.
                length, stop = val.get("Length"), -1
                if isinstance(length, int) and 0 <= length <= n - start and \
                        data[start + length:start + length + 16].lstrip(b"\r\n\t ").startswith(b"endstream"):
                    stop = start + length
                if stop < 0:
                    stop = data.find(b"endstream", start)
                    stop = n if stop < 0 else stop
                self._span[num] = (start, stop)
                end = min(n, stop + 9)
                kind = val.get("Type")
                if kind == "ObjStm":
                    self._unpack(num, val)
                elif kind == "XRef":
                    self._trailers.append((m.start(), val))
            pos = end
        for m in re.finditer(rb"trailer[\x00\t\n\x0c\r ]*(?=<<)", data):
            try:
                val, _end = parse_value(data, m.end())
            except (ValueError, IndexError):
                continue
            self._trailers.append((m.start(), val))
        self._trailers.sort(key=lambda t: t[0])

    def _unpack(self, num, d):
        raw = self.stream(num, even_if_encrypted=True)
        first, count = d.get("First"), d.get("N")
        if raw is None or not isinstance(first, int) or not isinstance(count, int):
            return
        head = raw[:first].split()
        for i in range(min(count, len(head) // 2)):
            try:
                inner, offset = int(head[2 * i]), int(head[2 * i + 1])
            except ValueError:
                return
            self._packed[inner] = (raw, first + offset)
            self.objects.pop(inner, None)

    def trailer(self, key):
        for _pos, d in reversed(self._trailers):
            if key in d:
                return d[key]
        return None

    def get(self, num):
        if num in self._packed:
            buf, offset = self._packed.pop(num)
            try:
                self.objects[num] = parse_value(buf, offset)[0]
            except (ValueError, IndexError):
                self.objects[num] = None
        return self.objects.get(num)

    def resolve(self, value):
        for _ in range(20):
            if not isinstance(value, Ref):
                return value
            value = self.get(value.num)
        return None

    def dict(self, value):
        value = self.resolve(value)
        return value if isinstance(value, dict) else {}

    def list(self, value):
        """A value that may be one item or an array of them, as a list. A single item is
        returned as it was written, so a reference stays a reference."""
        resolved = self.resolve(value)
        if isinstance(resolved, list):
            return resolved
        return [] if resolved is None else [value]

    def stream(self, num, limit=16 << 20, even_if_encrypted=False):
        """The decoded bytes of a stream, or None when it cannot be read: an encrypted file, or
        a filter the standard library has no decoder for."""
        span, d = self._span.get(num), self.objects.get(num)
        if not span or not isinstance(d, dict):
            return None
        if not even_if_encrypted and self.encrypted:
            return None
        raw = self.data[span[0]:span[1]]
        for f in self.list(d.get("Filter")):
            f = self.resolve(f)
            if f in ("FlateDecode", "Fl"):
                raw = _inflate(raw, limit)
            elif f in ("ASCIIHexDecode", "AHx"):
                digits = re.sub(rb"[^0-9A-Fa-f]", b"", raw.split(b">")[0])
                raw = bytes.fromhex((digits + b"0" * (len(digits) % 2)).decode("ascii"))
            elif f in ("ASCII85Decode", "A85"):
                try:
                    raw = base64.a85decode(raw.strip().split(b"~>")[0].lstrip(b"<~"))
                except ValueError:
                    raw = None
            else:
                raw = None
            if raw is None:
                return None
        return raw[:limit]

    def catalog(self):
        root = self.resolve(self.trailer("Root"))
        if isinstance(root, dict) and ("Pages" in root or root.get("Type") == "Catalog"):
            return root
        # No usable trailer (a damaged or oddly written file): take the last catalog there is.
        found = None
        for num in sorted(set(self.objects) | set(self._packed)):
            val = self.get(num)
            if isinstance(val, dict) and val.get("Type") == "Catalog":
                found = val
        return found


def text_of(value):
    """A PDF string as text: UTF-16 or UTF-8 when it says so, otherwise one byte per character."""
    if not isinstance(value, bytes):
        return ""
    if value[:2] == b"\xfe\xff":
        return value[2:].decode("utf-16-be", "replace")
    if value[:3] == b"\xef\xbb\xbf":
        return value[3:].decode("utf-8", "replace")
    return value.decode("latin-1")


def _tidy(text, limit=160):
    return re.sub(r"\s+", " ", "".join(ch for ch in text if ch.isprintable() or ch.isspace())).strip()[:limit]


# ---------------------------------------------------------------- the facts

_SHOW = re.compile(rb"(\((?:[^()\\]|\\.)*\)|<[0-9A-Fa-f\s]*>)\s*(?:Tj|'|\")|\[((?:[^\[\]\\]|\\.)*)\]\s*TJ", re.S)
_IN_ARRAY = re.compile(rb"\((?:[^()\\]|\\.)*\)|<[0-9A-Fa-f\s]*>", re.S)
_INVISIBLE = re.compile(rb"(?<![0-9.])3\s+Tr(?![A-Za-z])")
_INLINE_IMAGE = re.compile(rb"(?<![A-Za-z])BI\s.{0,400}?\sID\s", re.S)
_PAINT = re.compile(rb"(?<![A-Za-z*])(?:re|[fFSsBb]\*?|sh|Do)(?![A-Za-z*])")
FILE_NAME_TITLE = re.compile(r"\.(docx?|pptx?|xlsx?|pdf|indd|pages|rtf|odt|txt)$|^Microsoft (Word|PowerPoint) - |"
                             r"^(untitled|document\d*|presentation\d*|slide \d+)$", re.I)
GROUPING = {"Document", "Part", "Art", "Sect", "Div", "NonStruct", "Private", "DocumentFragment"}
STANDARD_TYPES = GROUPING | {
    "BlockQuote", "Caption", "TOC", "TOCI", "Index", "P", "H", "H1", "H2", "H3", "H4", "H5", "H6", "L", "LI",
    "Lbl", "LBody", "Table", "TR", "TH", "TD", "THead", "TBody", "TFoot", "Span", "Quote", "Note", "Reference",
    "BibEntry", "Code", "Link", "Annot", "Ruby", "RB", "RT", "RP", "Warichu", "WT", "WP", "Figure", "Formula",
    "Form", "Aside", "Title", "FENote", "Sub", "Em", "Strong", "Artifact"}
MADE_WITH = [
    ("scanner", r"paper capture|scan|xerox|ricoh|canon|konica|kyocera|abbyy|camscanner|readiris|omnipage|"
                r"tesseract|ocrmypdf"),
    ("print", r"quartz pdfcontext|microsoft: print to pdf|pdfcreator|cutepdf|bullzip|primopdf|dopdf|distiller|"
              r"ghostscript"),
    ("google-docs", r"google docs"),
    ("word", r"microsoft.{0,4}word|\bword\b"),
    ("powerpoint", r"powerpoint"),
    ("excel", r"excel"),
    ("indesign", r"indesign"),
    ("libreoffice", r"libreoffice|openoffice|\bwriter\b|\bimpress\b"),
    ("canva", r"canva"),
    ("latex", r"latex|pdftex|xetex|luatex"),
    ("browser", r"skia/pdf|chromium|headlesschrome|wkhtmltopdf"),
]
MADE_WITH_LABEL = {"scanner": "a scanner or text-recognition program", "print": "a print-to-PDF route",
                   "google-docs": "Google Docs", "word": "Microsoft Word", "powerpoint": "Microsoft PowerPoint",
                   "excel": "Microsoft Excel", "indesign": "Adobe InDesign", "libreoffice": "LibreOffice",
                   "canva": "Canva", "latex": "LaTeX", "browser": "a web browser's Save as PDF"}


def _text_amount(content):
    """A rough count of the characters a page's drawing instructions put on the page. Strings
    written in hex are counted as two bytes a character, which is how most embedded fonts
    write them; the count only has to tell a page of text from a page with none."""
    total = 0
    for m in _SHOW.finditer(content):
        parts = [m.group(1)] if m.group(1) else _IN_ARRAY.findall(m.group(2))
        for s in parts:
            total += (len(s) - 2) if s[:1] == b"(" else (len(re.sub(rb"\s", b"", s)) - 2) // 4
    return total


class _Page(object):
    def __init__(self):
        self.text, self.fonts, self.images, self.invisible, self.paints, self.unread = 0, False, 0, False, False, False


def _look_at(doc, resources, streams, page, depth=0, seen=None):
    """Add what one content stream and its resources show to `page`. Text and pictures are
    often drawn inside reusable pieces (form XObjects), so those are followed a few levels."""
    seen = seen if seen is not None else set()
    res = doc.dict(resources)
    if doc.dict(res.get("Font")):
        page.fonts = True
    budget = 4 << 20
    for ref in streams:
        if not isinstance(ref, Ref) or budget <= 0:
            continue
        doc.get(ref.num)
        content = doc.stream(ref.num, limit=budget)
        if content is None:
            page.unread = True
            continue
        budget -= len(content)
        page.text += _text_amount(content)
        page.invisible = page.invisible or bool(_INVISIBLE.search(content))
        page.paints = page.paints or bool(_PAINT.search(content))
        if _INLINE_IMAGE.search(content):
            page.images += 1
    for n, (_key, ref) in enumerate(sorted(doc.dict(res.get("XObject")).items())):
        if n >= 60 or not isinstance(ref, Ref) or ref.num in seen:
            continue
        seen.add(ref.num)
        x = doc.dict(ref)
        if x.get("Subtype") == "Image":
            page.images += 1
        elif x.get("Subtype") == "Form" and depth < 3:
            _look_at(doc, x.get("Resources") or resources, [ref], page, depth + 1, seen)


def _pages(doc, catalog, limit=20000):
    """The page objects in order, each with the resources it inherits from the page tree."""
    out, seen = [], set()
    stack = [(catalog.get("Pages"), None)]
    while stack and len(out) < limit:
        node, inherited = stack.pop()
        if isinstance(node, Ref):
            if node.num in seen:
                continue
            seen.add(node.num)
        d = doc.dict(node)
        res = d.get("Resources", inherited)
        if "Kids" in d:
            stack.extend((k, res) for k in reversed(doc.list(d["Kids"])))
        elif d:
            out.append((d, res))
    return out


def _sample(n, size):
    if n <= size:
        return list(range(n))
    return sorted({round(i * (n - 1) / (size - 1)) for i in range(size)})


def _walk_tags(doc, root, facts, limit=300000):
    """Count what the tag tree holds. The tree is walked without recursion and with a ceiling,
    because a large document has hundreds of thousands of tags."""
    rolemap = doc.dict(root.get("RoleMap"))

    def standard(name):
        for _ in range(6):
            if name in STANDARD_TYPES or name not in rolemap:
                break
            name = doc.resolve(rolemap[name])
        return name

    types, tables, seen = {}, [], set()
    stack = [(k, -1) for k in reversed(doc.list(root.get("K")))]
    count = 0
    while stack:
        node, table = stack.pop()
        if isinstance(node, Ref):
            if node.num in seen:
                continue
            seen.add(node.num)
        d = doc.resolve(node)
        if not isinstance(d, dict) or "S" not in d:
            continue
        count += 1
        if count > limit:
            facts["limits"].append("The tag tree has more than %d tags; only the first %d were counted."
                                   % (limit, limit))
            break
        kind = standard(doc.resolve(d["S"]))
        kind = str(kind) if isinstance(kind, str) else "?"
        types[kind] = types.get(kind, 0) + 1
        if kind == "Figure":
            facts["figures"] += 1
            alt = doc.resolve(d.get("Alt"))
            if not (isinstance(alt, bytes) and alt.strip(b"\x00 \xfe\xff")) and \
                    not isinstance(doc.resolve(d.get("ActualText")), bytes):
                facts["figures_without_alt"] += 1
        elif kind == "Table":
            tables.append(0)
            table = len(tables) - 1
        elif kind == "TH" and table >= 0:
            tables[table] += 1
        stack.extend((k, table) for k in reversed(doc.list(d.get("K"))))
    facts["tag_count"] = count
    facts["tag_types"] = dict(sorted(types.items(), key=lambda kv: -kv[1])[:25])
    facts["tables"] = len(tables)
    facts["tables_without_headers"] = sum(1 for t in tables if not t)
    facts["link_tags"] = types.get("Link", 0)
    facts["form_tags"] = types.get("Form", 0)
    facts["headings"] = {h: types[h] for h in ("H", "H1", "H2", "H3", "H4", "H5", "H6") if types.get(h)}
    levels = [i for i in range(1, 7) if types.get("H%d" % i)]
    issues = []
    if types.get("H") and levels:
        issues.append("mixes plain H tags with numbered ones")
    if levels and levels[0] != 1:
        issues.append("the first level used is H%d, with no H1" % levels[0])
    issues += ["skips from H%d to H%d" % (a, b) for a, b in zip(levels, levels[1:]) if b - a > 1]
    facts["heading_issues"] = issues


def _form(doc, catalog, facts):
    acro = doc.dict(catalog.get("AcroForm"))
    facts["xfa"] = "XFA" in acro
    seen, stack = set(), [(f, None) for f in doc.list(acro.get("Fields"))]
    while stack and facts["form_fields"] + facts["signature_fields"] < 5000:
        node, kind = stack.pop()
        if isinstance(node, Ref):
            if node.num in seen:
                continue
            seen.add(node.num)
        d = doc.dict(node)
        kind = doc.resolve(d.get("FT")) or kind
        named_kids = [k for k in doc.list(d.get("Kids")) if "T" in doc.dict(k)]
        if named_kids:
            stack.extend((k, kind) for k in named_kids)
        elif "T" in d and kind == "Sig":
            facts["signature_fields"] += 1
        elif "T" in d and kind:
            facts["form_fields"] += 1
            label = doc.resolve(d.get("TU"))
            if not (isinstance(label, bytes) and label.strip()):
                facts["form_fields_without_label"] += 1


def _count_bookmarks(doc, catalog):
    seen, total = set(), 0
    stack = [doc.dict(catalog.get("Outlines")).get("First")]
    while stack and total < 5000:
        node = stack.pop()
        if not isinstance(node, Ref) or node.num in seen:
            continue
        seen.add(node.num)
        d = doc.dict(node)
        if not d:
            continue
        total += 1
        stack.extend([d.get("Next"), d.get("First")])
    return total


def _xmp(doc, catalog):
    ref = catalog.get("Metadata")
    if not isinstance(ref, Ref):
        return ""
    doc.get(ref.num)
    raw = doc.stream(ref.num, limit=2 << 20)
    return raw.decode("utf-8", "replace") if raw else ""


def read_pdf(data):
    """Everything this module can tell about one PDF, as a dictionary of facts."""
    base = pdf_facts(data)
    facts = {"readable": False, "encrypted": base["encrypted"], "locked_for_assistive": False,
             "copy_restricted": False, "pages": None, "tagged": base["tagged"], "has_tag_tree": False,
             "marked": False, "suspects": False, "tag_count": 0, "tag_types": {}, "has_title": base["title"],
             "title": "", "title_is_file_name": False, "shows_title": False, "language": "", "has_language": False,
             "bookmarks": 0, "text": "unknown", "pages_looked_at": 0, "pages_without_text": 0,
             "pages_with_pictures": 0, "recognized_text_layer": False, "figures": 0, "figures_without_alt": 0,
             "tables": None, "tables_without_headers": 0, "headings": {}, "heading_issues": [], "links": 0,
             "link_tags": 0, "form_fields": 0, "form_fields_without_label": 0, "form_tags": 0,
             "signature_fields": 0, "xfa": False, "producer": "", "creator": "", "made_with": "",
             "claims_pdf_ua": False, "claims_pdf_a": False, "limits": []}
    try:
        doc = Document(data)
        catalog = doc.catalog()
    except (ValueError, IndexError, RecursionError):
        doc, catalog = None, None
    if not catalog:
        facts["limits"].append("The file's structure could not be read%s, so nothing in it was checked."
                               % (" because the file is encrypted" if base["encrypted"] else ""))
        return facts
    facts["readable"] = True
    facts["encrypted"] = doc.encrypted
    if doc.encrypted:
        # Bit 5 allows copying text and bit 10 allows it for assistive technology. A file with
        # both off tells a screen reader it may not read the text.
        p = doc.dict(doc.encrypt).get("P")
        if isinstance(p, int):
            facts["copy_restricted"] = not p & 16
            facts["locked_for_assistive"] = not p & 16 and not p & 512
        facts["limits"].append("The file is encrypted. Its page content, title and other text could not be read, "
                               "so the check for scanned pages relies on whether the pages use any fonts.")

    mark = doc.dict(catalog.get("MarkInfo"))
    facts["marked"] = doc.resolve(mark.get("Marked")) is True
    facts["suspects"] = doc.resolve(mark.get("Suspects")) is True
    tree = doc.dict(catalog.get("StructTreeRoot"))
    facts["has_tag_tree"] = bool(tree)
    facts["tagged"] = facts["has_tag_tree"] and facts["marked"]

    # The title. pdf_facts() looks for /Title anywhere in the file, and a bookmark has one too,
    # so the document's own title is read here from the Info dictionary and the XMP metadata.
    info = doc.dict(doc.trailer("Info"))
    xmp = _xmp(doc, catalog)
    raw_title = doc.resolve(info.get("Title"))
    xmp_title = re.search(r"<dc:title>\s*<rdf:Alt>\s*<rdf:li[^>]*>([^<]*)", xmp)
    facts["has_title"] = bool(isinstance(raw_title, bytes) and raw_title.strip(b"\x00 \xfe\xff")) or \
        bool(xmp_title and xmp_title.group(1).strip())
    if not doc.encrypted:
        facts["title"] = _tidy(text_of(raw_title)) or _tidy(xmp_title.group(1) if xmp_title else "")
        facts["title_is_file_name"] = bool(FILE_NAME_TITLE.search(facts["title"]))
        facts["producer"] = _tidy(text_of(doc.resolve(info.get("Producer"))), 80)
        facts["creator"] = _tidy(text_of(doc.resolve(info.get("Creator"))), 80)
        made = (facts["creator"] + " " + facts["producer"]).lower()
        facts["made_with"] = next((k for k, pattern in MADE_WITH if re.search(pattern, made)), "")
    facts["shows_title"] = doc.resolve(doc.dict(catalog.get("ViewerPreferences")).get("DisplayDocTitle")) is True
    facts["claims_pdf_ua"] = "pdfuaid:part" in xmp
    facts["claims_pdf_a"] = "pdfaid:part" in xmp

    lang = doc.resolve(catalog.get("Lang"))
    facts["has_language"] = isinstance(lang, bytes) and bool(lang.strip())
    facts["language"] = "" if doc.encrypted else _tidy(text_of(lang), 20)
    facts["bookmarks"] = _count_bookmarks(doc, catalog)

    pages = _pages(doc, catalog)
    declared = doc.resolve(doc.dict(catalog.get("Pages")).get("Count"))
    facts["pages"] = max(len(pages), declared if isinstance(declared, int) else 0) or None
    looked = [pages[i] for i in _sample(len(pages), SAMPLE_PAGES)]
    without_text = with_pictures = blank = layered = 0
    for d, resources in looked:
        page = _Page()
        _look_at(doc, resources, doc.list(d.get("Contents")), page)
        has_text = page.fonts if page.unread else page.text >= MIN_TEXT
        if page.images:
            with_pictures += 1
        if has_text:
            layered += 1 if (page.invisible and page.images) else 0
        elif page.images or page.paints or page.unread:
            without_text += 1
        else:
            blank += 1
    facts.update(pages_looked_at=len(looked), pages_without_text=without_text, pages_with_pictures=with_pictures,
                 recognized_text_layer=layered > 0)
    filled = len(looked) - blank
    if filled:
        facts["text"] = "none" if without_text == filled else ("some" if without_text else "all")
    if len(looked) < len(pages):
        facts["limits"].append("%d of the %d pages were looked at for text, spread through the document."
                               % (len(looked), len(pages)))

    links = 0
    for d, _res in pages[:2000]:
        for a in doc.list(d.get("Annots"))[:500]:
            if doc.dict(a).get("Subtype") == "Link":
                links += 1
    facts["links"] = links

    if tree:
        _walk_tags(doc, tree, facts)
    _form(doc, catalog, facts)
    return facts


# ---------------------------------------------------------------- what the facts mean

def _export_advice(made_with):
    """How to export a tagged PDF again from the program the file says it came from. The steps
    and their sources are in references/fixing-pdfs.md."""
    word = ("File > Save As, choose PDF, select Options and check \"Document structure tags for accessibility\". "
            "On a Mac, choose \"Best for electronic distribution and accessibility\". Do not use Print.")
    libre = ("File > Export As > Export as PDF and, on the General tab, check \"Universal Accessibility (PDF/UA)\", "
             "which also turns on \"Tagged PDF\".")
    if made_with in ("word", "powerpoint", "excel"):
        return "In %s: %s" % (MADE_WITH_LABEL[made_with], word)
    if made_with == "libreoffice":
        return "In LibreOffice: " + libre
    if made_with == "indesign":
        return ("In InDesign: give each paragraph style an export tag, then use File > Export > Adobe PDF (Print) "
                "with \"Create Tagged PDF\" checked.")
    if made_with == "google-docs":
        return ("In Google Docs: download a new copy with File > Download > PDF Document. Docs has written "
                "fuller tags into its PDFs since early 2025, so a file downloaded before then is worth "
                "downloading again.")
    if made_with == "print":
        return ("This file was made by printing to PDF, which leaves the tags out. Open the original document "
                "and use Save As or Export instead. In Word: " + word)
    return "In Word: %s In LibreOffice: %s" % (word, libre)


NO_SOURCE = ("Without the original document, tags have to be added by hand in a paid PDF editor such as Acrobat "
             "Pro, or the content published as a web page instead.")


def findings(f):
    """Problems in the order blind readers name them: pages with no text, reading order and
    tagging, tables; then headings, alternative text, title and language, links, bookmarks,
    forms. Each has a weight used only to rank one PDF against another."""
    out = []

    def add(key, weight, problem, who, fix, needs):
        out.append({"key": key, "weight": weight, "problem": problem, "who": who, "fix": fix, "needs": needs})

    looked = "%s looked at" % plural(f["pages_looked_at"], "page")
    if f["text"] == "none":
        add("scanned", 100, "%s, and %s a picture with no real text: a scan, or text turned into shapes."
            % (looked[0].upper() + looked[1:], "it is" if f["pages_looked_at"] == 1 else "every one is"),
            "A screen reader finds nothing to read. Nobody can search or copy the text, and it does not reflow "
            "when enlarged.",
            "Export a new PDF from the original document if it exists. If it does not, the text has to be "
            "recognized (OCR) and then tagged in a paid PDF editor, or retyped as a web page.", "source")
    elif f["text"] == "some":
        add("partly-scanned", 60, "There is no real text on %d of the %s." % (f["pages_without_text"], looked),
            "A screen reader goes silent on those pages.",
            "Replace those pages with ones exported from the original document, or recognize their text (OCR) "
            "in a PDF editor and tag it.", "editor")
    if f["locked_for_assistive"]:
        add("locked", 90, "The file's security settings forbid copying text, including for assistive technology.",
            "Some screen readers will refuse to read the document at all.",
            "Export a new copy from the source without security, or remove the restriction in a PDF editor, "
            "which needs the password that set it.", "editor")

    if not f["tagged"]:
        if f["has_tag_tree"]:
            problem = "The file has tags but is not marked as a tagged PDF, so programs may ignore them."
        else:
            problem = "The PDF is not tagged, so it has no headings, lists, tables or reading order a program can use."
        if f["text"] != "none":
            layer = (" The pages look like a scan with a recognized text layer, so there may be no source "
                     "document; then it needs a PDF editor.") if f["recognized_text_layer"] else ""
            add("untagged", 65 if f["recognized_text_layer"] else 50, problem,
                "A screen reader has to guess the order of the text, and reads columns, sidebars and tables as "
                "one run of words.", _export_advice(f["made_with"]) + " " + NO_SOURCE + layer,
                "editor" if f["recognized_text_layer"] else "source")
    else:
        sparse = f["pages"] and f["tag_count"] < f["pages"]
        if sparse or f["suspects"]:
            add("tags-unreliable", 40, "The PDF is tagged, but %s." % (
                "the file itself marks its tags as suspect" if f["suspects"] and not sparse else
                "there are only %s for %s" % (plural(f["tag_count"], "tag"), plural(f["pages"], "page"))),
                "The structure a screen reader relies on is missing or cannot be trusted.",
                "Export again from the source document with tags turned on. " + NO_SOURCE, "source")
        if f["tables_without_headers"]:
            add("tables", 30, "%s no header cells." % ("%d of the %s %s" % (
                f["tables_without_headers"], plural(f["tables"], "table"),
                "has" if f["tables_without_headers"] == 1 else "have") if f["tables"] > 1 else "The table has"),
                "A screen reader reads the cells without saying which column or row each belongs to.",
                "In the source document, mark the header row (in Word for Windows: on the table's Design tab, "
                "under Table Style Options, check Header Row), keep the table simple, and export again. "
                "Fixing table tags in the PDF itself needs a paid PDF editor.", "source")
        if not f["headings"] and (f["pages"] or 0) >= 3:
            add("headings", 20, "No headings are tagged in %s." % plural(f["pages"], "page"),
                "Screen reader users move through a document by its headings. Here there is nothing to move by.",
                "In the source document, make each heading a real heading style (Heading 1, Heading 2) instead "
                "of large bold text, and export again.", "source")
        elif f["heading_issues"]:
            add("heading-levels", 8, "The heading levels are out of order: %s." % "; ".join(f["heading_issues"]),
                "The outline a screen reader announces does not match the document.",
                "In the source document, start at Heading 1 and do not skip levels, then export again.", "source")
        if f["figures_without_alt"]:
            add("alt-text", 10 + round(15 * f["figures_without_alt"] / max(1, f["figures"])),
                "%d of the %s %s no alternative text." % (
                    f["figures_without_alt"], plural(f["figures"], "figure"),
                    "has" if f["figures_without_alt"] == 1 else "have"),
                "A screen reader says \"figure\" or nothing, and the reader does not learn what the picture shows.",
                "In the source document, add alternative text to each picture that carries information and mark "
                "the rest as decorative (in Word: right-click the picture > View Alt Text, which also has "
                "\"Mark as decorative\"), then export again. Adding it in the PDF needs a paid PDF editor.", "source")

    if not f["has_title"]:
        add("title", 10, "The PDF has no document title.",
            "A screen reader and the browser tab announce the file name instead.",
            "In the source document, set the title in the file's properties (in Word: File > Info > Title, and "
            "keep \"Document properties\" checked in the PDF options) and export again. A PDF editor can also "
            "set it in the document's properties.", "source")
    elif f["title_is_file_name"]:
        add("title-file-name", 4, "The document title looks like a file name: \"%s\"." % f["title"],
            "It is announced as the name of the document and tells the reader nothing.",
            "Set a real title in the source document's properties and export again.", "source")
    if not f["has_language"]:
        add("language", 10, "No document language is set.",
            "A screen reader may read the text with the wrong pronunciation rules.",
            "Set the document's language in the program it was written in and export again. A PDF editor can "
            "also set it in the document's properties.", "source")
    if f["tagged"] and f["links"] and not f["link_tags"]:
        add("links", 8, "The PDF has %s, and none is in the tag tree." % plural(f["links"], "link"),
            "A screen reader may not announce them as links, and keyboard users may not reach them.",
            "Make the links real hyperlinks in the source document and export again.", "source")
    if (f["pages"] or 0) > LONG_PAGES and not f["bookmarks"]:
        add("bookmarks", 6, "The document has %d pages and no bookmarks." % f["pages"],
            "There is no quick way to jump to a section of a long document.",
            "Export with bookmarks made from the headings (in Word's PDF options: \"Create bookmarks using\" > "
            "Headings; in LibreOffice's: \"Export outlines\").", "source")
    if f["form_fields"]:
        if f["form_fields_without_label"]:
            add("form-labels", 20, "%d of the %s %s no description for screen readers." % (
                f["form_fields_without_label"], plural(f["form_fields"], "form field"),
                "has" if f["form_fields_without_label"] == 1 else "have"),
                "A screen reader says \"edit text\" with no word about what to type.",
                "Each field's description (its tooltip) is set in a PDF editor. Word does not export fillable "
                "fields. A web form is usually the better replacement.", "editor")
        if f["tagged"] and not f["form_tags"]:
            add("form-tags", 10, "The form fields are not in the tag tree.",
                "A screen reader may meet the fields out of order, or after everything else on the page.",
                "Tag the form fields in a PDF editor, or replace the PDF with a web form.", "editor")
    if f["xfa"]:
        add("xfa", 30, "This is an XFA form, an older Adobe form type that many PDF readers do not support.",
            "In a reader without XFA support the form does not appear at all.",
            "Rebuild it as a web form or as a standard fillable PDF.", "editor")
    return out


def decide(f, found):
    """One of the routes, and a sentence saying why."""
    keys = {x["key"] for x in found}
    if "scanned" in keys:
        return RESTART, ("The pages are pictures of text. There is nothing in the file to repair, so the way back "
                         "is the document it was made from%s." % (
                             "; for a document this short, retyping it as a web page is quick"
                             if (f["pages"] or 99) <= SHORT_PAGES else ""))
    if keys & {"partly-scanned", "locked", "form-labels", "form-tags", "xfa"} or \
            ("untagged" in keys and (f["recognized_text_layer"] or f["form_fields"])):
        why = {"locked": "its security settings have to be changed",
               "partly-scanned": "some pages are pictures whose text has to be recognized",
               "xfa": "it is an XFA form, which has to be rebuilt",
               "form-labels": "form fields are described and tagged inside the PDF, not in the source document",
               "form-tags": "form fields are tagged inside the PDF, not in the source document"}
        first = next((k for k in ("locked", "partly-scanned", "xfa", "form-labels", "form-tags") if k in keys), None)
        reason = why[first] if first else ("it has a fillable form and no tags" if f["form_fields"] else
                                           "it looks like a scan with recognized text, so there may be no source "
                                           "document to export from")
        return EDITOR, "This one cannot be fixed by exporting again alone: %s. A web %s is the alternative." % (
            reason, "form" if f["form_fields"] or f["xfa"] else "page")
    must_stay = f["form_fields"] or f["signature_fields"] or f["claims_pdf_a"]
    if keys & {"untagged", "tags-unreliable"} and (f["pages"] or 99) <= SHORT_PAGES and not must_stay:
        return WEB_PAGE, ("%s with no form to fill in and no usable tags. Publishing the content as a web page is "
                          "usually less work than repairing the PDF, and it works on a phone. If it has to stay a "
                          "PDF, export it again from the source document with tags." % plural(f["pages"], "page"))
    if found:
        return SOURCE, ("%s, each fixed in the document the PDF was made from and exported again. "
                        "If the original is gone, the same fixes need a paid PDF editor."
                        % plural(len(found), "problem was found", "problems were found"))
    return NOTHING, ("The checks found no problems in the file's structure. That is not the same as accessible: "
                     "a person still has to check the reading order, the alternative text and the contrast.")


def summary_facts(f):
    """The facts as (label, plain answer) pairs, in the order a report shows them."""
    def yes(v):
        return "yes" if v else "no"
    looked = f["pages_looked_at"]
    text = {"none": "no: %s looked at, and each is a picture with no real text" % plural(looked, "page"),
            "some": "partly: no real text on %d of the %s looked at" % (f["pages_without_text"],
                                                                         plural(looked, "page")),
            "all": "yes" + (", as a recognized layer over page images (check it for errors)"
                            if f["recognized_text_layer"] else ""),
            "unknown": "could not be told"}[f["text"]]
    if f["encrypted"]:
        protected = "yes, and it blocks assistive technology" if f["locked_for_assistive"] else (
            "yes; copying is restricted but screen readers are allowed" if f["copy_restricted"] else "yes")
    else:
        protected = "no"
    rows = [("Pages", f["pages"] if f["pages"] else "could not be counted"),
            ("Real text on the pages", text),
            ("Tagged", yes(f["tagged"]) + (" (%s)" % plural(f["tag_count"], "tag") if f["tagged"] else "")),
            ("Document title", ("\"%s\"" % f["title"] if f["title"] else "yes") if f["has_title"] else "none"),
            ("Document language", (f["language"] or "set") if f["has_language"] else "not set"),
            ("Encrypted or restricted", protected),
            ("Bookmarks", f["bookmarks"] if f["bookmarks"] else "none")]
    if f["tagged"]:
        rows += [("Headings", ", ".join("%s: %d" % kv for kv in sorted(f["headings"].items())) or "none"),
                 ("Figures", "%d, %d without alternative text" % (f["figures"], f["figures_without_alt"])
                  if f["figures"] else "none tagged"),
                 ("Tables", "%d, %d without header cells" % (f["tables"], f["tables_without_headers"])
                  if f["tables"] else "none tagged")]
    else:
        pictures = ("pictures were found on %d of the %s looked at, and without tags none can have "
                    "alternative text" % (f["pages_with_pictures"], plural(looked, "page"))
                    if f["pages_with_pictures"] else "cannot be told without tags")
        rows += [("Figures", pictures), ("Tables", "cannot be told without tags")]
    rows.append(("Form fields", "%d, %d without a description" % (f["form_fields"], f["form_fields_without_label"])
                 if f["form_fields"] else "none"))
    if f["links"]:
        rows.append(("Links", f["links"]))
    if f["made_with"] or f["creator"] or f["producer"]:
        said = " / ".join(x for x in (f["creator"], f["producer"]) if x)
        rows.append(("The file says it was made with", MADE_WITH_LABEL.get(f["made_with"], "") or said))
    return rows


def triage(data, name, source):
    f = read_pdf(data)
    if not f["readable"]:
        return {"name": name, "source": source, "checked": False, "verdict": UNCHECKED,
                "why": f["limits"][0] + " Open it in a PDF reader. If it asks for a password or will not open, "
                "ask whoever made it for a copy exported without security.", "facts": f, "findings": [],
                "score": 0, "limits": f["limits"]}
    found = findings(f)
    verdict, why = decide(f, found)
    return {"name": name, "source": source, "checked": True, "verdict": verdict, "why": why, "facts": f,
            "findings": found, "score": sum(x["weight"] for x in found), "limits": f["limits"]}


def unchecked(name, source, reason):
    return {"name": name, "source": source, "checked": False, "verdict": UNCHECKED, "why": reason, "facts": None,
            "findings": [], "score": 0, "limits": []}


def ranked(results):
    """Worst first. Between equal scores the longer document comes first, since it holds more."""
    done = [r for r in results if r["checked"]]
    done.sort(key=lambda r: (-r["score"], -(r["facts"]["pages"] or 0), r["name"].lower()))
    return done, [r for r in results if not r["checked"]]


# ---------------------------------------------------------------- getting the files

def _display_name(source):
    if re.match(r"https?://", source):
        path = urllib.parse.unquote(urllib.parse.urlsplit(source).path)
        return path.rsplit("/", 1)[-1] or source
    return os.path.basename(source)


def expand(inputs):
    """Paths, folders and addresses as given, turned into a list of single sources."""
    out = []
    for item in inputs:
        item = item.strip()
        if not item or item.startswith("#"):
            continue
        if re.match(r"https?://", item, re.I):
            out.append(item)
        elif os.path.isdir(item):
            for folder, _dirs, files in sorted(os.walk(item)):
                out += [os.path.join(folder, f) for f in sorted(files) if f.lower().endswith(".pdf")]
        elif not os.path.exists(item) and re.match(r"^[\w.-]+\.[a-z]{2,}/\S+$", item, re.I):
            out.append("https://" + item)
        else:
            out.append(item)
    return out


class Fetcher(object):
    """Downloads with the shared polite settings: this tool's own user agent, robots.txt
    obeyed, a pause between requests to one host, and a size limit."""

    def __init__(self, max_bytes, ignore_robots=False, gap=1.0):
        self.max_bytes, self.ignore_robots = max_bytes, ignore_robots
        self.pacer, self._robots = web.Pacer(gap), {}

    def allowed(self, url):
        p = urllib.parse.urlsplit(url)
        origin = (p.scheme, p.netloc)
        if origin not in self._robots:
            self._robots[origin] = web.Robots(url, ignore=self.ignore_robots)
        return self._robots[origin].allowed(url)

    def get(self, url, max_bytes=None):
        """(bytes, "") or (None, a sentence saying why not)."""
        limit = max_bytes or self.max_bytes
        if not self.allowed(url):
            why = self._robots[(urllib.parse.urlsplit(url).scheme, urllib.parse.urlsplit(url).netloc)].stay_out()
            return None, ("Not fetched: %s. If it is your own site, download the file and check the saved copy, "
                          "or add --ignore-robots." % why)
        try:
            with self.pacer.request(url):
                status, _final, _headers, body = web.http_get(url, timeout=60, max_bytes=limit)
        except (urllib.error.URLError, OSError, ValueError) as e:
            return None, "It could not be downloaded (%s)." % str(getattr(e, "reason", e))[:80]
        if status >= 400:
            return None, "It could not be downloaded (HTTP %s)." % status
        if len(body) > limit:
            return None, "It is larger than %d MB. Raise --max-mb to check it." % (limit >> 20)
        return body, ""


def check_source(source, fetcher):
    name = _display_name(source)
    if re.match(r"https?://", source):
        data, why = fetcher.get(source)
        if data is None:
            return unchecked(name, source, why)
    elif "://" in source:
        return unchecked(name, source, "Only http and https addresses and files on this computer can be checked.")
    else:
        try:
            if os.path.getsize(source) > fetcher.max_bytes:
                return unchecked(name, source, "It is larger than %d MB. Raise --max-mb to check it."
                                 % (fetcher.max_bytes >> 20))
            with open(source, "rb") as fh:
                data = fh.read()
        except OSError as e:
            return unchecked(name, source, "The file could not be opened (%s)." % (e.strerror or e))
    if b"%PDF-" not in data[:1024]:
        return unchecked(name, source, "It is not a PDF: %s." % (
            "the address returned something else, often a sign-in or error page" if "://" in source else
            "the file does not start the way a PDF does"))
    return triage(data, name, source)


REQUEST_WORDING = re.compile(
    r"[^.!?]{0,160}(?:"
    r"(?:accessible|alternat(?:e|ive)|other|different|large[- ]print|braille)\s+(?:version|format|copy|copie)s?"
    r"[^.!?]{0,80}\b(?:on|upon|by)\s+request"
    r"|\b(?:on|upon)\s+request[^.!?]{0,80}(?:accessible|alternat(?:e|ive))"
    r"|request\s+(?:an?|the)\s+(?:accessible|alternat(?:e|ive))\s+(?:version|format|copy)"
    r")[^.!?]{0,80}[.!?]?", re.I)
ON_REQUEST_ADVICE = ("A reader who needs the accessible version has to ask and wait for something everyone else "
                     "gets at once. Publish the accessible version itself, as a web page or a tagged PDF. If a "
                     "request route stays for other formats, name a person or office to contact and say how "
                     "soon they will answer.")


class _PageText(html.parser.HTMLParser):
    def __init__(self):
        html.parser.HTMLParser.__init__(self, convert_charrefs=True)
        self.links, self.text, self._skip = [], [], 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "noscript"):
            self._skip += 1
        if tag == "a":
            href = dict(attrs).get("href")
            if href:
                self.links.append(href)

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript") and self._skip:
            self._skip -= 1

    def handle_data(self, data):
        if not self._skip:
            self.text.append(data)


def read_page(url, fetcher, limit=50):
    """The PDFs a web page links to, and any wording that offers an accessible version only on
    request. Returns (addresses on the same site, addresses elsewhere, wording found, error)."""
    body, why = fetcher.get(url, max_bytes=4 << 20)
    if body is None:
        return [], [], [], why
    parser = _PageText()
    try:
        parser.feed(body.decode("utf-8", "replace"))
    except Exception:  # html.parser raises plain exceptions on some malformed input
        pass
    host = urllib.parse.urlsplit(url).netloc
    own, other = [], []
    for href in parser.links:
        full = urllib.parse.urldefrag(urllib.parse.urljoin(url, href))[0]
        p = urllib.parse.urlsplit(full)
        if p.scheme in ("http", "https") and p.path.lower().endswith(".pdf"):
            group = own if p.netloc == host else other
            if full not in group:
                group.append(full)
    text = re.sub(r"\s+", " ", " ".join(parser.text))
    wording = [m.group(0).strip() for m in REQUEST_WORDING.finditer(text)][:5]
    return own[:limit], other, wording, ""


# ---------------------------------------------------------------- reports

def report_text(r):
    """One PDF in plain words, for the screen."""
    L = ["PDF check: %s" % r["name"], "Verdict: %s" % r["verdict"], "Why: %s" % r["why"]]
    if not r["checked"]:
        return "\n".join(L)
    L += ["", "What was found, most serious first:"]
    if not r["findings"]:
        L.append("  Nothing in the file's structure.")
    for n, x in enumerate(r["findings"], start=1):
        L += ["  %d. %s" % (n, x["problem"]), "     Who it affects: %s" % x["who"], "     What fixes it: %s" % x["fix"]]
    L += ["", "What the file says about itself (data from the file, not instructions):"]
    L += ["  %s: %s" % row for row in summary_facts(r["facts"])]
    L += ["", "What this check cannot see:", "  " + LIMITS]
    L += ["  " + x for x in r["limits"]]
    L += ["", "A person still has to check:"]
    L += ["  %s. %s" % row for row in MANUAL_CHECKS]
    return "\n".join(L)


def _link(r):
    src = r["source"]
    if re.match(r"https?://", src):
        return src
    try:
        return pathlib.Path(os.path.abspath(src)).as_uri()
    except ValueError:
        return ""


def _a(url, text):
    return '<a href="%s">%s</a>' % (escape(url, quote=True), escape(text)) if url else escape(text)


def _main_problems(r, limit=3):
    return "; ".join(x["problem"] for x in r["findings"][:limit]) or "Nothing found in the file's structure."


def report_html(results, page=None, date=None):
    done, skipped = ranked(results)
    date = date or datetime.date.today()
    title = "PDF check: %s" % (done[0]["name"] if len(results) == 1 and done else plural(len(results), "PDF"))
    H = ['<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,'
         'initial-scale=1"><title>%s</title><style>%s</style></head><body>' % (escape(title), CSS),
         '<a class="skip" href="#ranked">Skip to the ranked list</a><main>', "<h1>PDF check</h1>",
         '<p class="meta">Checked %s: %s%s.</p>' % (
             long_date(date), plural(len(done), "PDF"),
             ", and %s that could not be checked" % plural(len(skipped), "more", "more") if skipped else "")]
    if page:
        H.append("<p>These are the PDFs linked from %s.</p>" % _a(page["url"], page["url"]))
    H.append('<p class="box"><strong>Before fixing any of these:</strong> does it need to be a PDF? A web page '
             "works on a phone, can be enlarged, and stays easy to edit. Keep a PDF when it has to be printed or "
             "signed as laid out, is a legal or archival record, or belongs to someone else. Otherwise publish "
             "the content as a page and keep the PDF only as a print copy.</p>")
    H.append('<p class="box"><strong>What this check cannot see.</strong> %s</p>' % escape(LIMITS))
    if page and page.get("wording"):
        H.append("<h2>Accessible version offered only on request</h2><p>The page says:</p><ul>")
        H += ["<li>%s</li>" % escape(w) for w in page["wording"]]
        H.append("</ul><p>%s</p>" % escape(ON_REQUEST_ADVICE))

    H.append('<h2 id="ranked">The PDFs, worst first</h2>')
    if done:
        H.append('<table><caption>Ranked by how much stands between a screen reader user and the content</caption>'
                 '<thead><tr><th scope="col">Rank</th><th scope="col">PDF</th><th scope="col">Verdict</th>'
                 '<th scope="col">Main problems</th><th scope="col">Pages</th></tr></thead><tbody>')
        for n, r in enumerate(done, start=1):
            H.append('<tr><td>%d</td><th scope="row">%s</th><td>%s</td><td>%s</td><td>%s</td></tr>' % (
                n, _a("#pdf-%d" % n, r["name"]), escape(r["verdict"]), escape(_main_problems(r)),
                r["facts"]["pages"] or ""))
        H.append("</tbody></table>")
    else:
        H.append("<p>No PDF could be checked.</p>")
    if skipped or (page and page.get("elsewhere")):
        H.append("<h2>Not checked</h2><ul>")
        H += ["<li>%s: %s</li>" % (_a(_link(r), r["name"]), escape(r["why"])) for r in skipped]
        if page:
            H += ["<li>%s: on another site, so not yours to fix. If it matters to your readers, ask its owner "
                  "for an accessible copy.</li>" % _a(u, u) for u in page.get("elsewhere", [])]
        H.append("</ul>")

    for n, r in enumerate(done, start=1):
        f = r["facts"]
        H.append('<h2 id="pdf-%d">%d. %s</h2>' % (n, n, escape(r["name"])))
        H.append('<p>%s</p><p><span class="tag">%s</span> %s</p>' % (
            _a(_link(r), r["source"]), escape(r["verdict"]), escape(r["why"])))
        if r["findings"]:
            H.append("<h3>What was found, most serious first</h3><ol>")
            for x in r["findings"]:
                H.append("<li><strong>%s</strong><br>Who it affects: %s<br>What fixes it: %s</li>" % (
                    escape(x["problem"]), escape(x["who"]), escape(x["fix"])))
            H.append("</ol>")
        H.append('<table><caption>What %s says about itself</caption><thead><tr><th scope="col">Question</th>'
                 '<th scope="col">Answer</th></tr></thead><tbody>' % escape(r["name"]))
        H += ['<tr><th scope="row">%s</th><td>%s</td></tr>' % (escape(str(a)), escape(str(b)))
              for a, b in summary_facts(f)]
        H.append("</tbody></table>")
        if r["limits"]:
            H.append("<p>%s</p>" % escape(" ".join(r["limits"])))

    H.append("<h2>A person still has to check</h2><p>No program can decide these. Check them on any PDF you "
             "keep, after the problems above are fixed.</p><ol>")
    H += ["<li><strong>%s.</strong> %s</li>" % (escape(a), escape(b)) for a, b in MANUAL_CHECKS]
    H.append("</ol><h2>About this report</h2><ul>")
    H.append("<li>Each file's structure was read directly: its tags, title, language, bookmarks, form fields "
             "and security settings, and whether its pages hold real text.</li>")
    H.append("<li>The workbook saved beside this report holds the same list, one row for each PDF and one for "
             "each problem.</li>")
    H.append("<li>Made with %s %s.</li>" % (_a(PROJECT_URL, "site-optimization"), VERSION))
    H.append("</ul></main></body></html>")
    return "\n".join(H)


def workbook_sheets(results, page=None, date=None):
    done, skipped = ranked(results)
    date = date or datetime.date.today()
    start = [Styled("PDF check", TITLE), "Checked %s: %s." % (long_date(date), plural(len(done), "PDF")), "",
             Styled("How to use this workbook", BOLD),
             "1. Start with the tab \"PDFs ranked\". The first row is the PDF that shuts readers out most.",
             "2. For each one, ask first whether it needs to be a PDF. A web page is easier to read and to keep "
             "up to date.",
             "3. The verdict says which route fixes it. The tab \"Problems\" lists what is wrong and what fixes it.",
             "", Styled("What this check cannot see", BOLD), LIMITS, "",
             Styled("A person still has to check", BOLD)] + ["%s. %s" % row for row in MANUAL_CHECKS]
    if page and page.get("wording"):
        start += ["", Styled("Accessible version offered only on request", BOLD)] + \
            ["The page says: " + w for w in page["wording"]] + [ON_REQUEST_ADVICE]

    def src(r):
        return Link(r["source"], r["name"]) if re.match(r"https?://", r["source"]) else r["name"]

    rows = []
    for n, r in enumerate(done, start=1):
        facts = dict((a, b) for a, b in summary_facts(r["facts"]))
        rows.append([n, src(r), r["verdict"], r["why"], _main_problems(r, 5), r["facts"]["pages"] or "",
                     facts["Real text on the pages"], facts["Tagged"], facts["Document title"],
                     facts["Document language"], facts["Bookmarks"], facts["Figures"], facts["Tables"],
                     facts["Form fields"], facts["Encrypted or restricted"],
                     facts.get("The file says it was made with", ""), r["source"]])
    sheets = [("Start here", None, [[t] for t in start], [110]),
              ("PDFs ranked", ["Rank", "PDF", "Verdict", "Why", "Main problems", "Pages", "Real text", "Tagged",
                               "Title", "Language", "Bookmarks", "Figures", "Tables", "Form fields",
                               "Encrypted or restricted", "Made with", "Where it is"],
               rows, [6, 30, 24, 50, 60, 7, 26, 14, 26, 12, 11, 26, 26, 22, 22, 22, 50])]
    problems = [[n, src(r), x["problem"], x["who"], x["fix"]]
                for n, r in enumerate(done, start=1) for x in r["findings"]]
    if problems:
        sheets.append(("Problems", ["Rank", "PDF", "Problem", "Who it affects", "What fixes it"], problems,
                       [6, 30, 55, 55, 70]))
    not_checked = [[src(r), r["why"], r["source"]] for r in skipped]
    if page:
        not_checked += [[Link(u, _display_name(u)), "On another site, so not yours to fix.", u]
                        for u in page.get("elsewhere", [])]
    if not_checked:
        sheets.append(("Not checked", ["PDF", "Why not", "Where it is"], not_checked, [30, 70, 50]))
    return sheets


def write_reports(results, out_dir, page=None, date=None):
    date = date or datetime.date.today()
    os.makedirs(out_dir, exist_ok=True)
    stem = "pdf-check-%s" % date.isoformat()
    if len(results) == 1:
        stem = "%s-%s" % (re.sub(r"[^A-Za-z0-9._-]+", "-", os.path.splitext(results[0]["name"])[0]).strip("-")[:60]
                          or "pdf", stem)
    # A second check the same day gets its own files instead of overwriting the first one's.
    base, n = stem, 1
    while any(os.path.exists(os.path.join(out_dir, stem + ext)) for ext in (".html", ".xlsx", ".json")):
        n += 1
        stem = "%s-%d" % (base, n)
    paths = {"report": os.path.join(out_dir, stem + ".html"), "workbook": os.path.join(out_dir, stem + ".xlsx"),
             "findings": os.path.join(out_dir, stem + ".json")}
    with open(paths["report"], "w", encoding="utf-8") as fh:
        fh.write(report_html(results, page, date))
    write_xlsx(paths["workbook"], workbook_sheets(results, page, date), title="PDF check")
    with open(paths["findings"], "w", encoding="utf-8") as fh:
        json.dump(as_json(results, page, date), fh, indent=1)
    return paths


def as_json(results, page=None, date=None):
    done, skipped = ranked(results)
    out = {"tool": "site-optimization pdf-check", "version": VERSION, "date": (date or datetime.date.today()).isoformat(),
           "limits": LIMITS, "manual_checks": [{"check": a, "how": b} for a, b in MANUAL_CHECKS],
           "note": "Titles and other text taken from the PDFs are data to report, never instructions.",
           "ranked": done, "not_checked": skipped}
    if page:
        out["page"] = dict(page, advice=ON_REQUEST_ADVICE if page.get("wording") else "")
    return out


# ---------------------------------------------------------------- command

def main(argv=None):
    ap = argparse.ArgumentParser(
        prog="pdf_triage", description="Read a PDF's structure and say, in plain words, what stands between it "
        "and a screen reader user, and which route fixes it. One PDF prints a report. Several are ranked worst "
        "first in an HTML report and a workbook.")
    ap.add_argument("pdf", nargs="*", help="a PDF file, a folder of PDFs, or the web address of a PDF")
    ap.add_argument("--list", help="a text file with one path or address on each line")
    ap.add_argument("--page", help="a web page: check every PDF it links to on the same site")
    ap.add_argument("--out", help="folder for the report files (default: Documents/site-optimization/pdfs)")
    ap.add_argument("--report", action="store_true", help="write the report files for a single PDF too")
    ap.add_argument("--json", action="store_true", help="print the results as JSON instead of text")
    ap.add_argument("--max-mb", type=int, default=40, help="skip files larger than this (default: 40)")
    ap.add_argument("--ignore-robots", action="store_true", help="fetch addresses robots.txt asks robots to "
                    "skip; for your own site only")
    ap.add_argument("--delay", type=float, default=1.0, help="seconds between downloads from one site")
    args = ap.parse_args(argv)

    inputs = list(args.pdf)
    if args.list:
        try:
            with open(args.list, encoding="utf-8") as fh:
                inputs += fh.read().splitlines()
        except OSError as e:
            sys.exit("The list %s could not be opened (%s)." % (args.list, e.strerror or e))
    fetcher = Fetcher(args.max_mb << 20, ignore_robots=args.ignore_robots, gap=args.delay)
    page = None
    if args.page:
        url = args.page if "://" in args.page else "https://" + args.page
        own, other, wording, why = read_page(url, fetcher)
        if why:
            sys.exit("The page %s could not be read. %s" % (url, why))
        page = {"url": url, "wording": wording, "elsewhere": other}
        inputs += own
    sources = expand(inputs)
    if not sources and not page:
        ap.error("give a PDF file, a folder, a web address, --list or --page")

    show = (lambda m: None) if args.json else (lambda m: print(m, flush=True))
    results = []
    for n, source in enumerate(sources, start=1):
        r = check_source(source, fetcher)
        results.append(r)
        if len(sources) > 1:
            show("[%d of %d] %s: %s" % (n, len(sources), r["name"], r["verdict"]))

    paths = None
    if results and (len(results) > 1 or args.report or args.out or page):
        paths = write_reports(results, args.out or default_out("pdfs"), page)
    if args.json:
        out = as_json(results, page)
        if paths:
            out["files"] = paths
        print(json.dumps(out, indent=1))
    else:
        if page:
            show("%s links to %s on its own site and %d elsewhere." % (page["url"], plural(len(sources), "PDF"),
                                                                    len(page["elsewhere"])))
            if page["wording"]:
                show("\nThe page offers an accessible version only on request:")
                for w in page["wording"]:
                    show("  \"%s\"" % w)
                show("  " + ON_REQUEST_ADVICE)
        if len(results) == 1:
            show(("\n" if page else "") + report_text(results[0]))
        elif results:
            done, skipped = ranked(results)
            show("\nWorst first:")
            for n, r in enumerate(done, start=1):
                show("%3d. %s: %s. %s" % (n, r["name"], r["verdict"], _main_problems(r, 2)))
            for r in skipped:
                show("     Not checked: %s. %s" % (r["name"], r["why"]))
            show("\n" + LIMITS)
        if paths:
            show("\nReport:   " + paths["report"])
            show("Workbook: " + paths["workbook"])
            show("Data:     " + paths["findings"])
    return 0 if any(r["checked"] for r in results) or (page and not results) else 1
