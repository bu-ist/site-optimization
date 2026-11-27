#!/usr/bin/env bash
# The alt-text skill looks at each image before drafting, so it has to fetch a copy it can look
# at: large enough to read a flyer, small enough to send. This pins how that copy is chosen.
#
# The rules: prefer the largest WordPress size at or under 1024 pixels on its long side, found
# from the page's srcset, the Media Library record or the -WIDTHxHEIGHT in the file name; trade
# a thumbnail for something larger; never fetch a file over the byte limit, and say plainly
# when an image was skipped for size so nobody takes a draft for something that was seen.
# Sizes are read from the PNG, JPEG, GIF or WebP header with the standard library, on any
# operating system.
#
# Part one is offline. Part two serves a small site on 127.0.0.1; no request leaves this computer.
set -uo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$DIR/.." && pwd)"
[ -f "$ROOT/lib/sclib/alt.py" ] && [ -f "$ROOT/skills/alt-text/scripts/alt.py" ] || { echo "  FAIL the alt-text scripts are missing"; exit 1; }
PYTHON="${PYTHON:-python3}"

"$PYTHON" -I - "$ROOT" <<'PY'
import json, os, shutil, struct, subprocess, sys, tempfile

ROOT = sys.argv[1]
sys.path.insert(0, os.path.join(ROOT, "lib"))
sys.path.insert(0, os.path.join(ROOT, "tests"))
from sclib import alt as A
import alt_fixture

ALT = os.path.join(ROOT, "skills", "alt-text", "scripts", "alt.py")
bad = 0


def check(cond, msg):
    global bad
    if not cond:
        print("  FAIL " + msg)
        bad += 1


# ------------------------------------------------------------------ part one: offline

# Image headers.
check(A.image_size(alt_fixture.png(640, 480)) == ("png", 640, 480), "a PNG's size is read from its IHDR chunk")
check(A.image_size(b"GIF89a" + struct.pack("<HH", 320, 200) + b"\x00" * 20) == ("gif", 320, 200), "a GIF's size is read from its header")
# A JPEG as a camera writes it: an EXIF segment holding a thumbnail, which has a frame header
# of its own (160 by 120), before the picture's frame header (4000 by 3000, progressive).
thumb = b"\xff\xd8\xff\xc0" + struct.pack(">HBHHB", 17, 8, 120, 160, 3) + b"\x00" * 9 + b"\xff\xd9"
exif = b"Exif\x00\x00" + b"\x00" * 40 + thumb
jpeg = (b"\xff\xd8" + b"\xff\xe0" + struct.pack(">H", 16) + b"JFIF\x00" + b"\x00" * 9
        + b"\xff\xe1" + struct.pack(">H", 2 + len(exif)) + exif
        + b"\xff\xdb" + struct.pack(">H", 67) + b"\x00" * 65
        + b"\xff\xc2" + struct.pack(">HBHHB", 17, 8, 3000, 4000, 3) + b"\x00" * 9 + b"\xff\xda" + b"\x00" * 30)
check(A.image_size(jpeg) == ("jpeg", 4000, 3000), "a JPEG's size comes from the picture's frame header, not the EXIF thumbnail's: %r" % (A.image_size(jpeg),))
riff = lambda body: b"RIFF" + struct.pack("<I", len(body) + 4) + b"WEBP" + body
vp8x = riff(b"VP8X" + struct.pack("<I", 10) + b"\x00" * 4 + (1919).to_bytes(3, "little") + (1079).to_bytes(3, "little"))
check(A.image_size(vp8x) == ("webp", 1920, 1080), "an extended WebP's size is read")
vp8 = riff(b"VP8 " + struct.pack("<I", 30) + b"\x00\x00\x00\x9d\x01\x2a" + struct.pack("<HH", 800, 600) + b"\x00" * 10)
check(A.image_size(vp8) == ("webp", 800, 600), "a lossy WebP's size is read")
vp8l = riff(b"VP8L" + struct.pack("<I", 30) + b"\x2f" + struct.pack("<I", (1023) | (767 << 14)) + b"\x00" * 10)
check(A.image_size(vp8l) == ("webp", 1024, 768), "a lossless WebP's size is read")
check(A.image_size(b"<svg xmlns='http://www.w3.org/2000/svg'/>" + b" " * 40) is None, "an SVG has no pixel size to read")
check(A.image_size(b"<!doctype html><title>Sign in</title>" + b" " * 40) is None, "a web page served in place of an image is not an image")
check(A.image_size(b"\xff\xd8\xff\xe0\x00\x10JFIF") is None, "a JPEG cut off before its frame header gives nothing, without an error")
check(A.image_size(b"") is None, "an empty file gives nothing")

