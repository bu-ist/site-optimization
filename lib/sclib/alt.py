"""Alt text: the pieces more than one skill can use.

What state an image's alt text is in, which copy of an image to fetch so it can be looked at,
how large an image file is in pixels, and whether a drafted alt text states facts that a person
has to check. No network and no files here; the alt-text skill's script does those.
"""

import html
import os
import re
import struct
import urllib.parse

# ---------------------------------------------------------------- the state of an alt

FILE_ALT = re.compile(r"\.(jpe?g|png|gif|webp|svg|bmp|tiff?|heic|avif)$|^(img|dsc|dscn|dcim|pxl|mvimg|screenshot|screen shot)[-_ ]?\d", re.I)
WORD_ALT = re.compile(r"^(image|img|photo|photograph|picture|pic|graphic|logo|banner|icon|thumbnail|untitled|spacer|placeholder"
                      r"|click here|alt|alt text|image description|describe the photo|null|none|undefined)$", re.I)

STATES = ("missing", "empty", "placeholder", "filled")
STATE_LABEL = {"missing": "No alt text", "empty": "Empty alt text", "placeholder": "A file name or placeholder word",
               "filled": "Has a description"}


def file_stem(src):
    """The uploaded file's name without size suffix or extension: what WordPress makes the slug from."""
    name = urllib.parse.unquote(os.path.basename(urllib.parse.urlparse(src).path))
    return re.sub(r"(?:-\d+x\d+|-scaled|-rotated|-e\d{10,})*\.\w+$", "", name)


def in_mode(mode, state):
    """Whether an inventory in this mode lists an image in this alt state ($want in alt-inventory.php)."""
    if mode == "review":
        return state in ("filled", "placeholder")
    if mode == "fill":
        return state != "filled"
    return True


def state_of(alt, src=""):
    """missing, empty, placeholder (a file name or a placeholder word: alt text in name only)
    or filled. Same rules as $alt_state in alt-inventory.php."""
    if alt is None:
        return "missing"
    text = html.unescape(alt).strip()
    if not text:
        return "empty"
    if FILE_ALT.search(text) or WORD_ALT.match(text):
        return "placeholder"
    if src:
        base = file_stem(src)

        def norm(v):
            return " ".join(re.sub(r"[-_]+", " ", v).lower().split())
        if base and norm(base) == norm(text):
            return "placeholder"
    return "filled"


def alt_counts(records):
    """How many images are in each alt state. The before and after check is this, run twice."""
    out = {s: 0 for s in STATES}
    for r in records:
        if r.get("alt_state") in out:
            out[r["alt_state"]] += 1
    out["images"] = len(records)
    return out


# ---------------------------------------------------------------- image files

