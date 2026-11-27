#!/usr/bin/env bash
# alt.py read-through: each check fires on the page that should trip it, a hidden link and an
# image the person left alone do not, and a proposal's alt is read in place of the served one.
# The page is a saved fixture, so the test makes no request.
set -uo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
ALT="$DIR/../skills/alt-text/scripts/alt.py"
PY="${PYTHON:-python3}"
# Under Git Bash on Windows a path inside a larger argument is not converted for Python, so
# the fixture paths are given in the form Windows programs read.
native() { cygpath -m "$1" 2>/dev/null || printf '%s' "$1"; }
PAGE="$(native "$DIR/fixtures/alt-text/read-through.html")"
URL="https://example.edu/research/"
fail=0
[ -f "$ALT" ] && [ -f "$PAGE" ] || { echo "  FAIL alt.py or its fixture is missing"; exit 1; }

TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
"$PY" -I - "$TMP" "$URL" <<'PY'
import json, sys
tmp, url = sys.argv[1:3]
files = {100: "logo-300x80.png", 101: "galactic-150x150.png", 102: "planetary-150x150.png", 103: "doc-icon.png",
         104: "summer.jpg", 105: "apply-button.png", 106: "jane.jpg", 107: "campus.jpg", 108: "hidden.png",
         109: "hidden2.png", 110: "more1.png", 111: "more2.png", 112: "fine.jpg", 113: "one.png", 114: "two.png",
         115: "dialog.png", 116: "search.png", 117: "settings.png"}
recs = [{"key": "p1-i%d" % n, "permalink": url, "attachment_id": n, "src": "https://example.edu/files/" + f,
         "alt": None, "alt_state": "missing", "kind": "content"} for n, f in files.items()]
alts = {101: "Galactic", 102: "Planetary", 103: "Annual report", 104: "Summer program", 105: None,
        106: "Headshot of Jane Doe", 107: "Photo of the campus in fall", 108: "Hidden one", 109: "Hidden two",
        110: "Learn more", 111: "Learn more", 112: "Students on the green", 113: "Section one overview",
        114: "Section two details", 115: "Dialog with the Save button highlighted", 116: "Search icon",
        117: "Settings page with the Save button"}
props = []
for n, a in alts.items():
    p = {"key": "p1-i%d" % n, "proposed_alt": a or "", "decorative": a is None, "decision": "pending"}
    props.append(p)
props.append({"key": "p1-i100", "proposed_alt": "ignored", "decorative": False, "decision": "skip"})
json.dump({"site": url, "records": recs}, open(tmp + "/inv.json", "w"))
json.dump({"site": url, "mode": "fill", "proposals": props}, open(tmp + "/props.json", "w"))
PY

out="$("$PY" -I "$ALT" read-through "$TMP/inv.json" "$TMP/props.json" --html "$URL=$PAGE" -o "$TMP/rt.md" 2>&1)" || { echo "  FAIL read-through exited non-zero: $out"; exit 1; }
md="$(cat "$TMP/rt.md")"

has()   { grep -qF -- "$2" <<<"$1" || { echo "  FAIL $3"; fail=1; }; }
hasnt() { grep -qF -- "$2" <<<"$1" && { echo "  FAIL $3"; fail=1; }; return 0; }