# Sizes named by WordPress.
U = "https://www.example.edu/marine/wp-content/uploads/2026/03/"
check(A.name_size(U + "reef-300x200.jpg") == (300, 200), "the size suffix in a file name is read")
check(A.name_size(U + "reef.jpg") is None and A.name_size(U + "plan-10x20-final.jpg") is None, "a name without a size suffix has none")
check(A.original_of(U + "reef-300x200.jpg") == U + "reef.jpg", "the original upload is the name without its size suffix")
check(A.original_of(U + "reef.jpg") is None, "an original has no other original")
sets = A.parse_srcset("reef-300x200.jpg 300w, reef-1024x683.jpg 1024w,reef.jpg 2400w, reef@2x.jpg 2x", U)
check(sets == [(U + "reef-300x200.jpg", 300), (U + "reef-1024x683.jpg", 1024), (U + "reef.jpg", 2400)],
      "srcset candidates with a width are read and made absolute; a density-only candidate is left out: %r" % (sets,))

media = {"source_url": U + "reef.jpg", "media_details": {"width": 2400, "height": 1600, "sizes": {
    "thumbnail": {"source_url": U + "reef-150x150.jpg", "width": 150, "height": 150},
    "medium": {"source_url": U + "reef-300x200.jpg", "width": 300, "height": 200},
    "large": {"source_url": U + "reef-1024x683.jpg", "width": 1024, "height": 683}}}}
long = A.long_side


def first(cands, **kw):
    order = A.pick_order(cands, **kw)
    return os.path.basename(order[0]["url"]) if order else None


# From the Media Library record alone.
c = A.candidates(U + "reef-150x150.jpg", media=media)
check(first(c) == "reef-1024x683.jpg", "the large size is chosen over the thumbnail on the page and the 2400 pixel original")
check(len({x["url"] for x in c}) == len(c) == 4, "each copy is listed once: %r" % [x["url"] for x in c])
# From the srcset alone: heights come from the tag's width and height.
c = A.candidates(U + "reef-300x200.jpg", "reef-300x200.jpg 300w, reef-768x512.jpg 768w, reef-1536x1024.jpg 1536w, reef.jpg 2400w",
                 width="300", height="200", base=U)
check(first(c) == "reef-768x512.jpg", "from a srcset, the largest copy at or under 1024 pixels is chosen")
check({x["url"].rsplit("/", 1)[-1]: x["h"] for x in c}.get("reef.jpg") == 1600, "a srcset copy known by width gets its height from the image's shape")
# From the file name alone: a thumbnail, and the original it was made from.
c = A.candidates(U + "flyer-150x150.jpg")
check([os.path.basename(x["url"]) for x in A.pick_order(c)] == ["flyer.jpg", "flyer-150x150.jpg"],
      "with only a thumbnail to go on, the original is tried first and the thumbnail kept as the fallback")
# A portrait image is measured by its long side.
tall = dict(media, media_details={"width": 1600, "height": 2400, "sizes": {
    "medium": {"source_url": U + "reef-200x300.jpg", "width": 200, "height": 300},
    "large": {"source_url": U + "reef-683x1024.jpg", "width": 683, "height": 1024},
    "big": {"source_url": U + "reef-1024x1536.jpg", "width": 1024, "height": 1536}}})
check(first(A.candidates(U + "reef-200x300.jpg", media=tall)) == "reef-683x1024.jpg", "a tall image is measured by its height: 1024 wide by 1536 tall is over the limit")
# Nothing at or under the limit: the smallest copy above it.
big = [{"url": U + "a-1536x1024.jpg", "w": 1536, "h": 1024}, {"url": U + "a.jpg", "w": 6000, "h": 4000}, {"url": U + "a-2048x1365.jpg", "w": 2048, "h": 1365}]
check(first(big) == "a-1536x1024.jpg", "when every copy is over the limit, the smallest of them is tried first")
check(first(big, target=2048) == "a-2048x1365.jpg", "the limit can be raised")
check(A.pick_order([]) == [], "no copies, nothing to try")
c = A.candidates("data:image/png;base64,AAAA")
check(c == [], "an inline data: image has no address to fetch")