def image_size(data):
    """(format, width, height) read from the first bytes of a PNG, JPEG, GIF or WebP file, or
    None for anything else (SVG, AVIF, HEIC, a web page served in place of an image)."""
    if len(data) >= 24 and data[:8] == b"\x89PNG\r\n\x1a\n" and data[12:16] == b"IHDR":
        w, h = struct.unpack(">II", data[16:24])
        return "png", w, h
    if len(data) >= 10 and data[:6] in (b"GIF87a", b"GIF89a"):
        w, h = struct.unpack("<HH", data[6:10])
        return "gif", w, h
    if len(data) >= 30 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        kind = data[12:16]
        if kind == b"VP8 " and data[23:26] == b"\x9d\x01\x2a":
            w, h = struct.unpack("<HH", data[26:30])
            return "webp", w & 0x3FFF, h & 0x3FFF
        if kind == b"VP8L" and data[20] == 0x2F:
            bits = struct.unpack("<I", data[21:25])[0]
            return "webp", (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
        if kind == b"VP8X":
            return "webp", int.from_bytes(data[24:27], "little") + 1, int.from_bytes(data[27:30], "little") + 1
        return None
    if data[:2] == b"\xff\xd8":
        # JPEG: walk the segments to the frame header (SOF), which holds the size. EXIF data
        # and an embedded thumbnail come first, so the header can be far into the file.
        i = 2
        while i + 9 < len(data):
            if data[i] != 0xFF:
                i += 1
                continue
            marker = data[i + 1]
            if marker == 0xFF:
                i += 1
                continue
            if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
                i += 2
                continue
            if marker in (0xD9, 0xDA):
                break
            length = struct.unpack(">H", data[i + 2:i + 4])[0]
            if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
                h, w = struct.unpack(">HH", data[i + 5:i + 9])
                return "jpeg", w, h
            i += 2 + length
    return None


EXTENSION = {"png": ".png", "jpeg": ".jpg", "gif": ".gif", "webp": ".webp"}
SIZE_SUFFIX = re.compile(r"-(\d+)x(\d+)(?=\.\w+$)")


def name_size(url):
    """(width, height) from WordPress's size suffix in a file name (photo-300x200.jpg), or None."""
    m = SIZE_SUFFIX.search(urllib.parse.urlparse(url or "").path)
    return (int(m.group(1)), int(m.group(2))) if m else None


def original_of(src):
    """The uploaded original of a WordPress size (photo-300x200.jpg -> photo.jpg), or None."""
    u = urllib.parse.urlparse(src)
    path = SIZE_SUFFIX.sub("", u.path)
    return u._replace(path=path).geturl() if path != u.path else None


def parse_srcset(srcset, base=""):
    """[(absolute URL, width)] for each candidate with a width descriptor ("photo-300x200.jpg 300w").
    Density descriptors (2x) say nothing about pixels and are left out."""
    out = []
    for url, w in re.findall(r"(\S+)\s+(\d+)w(?=\s*,|\s*$)", srcset or ""):
        url = url.lstrip(",")
        if url and not url.startswith("data:"):
            out.append((urllib.parse.urljoin(base, url), int(w)))
    return out


def _int(v):
    try:
        return int(str(v).strip())
    except (TypeError, ValueError):
        return None


def candidates(src, srcset="", width=None, height=None, media=None, base=""):
    """Every copy of one image that the page or its Media Library record names, as
    [{"url", "w", "h", "from"}]. `w` and `h` are None when nothing says how big the copy is.

    src, srcset, width, height: the <img> as the page delivers it.
    media: the image's record from the WordPress REST API (source_url, media_details), if known.
    """
    out, seen = [], {}

    def add(url, w, h, origin):
        if not url or url.startswith("data:"):
            return
        url = urllib.parse.urljoin(base, url)
        if url in seen:
            c = seen[url]
            c["w"], c["h"] = c["w"] or w, c["h"] or h
            return
        seen[url] = {"url": url, "w": w, "h": h, "from": origin}
        out.append(seen[url])

    named = name_size(src) or (None, None)
    add(src, named[0], named[1], "page")
    for url, w in parse_srcset(srcset, base):
        n = name_size(url)
        add(url, w, n[1] if n and n[0] == w else None, "srcset")
    details = (media or {}).get("media_details") or {}
    for size in (details.get("sizes") or {}).values():
        if isinstance(size, dict):
            add(size.get("source_url"), _int(size.get("width")), _int(size.get("height")), "library")
    if (media or {}).get("source_url"):
        add(media["source_url"], _int(details.get("width")), _int(details.get("height")), "library")
    if src and original_of(src):
        add(original_of(src), None, None, "original")
    # A copy known only by its width gets its height from the image's shape, taken from any
    # copy with both, or from the width and height attributes of the tag.
    ratio = next((c["h"] / c["w"] for c in out if c["w"] and c["h"]), None)
    if ratio is None and _int(width) and _int(height):
        ratio = _int(height) / _int(width)
    for c in out:
        if c["w"] and not c["h"] and ratio:
            c["h"] = int(round(c["w"] * ratio))
    return out


def long_side(c):
    return max(c.get("w") or 0, c.get("h") or 0)


def pick_order(cands, target=1024, floor=400):
    """The copies to try, best first.

    Best is the largest copy no longer than `target` on its long side: big enough to read a
    flyer's text, small enough to send. A copy under `floor` is a thumbnail, so a larger one is
    tried before it: the closest above `target`, then copies of unknown size (the original).
    Callers stop at the first that downloads within their byte limit.
    """
    known = [c for c in cands if long_side(c)]
    under = sorted((c for c in known if long_side(c) <= target), key=long_side, reverse=True)
    over = sorted((c for c in known if long_side(c) > target), key=long_side)
    unknown = [c for c in cands if not long_side(c)]
    good = [c for c in under if long_side(c) >= floor]
    small = [c for c in under if long_side(c) < floor]
    return good + over + unknown + small


# ---------------------------------------------------------------- facts a person must check

_MONTHS = ("January|February|March|April|May|June|July|August|September|October|November|December|"
           r"Jan\.?|Feb\.?|Mar\.?|Apr\.?|Jun\.?|Jul\.?|Aug\.?|Sept?\.?|Oct\.?|Nov\.?|Dec\.?")
_DAYS = "Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday"
DATE = re.compile(r"\b(?:%s|%s)\b|\b\d{1,2}[/.]\d{1,2}(?:[/.]\d{2,4})?\b|\b(?:19|20)\d\d\b|"
                  r"\b\d{1,2}(?::\d\d)?\s*(?:[ap]\.?m\.?)(?!\w)|\b(?:noon|midnight)\b" % (_MONTHS, _DAYS))
NUMBER = re.compile(r"\d|\b(?:two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|dozen|twenty|thirty|forty|"
                    r"fifty|sixty|seventy|eighty|ninety|hundred|thousand|million|billion|half|percent)\b", re.I)
QUOTED = re.compile(r"[\"“”‘]|(?<!\w)'(?=\w)")
_WORD = re.compile(r"[^\W\d_][\w'’-]*")


def _proper_nouns(text):
    """Words that read as a name: capitalized where a sentence would not capitalize them, or two
    capitalized words in a row at the start ("Jane Doe at her desk"). A single capitalized first
    word tells nothing, which is why the drafting step also sets the flag itself."""
    words = [(m.group(0), m.start(), m.end()) for m in _WORD.finditer(text)]
    hits = []
    for n, (w, start, end) in enumerate(words):
        if not w[0].isupper() or w in ("I", "A"):
            continue
        before = text[:start].rstrip()
        opens = not before or before[-1] in ".!?:;"
        if not opens:
            hits.append(w)
        elif n + 1 < len(words) and words[n + 1][0][0].isupper() and not text[end:words[n + 1][1]].strip():
            hits.append(w)
    return hits


def fact_reasons(text, proposal=None):
    """Why a person has to check this alt text before accepting it, as a list of short phrases;
    empty when the text states nothing checkable. A describer working from pixels gets names,
    numbers, dates and transcribed words wrong in ways that look right, and only someone who
    knows the image can catch it."""
    text = " ".join((text or "").split())
    p = proposal or {}
    out = []
    if text and _proper_nouns(text):
        out.append("a name or place")
    if NUMBER.search(text):
        out.append("a number")
    if DATE.search(text):
        out.append("a date or time")
    if (text and QUOTED.search(text)) or (p.get("text_in_image") or "").strip() or (p.get("instructions_in_image") or "").strip():
        out.append("words from the image")
    return out


def needs_fact_check(proposal):
    """True when the drafting step set confirm_facts, or the proposed text trips fact_reasons.
    The script can add the flag and never removes one."""
    p = proposal or {}
    if p.get("confirm_facts"):
        return True
    return bool(fact_reasons("" if p.get("decorative") else p.get("proposed_alt"), p))