has   "$md" 'link "Galactic" -> https://example.edu/research/galactic' "an image-only link is named by its proposed alt"
has   "$md" 'single-word-link: The link named "Galactic"' "a one-word image link is reported as info"
has   "$md" 'doubled-name: The link to /reports/annual is read as "Annual report Annual report"' "alt repeating the link text is a fix"
has   "$md" 'adjacent-same-target: Two links in a row go to /programs/summer' "an image link beside a text link to one target is a fix"
has   "$md" 'nameless-link: The link to /apply has no name' "a decorative proposal on an image-only link leaves it nameless"
has   "$md" 'repeats-nearby-text: The alt "Headshot of Jane Doe" repeats the text beside it' "a headshot beside its name is a check"
has   "$md" 'Headshot of ..." keep it' "the headshot note defers to the site's convention"
has   "$md" 'role-word: The alt "Photo of the campus in fall"' "a photo-of prefix is a fix"
has   "$md" 'same-name-different-target: Links named "Learn more"' "one name with two destinations is a check"
has   "$md" 'role-word: The alt "Search icon"' "an alt ending in icon is a check"
hasnt "$md" 'Save button highlighted" starts' "a screenshot may name the button it shows"
hasnt "$md" 'role-word: The alt "Settings page with the Save button"' "a long alt ending in button describes a screenshot"
hasnt "$md" 'adjacent-same-target: Two links in a row go to /research#' "links to two sections of one page are two destinations"
has   "$md" '| 1 | Example University |' "the links list starts with the logo link, in order"
has   "$md" '- region: navigation (Research areas)' "a labeled landmark is shown"
hasnt "$md" 'Hidden one' "an aria-hidden link is left out"
hasnt "$md" 'Hidden two' "a display:none link is left out"
hasnt "$md" 'ignored' "a skipped proposal keeps the page's own alt"
has   "$md" 'link "Example University" -> https://example.edu/' "a skipped proposal's served alt is read"
has   "$out" '1 page, 4 fix, 3 check, 2 info' "the run counts every flag once and none for the images that read cleanly"

# Images whose markup was copied from one another carry the same wp-image-N class. That id then
# names none of them, so a proposal is matched by its file, and an image with no match keeps the
# alt the page serves instead of taking a neighbor's proposal.
SHARED="$(native "$DIR/fixtures/alt-text/read-through-shared-class.html")"
[ -f "$SHARED" ] || { echo "  FAIL the shared-class fixture is missing"; exit 1; }
"$PY" -I - "$TMP" "$URL" <<'PY'
import json, sys
tmp, url = sys.argv[1:3]
rec = lambda n, aid, src: {"key": "p2-i%d" % n, "permalink": url, "attachment_id": aid, "src": src,
                           "alt": None, "alt_state": "missing", "kind": "content"}
recs = [rec(1, 300, "https://example.edu/files/ben.jpg"),
        rec(2, 300, "http://example.org/images/cara.jpg"),
        rec(3, 300, "https://example.edu/files/eli.jpg"),
        rec(4, 301, "https://example.edu/files/edited.jpg")]
props = [{"key": "p2-i1", "proposed_alt": "Ben Lee's website", "decorative": False, "decision": "pending"},
         {"key": "p2-i2", "proposed_alt": "Headshot of Cara Diaz", "decorative": False, "decision": "pending"},
         {"key": "p2-i3", "proposed_alt": "Headshot of Eli Park", "decorative": False, "decision": "pending"},
         {"key": "p2-i4", "proposed_alt": "Headshot of Fay Kim", "decorative": False, "decision": "pending"}]
json.dump({"site": url, "records": recs}, open(tmp + "/inv2.json", "w"))
json.dump({"site": url, "mode": "fill", "proposals": props}, open(tmp + "/props2.json", "w"))
PY
out2="$("$PY" -I "$ALT" read-through "$TMP/inv2.json" "$TMP/props2.json" --html "$URL=$SHARED" -o "$TMP/rt2.md" 2>&1)" || { echo "  FAIL shared-class read-through exited non-zero: $out2"; exit 1; }
md2="$(cat "$TMP/rt2.md")"
has   "$md2" '- image: "Anna Fine"' "an image no proposal names keeps its served alt when its class id is shared"
hasnt "$md2" 'Anna Fine" (proposed)' "a shared class id does not hand a neighbor's proposal to an unnamed image"
has   "$md2" 'link "Ben Lee'"'"'s website" -> https://example.edu/~ben' "the proposal reaches the image with its own file"
has   "$md2" '- image: "Headshot of Cara Diaz" (proposed)' "a file served over https matches a record stored with http"
has   "$md2" '- image: "Headshot of Eli Park" (proposed)' "the last image in a shared-class run gets its own proposal"
has   "$md2" '- image: "Headshot of Fay Kim" (proposed)' "a unique class id still matches when the file name changed"
hasnt "$md2" 'Dev Rao" (proposed)' "an image with no src takes no proposal"

[ "$fail" = 0 ] && echo "  PASS alt.py read-through"
exit "$fail"