# ------------------------------------------------------------------ part two: a local site

tmp = tempfile.mkdtemp(prefix="alt-sizes-")


def run(*args):
    r = subprocess.run([sys.executable, "-I", ALT] + list(args), capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


try:
    with alt_fixture.serve() as (base, log):
        code, out = run("inventory", base, "--out", tmp, "--delay", "0")
        check(code == 0, "the inventory ran: %s" % out)
        inv = json.load(open(os.path.join(tmp, "inventory.json"), encoding="utf-8"))
        by_file = {os.path.basename(r["src"]): r for r in inv["records"]}
        reef = by_file["reef-300x200.png"]
        check(sorted(long(s) for s in reef["sizes"]) == [300, 1024, 2400], "the inventory lists every size of an image it found: %r" % (reef["sizes"],))
        del log[:]
        # A low byte limit stands in for a very large upload.
        code, out = run("fetch-images", os.path.join(tmp, "inventory.json"), "--delay", "0", "--max-bytes", "20000")
        check(code == 0, "fetch-images ran: %s" % out)
        man = json.load(open(os.path.join(tmp, "images", "manifest.json"), encoding="utf-8"))
        asked = alt_fixture.image_requests(log)

        def entry(name):
            return man[by_file[name]["key"]]

        e = entry("reef-300x200.png")
        check((e.get("width"), e.get("height"), e.get("format")) == (1024, 683, "png"), "the 1024 pixel copy was saved, and its size read from the file: %r" % (e,))
        check(os.path.isfile(os.path.join(tmp, "images", e.get("file", "missing"))), "the saved file is where the manifest says")
        check("reef.png" not in asked and "reef-300x200.png" not in asked, "one request for the image: neither the original nor the small copy was fetched: %r" % (asked,))
        e = entry("flyer-150x150.png")
        check((e.get("width"), e.get("height")) == (819, 1024), "a thumbnail on the page is traded for the large size, so a flyer's text can be read: %r" % (e,))
        e = entry("staff-150x150.png")
        check(max(e.get("width", 0), e.get("height", 0)) == 1024, "an image in a link is fetched at a size that can be looked at")
        e = entry("dana-150x150.png")
        check(e.get("width") == 900 and "dana.png" in e.get("source", ""), "with no Media Library record, the original named by the file name is used: %r" % (e,))
        e = entry("scan.png")
        check("file" not in e and "over the" in e.get("skipped", "") and "limit" in e.get("skipped", ""), "a file over the byte limit is skipped, and the manifest says why: %r" % (e,))
        check("Skipped for size: 1" in out and "scan.png" in out and "Nobody has looked at this image" in out,
              "the run says which image was skipped for size, and that nobody has seen it: %s" % out)
        check(not any(f.startswith(".") or f.endswith(".tmp") for f in os.listdir(os.path.join(tmp, "images"))), "no partial files are left behind")
        # A second run fetches nothing it already has.
        del log[:]
        code, out = run("fetch-images", os.path.join(tmp, "inventory.json"), "--delay", "0", "--max-bytes", "20000")
        again = alt_fixture.image_requests(log)
        check(again == ["scan.png"], "a second run asks only for what it does not have: %r" % (again,))
        # --as-placed keeps the copy the page uses.
        placed = os.path.join(tmp, "placed")
        code, out = run("fetch-images", os.path.join(tmp, "inventory.json"), "--delay", "0", "--as-placed", "--dir", placed, "--keys", by_file["flyer-150x150.png"]["key"])
        e = json.load(open(os.path.join(placed, "manifest.json"), encoding="utf-8"))[by_file["flyer-150x150.png"]["key"]]
        check((e.get("width"), e.get("height")) == (150, 150) and "small copy" in e.get("note", ""), "--as-placed keeps the page's own copy and notes that it is small: %r" % (e,))
finally:
    shutil.rmtree(tmp, ignore_errors=True)

src = open(ALT, encoding="utf-8").read() + open(os.path.join(ROOT, "lib", "sclib", "alt.py"), encoding="utf-8").read()
check("sips" not in src and "subprocess" not in src, "no image tool is run from the operating system: sizes are read in Python")

if bad:
    sys.exit(1)
print("  PASS alt-text image sizes")
PY
