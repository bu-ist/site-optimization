#!/usr/bin/env bash
# alt.py read-through flags instructions a listener cannot follow: phrases that depend on sight
# in an image's alt, link or the text either side; a QR code with no link beside it; and an
# instruction a proposal recorded as printed in the image. Near misses ("see the schedule
# below", "see our photos", a QR code beside a link, text not next to an image) stay quiet.
# Each pattern is removed in turn to show the test catches its loss.
set -uo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
ALT="$DIR/../skills/alt-text/scripts/alt.py"
PY="${PYTHON:-python3}"
# Under Git Bash on Windows a path inside a larger argument is not converted for Python, so
# the fixture paths are given in the form Windows programs read.
native() { cygpath -m "$1" 2>/dev/null || printf '%s' "$1"; }
PAGE="$(native "$DIR/fixtures/alt-text/instructions.html")"
URL="https://example.edu/events/"
fail=0
[ -f "$ALT" ] && [ -f "$DIR/fixtures/alt-text/instructions.html" ] || { echo "  FAIL alt.py or its fixture is missing"; exit 1; }

TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
# A changed copy of alt.py runs from its own folder, with the shared library linked beside it
# where the script looks for it.
mkdir -p "$TMP/mut" && ln -s "$DIR/../lib" "$TMP/mut/lib"
MUT="$TMP/mut/alt.py"
"$PY" -I - "$TMP" "$URL" <<'PY'
import json, sys
tmp, url = sys.argv[1:3]
files = {201: "gallery.jpg", 202: "apply.png", 203: "totals.png", 204: "rsvp-qr.png", 205: "flyer.png",
         206: "schedule.png", 207: "party.jpg", 208: "linked-qr.png"}
recs = [{"key": "p1-i%d" % n, "permalink": url, "attachment_id": n, "src": "https://example.edu/files/" + f,
         "alt": None, "alt_state": "missing", "kind": "content"} for n, f in files.items()]
alts = {201: "Students at the spring fair", 202: "Press the green button to apply", 203: "Bar chart of totals",
        204: "QR code", 205: "Spring reception, April 3 at 4 pm. Scan to register", 206: "Schedule",
        207: "Students cheering", 208: "QR code for the RSVP page"}
props = [{"key": "p1-i%d" % n, "proposed_alt": a, "decorative": False, "decision": "pending"} for n, a in alts.items()]
props[4]["instructions_in_image"] = "Scan to register"
json.dump({"site": url, "records": recs}, open(tmp + "/inv.json", "w"))
json.dump({"site": url, "mode": "fill", "proposals": props}, open(tmp + "/props.json", "w"))
PY

# Only the Flags section: the reading order above it repeats the page's own text.
run() { "$PY" -I "$1" read-through "$TMP/inv.json" "$TMP/props.json" --html "$URL=$PAGE" -o "$TMP/rt.md" >/dev/null 2>&1 && sed -n '/^### Flags/,$p' "$TMP/rt.md"; }
md="$(run "$ALT")" || { echo "  FAIL read-through exited non-zero"; exit 1; }

has()   { grep -qF -- "$2" <<<"$1" || { echo "  FAIL $3"; fail=1; }; }
hasnt() { grep -qF -- "$2" <<<"$1" && { echo "  FAIL $3"; fail=1; }; return 0; }

has   "$md" '"Click the photo" in the text beside an image' "a pointer action on a photo in a caption is a check"
has   "$md" '"Press the green button" in the alt' "a color-named control in an alt is a check"
has   "$md" 'Rewrite the alt' "an alt hit asks for the alt to be rewritten"
has   "$md" '"See the chart below" in the text beside an image' "an image placed by position is a check"
has   "$md" 'qr-code: A QR code is mentioned next to this image, and no link sits beside it' "a QR code with no link is a check"
has   "$md" 'instructions-in-image: The image p1-i205 prints the instruction "Scan to register"' "a printed instruction is a check"
hasnt "$md" 'schedule below" in' "\"see the schedule below\" follows reading order"
hasnt "$md" 'See our photos' "\"see our photos\" names a destination"
hasnt "$md" 'Red Sox' "a color word that names no control is quiet"
hasnt "$md" 'click the image on the right' "text not next to an image is out of scope"
[ "$(grep -c 'qr-code:' <<<"$md")" = 1 ] || { echo "  FAIL only the unlinked QR code is flagged"; fail=1; }

# Mutations: each branch of the sight pattern, and the QR link test, removed in turn.
mutate() {  # $1 = python replacement on the source, $2 = text that must disappear, $3 = label
  local m="$MUT"
  "$PY" -I - "$ALT" "$m" "$1" <<'PY'
import sys
src, dst, expr = sys.argv[1:4]
s = open(src, encoding="utf-8").read()
old, new = expr.split("=>", 1)
assert old in s, "mutation target not found: " + old
open(dst, "w", encoding="utf-8").write(s.replace(old, new, 1))
PY
  [ $? = 0 ] || { echo "  FAIL mutation target missing: $3"; fail=1; return 0; }
  local out; out="$(run "$m")" || { echo "  FAIL mutated alt.py did not run: $3"; fail=1; return 0; }
  grep -qF -- "$2" <<<"$out" && { echo "  FAIL mutation not caught: $3"; fail=1; }
  return 0
}
mutate '_POINT + _GAP + _DET + _VISUAL=>r"(?!x)x"'                               '"Click the photo"'      "pointer action on an image"
mutate '+ r"\s+(?:below|above|" + _SIDE + ")"=>+ r"\s+(?!x)x"'                  '"See the chart below"'  "image placed by position"
mutate '+ "|" + _ACT + _GAP + _DET + _LOOK=>'                                     '"Press the green button"' "control named by color"
mutate 'if p.strip():=>if False:'                                                 'instructions-in-image:' "printed instruction"
out="$("$PY" -I - "$ALT" "$MUT" <<'PY'
import sys
old = 'linked = e["t"] == "link" or any(n["t"] == "link" for n in near)'
s = open(sys.argv[1], encoding="utf-8").read()
assert old in s, "mutation target not found"
s = s.replace(old, 'linked = False', 1)
open(sys.argv[2], "w", encoding="utf-8").write(s)
PY
run "$MUT")"
[ "$(grep -c 'qr-code:' <<<"$out")" -gt 1 ] || { echo "  FAIL mutation not caught: QR link test"; fail=1; }

[ "$fail" = 0 ] && echo "  PASS alt.py instruction flags"
exit "$fail"
