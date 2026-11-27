#!/usr/bin/env bash
# alt-text apply: a Media Library alt is written through a page image's wp-image-N class only
# when that class names the image's own file. build-apply refuses the write where one id sits on
# several files in the inventory; alt-apply.php skips it where the attachment's file differs from
# the file on the page. The PHP runs under php-cli with stubbed WordPress functions.
# build-apply also refuses an accepted draft that names a person until someone has confirmed
# it, and an inventory that was read from the public site.
set -uo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
ALT="$DIR/../skills/alt-text/scripts/alt.py"
PY="${PYTHON:-python3}"
fail=0
[ -f "$ALT" ] || { echo "  FAIL alt.py is missing"; exit 1; }
command -v php >/dev/null 2>&1 || { echo "  skip: php not installed"; exit 0; }

TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
has()   { grep -qF -- "$2" <<<"$1" || { echo "  FAIL $3"; fail=1; }; }
hasnt() { grep -qF -- "$2" <<<"$1" && { echo "  FAIL $3"; fail=1; }; return 0; }

"$PY" -I - "$TMP" <<'PY'
import json, sys
tmp = sys.argv[1]
site = "https://example.edu/"
def rec(key, aid, src, kind="content", lib_alt=""):
    return {"key": key, "kind": kind, "post_id": 1, "index": int(key.split("-")[1][1:]) if key.startswith("p1-i") else 0,
            "tag_hash": "h-" + key, "permalink": site, "attachment_id": aid, "src": src,
            "alt": None, "alt_state": "missing", "library_alt": lib_alt}
def prop(key, alt, lib=True):
    # The drafts name people, so each carries the confirmation the review page records.
    return {"key": key, "proposed_alt": alt, "decorative": False, "decision": "accept", "update_library": lib,
            "confirm_facts": True, "facts_confirmed": True}
pre = site + "files/"
# Build time: id 3491 is on three files; id 500 is on one; id 600 is one file, named with and without -scaled.
recs = [rec("p1-i1", 3491, pre + "ben.jpg"), rec("p1-i2", 3491, pre + "cara.jpg"),
        rec("p1-i3", 3491, pre + "dev.jpg"), rec("p1-i4", 500, pre + "solo-300x200.jpg"),
        rec("p1-i5", 600, pre + "pic-1024x768.jpg"), rec("p1-i6", 600, pre + "pic-scaled.jpg")]
props = [prop("p1-i1", "Headshot of Ben Lee"), prop("p1-i2", "Headshot of Cara Diaz"), prop("p1-i3", "Headshot of Dev Rao", False),
         prop("p1-i4", "Solo portrait"), prop("p1-i5", "Pic small"), prop("p1-i6", "Pic small")]
json.dump({"site": site, "records": recs}, open(tmp + "/inv-shared.json", "w"))
json.dump({"site": site, "mode": "fill", "proposals": props}, open(tmp + "/props-shared.json", "w"))
props[1]["update_library"] = False
json.dump({"site": site, "mode": "fill", "proposals": props}, open(tmp + "/props-single.json", "w"))
props[0]["update_library"] = False
json.dump({"site": site, "mode": "fill", "proposals": props}, open(tmp + "/props-fixed.json", "w"))

# Run time: the inventory shows each id on one file, so it builds; the attachments differ.
recs = [rec("p1-i1", 500, pre + "solo-300x200.jpg", lib_alt="old solo"),
        rec("p1-i2", 3491, pre + "cara.jpg", lib_alt="old ben"),
        rec("p1-i3", 600, pre + "pic-1024x768.jpg"),
        rec("p1-i4", 700, ""),
        rec("p1-i7", 720, ""),
        rec("p1-i5", 710, pre + "Mixed%20Case-1024x768.JPG"),
        {**rec("p1-f1", 800, pre + "thumb-150x150.jpg", kind="featured"), "index": 0}]
props = [prop("p1-i1", "Solo portrait"), prop("p1-i2", "Headshot of Cara Diaz"), prop("p1-i3", "Pic small"),
         prop("p1-i4", "No file given"), prop("p1-i7", "Nothing to compare"), prop("p1-i5", "Mixed case file"), prop("p1-f1", "Featured thumb", False)]
json.dump({"site": site, "records": recs}, open(tmp + "/inv-run.json", "w"))
json.dump({"site": site, "mode": "fill", "proposals": props}, open(tmp + "/props-run.json", "w"))
props[1]["facts_confirmed"] = False
json.dump({"site": site, "mode": "fill", "proposals": props}, open(tmp + "/props-unconfirmed.json", "w"))
props[1]["facts_confirmed"] = True
for r in recs:
    r["source"] = "rest"
json.dump({"site": site, "source": "rest", "records": recs}, open(tmp + "/inv-rest.json", "w"))
PY

# --- build time -----------------------------------------------------------------------------
out="$("$PY" -I "$ALT" build-apply "$TMP/inv-shared.json" "$TMP/props-shared.json" -o "$TMP/shared.php" 2>&1)" && { echo "  FAIL build-apply accepted a library write through an id on two files"; fail=1; }
has   "$out" "Media Library item 3491" "the refusal names the shared attachment id"
has   "$out" "wp-image-3491 is on 3 different files" "the refusal says how many files carry the class"
has   "$out" "p1-i1, p1-i2" "the refusal lists the approved records that asked for the library write"
hasnt "$out" "p1-i3" "a record that did not ask for the library write is not listed"
hasnt "$out" "Media Library item 500" "an id on one file is not refused"
hasnt "$out" "Media Library item 600" "one file at two sizes is not a shared id"
out="$("$PY" -I "$ALT" build-apply "$TMP/inv-shared.json" "$TMP/props-single.json" -o "$TMP/shared.php" 2>&1)" && { echo "  FAIL build-apply accepted one library write through an id on three files"; fail=1; }
has   "$out" "untick 'also update the library' on p1-i1" "one approved record asking for the write is enough to refuse, with no second alt to clash"
hasnt "$out" "p1-i2" "the refusal lists only the record that asked"
out="$("$PY" -I "$ALT" build-apply "$TMP/inv-shared.json" "$TMP/props-fixed.json" -o "$TMP/shared.php" 2>&1)" || { echo "  FAIL build-apply refused after the library write was unticked: $out"; fail=1; }
grep -qE '^wrote .*shared\.php' <<<"$out" || { echo "  FAIL unticking the library write on the shared id builds"; fail=1; }

# --- what build-apply will not take ----------------------------------------------------------
out="$("$PY" -I "$ALT" build-apply "$TMP/inv-run.json" "$TMP/props-unconfirmed.json" -o "$TMP/no.php" 2>&1)" && { echo "  FAIL build-apply accepted a name nobody confirmed"; fail=1; }
has   "$out" "p1-i2: the text has a name or place and nobody has confirmed it" "the refusal names the record and what needs checking"
hasnt "$out" "p1-i1:" "a confirmed draft is not refused"
out="$("$PY" -I "$ALT" build-apply "$TMP/inv-rest.json" "$TMP/props-run.json" -o "$TMP/no.php" 2>&1)" && { echo "  FAIL build-apply accepted an inventory read from rendered pages"; fail=1; }
has   "$out" "comes from the public inventory" "an inventory read from the public site cannot be applied"
[ -e "$TMP/no.php" ] && { echo "  FAIL a refused build still wrote its file"; fail=1; }

# --- run time -------------------------------------------------------------------------------
"$PY" -I "$ALT" build-apply "$TMP/inv-run.json" "$TMP/props-run.json" -o "$TMP/run.php" >/dev/null 2>&1 || { echo "  FAIL build-apply of the run-time fixture failed"; exit 1; }
cat > "$TMP/stubs.php" <<'PHP'
<?php
// The WordPress functions alt-apply.php calls on this path, over an array of attachments.
$GLOBALS['atts'] = array(
	500  => array( 'file' => '2020/05/solo.jpg', 'alt' => 'old solo' ),
	3491 => array( 'file' => '2019/01/ben.jpg', 'alt' => 'old ben' ),
	600  => array( 'file' => '2020/05/pic-scaled.jpg', 'alt' => '' ),
	700  => array( 'file' => '2020/05/none.jpg', 'alt' => '' ),
	720  => array( 'file' => '', 'alt' => '' ),
	710  => array( 'file' => '2020/05/mixed case-e1612345678901.jpg', 'alt' => '' ),
	800  => array( 'file' => '2020/05/other.jpg', 'alt' => '' ),
);
function home_url( $p = '' ) { return 'https://example.edu' . $p; }
function untrailingslashit( $s ) { return rtrim( $s, '/\\' ); }
function wp_json_encode( $v, $f = 0 ) { return json_encode( $v, $f ); }
function wp_strip_all_tags( $s ) { return trim( strip_tags( $s ) ); }
function wp_parse_url( $u, $c = -1 ) { return parse_url( $u, $c ); }
function wp_slash( $v ) { return $v; }
function get_post( $id ) { return null; }
function get_current_blog_id() { return 1; }
function get_post_type( $id ) { return isset( $GLOBALS['atts'][ $id ] ) ? 'attachment' : false; }
function get_post_meta( $id, $key, $single = false ) {
	if ( ! isset( $GLOBALS['atts'][ $id ] ) ) { return ''; }
	return '_wp_attached_file' === $key ? $GLOBALS['atts'][ $id ]['file'] : ( '_wp_attachment_image_alt' === $key ? $GLOBALS['atts'][ $id ]['alt'] : '' );
}
function update_post_meta( $id, $key, $v ) { $GLOBALS['atts'][ $id ]['alt'] = $v; return true; }
PHP
run_php() {  # $1 = args for the script, as a PHP array literal
  php -d display_errors=1 -d error_reporting=-1 -r '$args = '"$1"'; require $argv[1]; require $argv[2]; echo "\nSTATE " . json_encode(array_map(function ($a) { return $a["alt"]; }, $GLOBALS["atts"])) . "\n";' "$TMP/stubs.php" "$TMP/run.php" 2>&1
}
dry="$(run_php 'array()')"
app="$(run_php 'array("apply=1")')"
echo "$dry" | grep -qE '^(PHP )?(Warning|Notice|Deprecated|Fatal)' && { echo "  FAIL the dry run raised a PHP diagnostic: $(grep -E 'Warning|Notice|Deprecated|Fatal' <<<"$dry" | head -2)"; fail=1; }
echo "$app" | grep -qE '^(PHP )?(Warning|Notice|Deprecated|Fatal)' && { echo "  FAIL the apply raised a PHP diagnostic: $(grep -E 'Warning|Notice|Deprecated|Fatal' <<<"$app" | head -2)"; fail=1; }

row() {  # $1 = script output, $2 = key -> "status|reason" of that key's Media Library row
  "$PY" -I -c '
import json, re, sys
key = sys.argv[1]
text = sys.stdin.read()
m = re.search(r"@@ALT-JSON-BEGIN@@\n(.*?)\n@@ALT-JSON-END@@", text, re.S)
rows = {i["key"]: i for i in json.loads(m.group(1))["library"]}
i = rows.get(key)
print("%s|%s" % (i["status"], i.get("reason", "")) if i else "absent|")
' "$2" <<<"$1"
}
for mode in dry app; do
  o="${!mode}"
  r="$(row "$o" p1-i2)";  has "$r" "skipped|The image on the page is cara.jpg, but Media Library item 3491 is ben.jpg" "[$mode] a different file skips the library write and names both files"
  r="$(row "$o" p1-i4)";  has "$r" "skipped|The image on the page is (no file), but Media Library item 700 is none.jpg" "[$mode] an image with no src cannot be confirmed"
  r="$(row "$o" p1-i7)";  has "$r" "skipped|The image on the page is (no file), but Media Library item 720 is (no file)" "[$mode] no file on either side is not a match"
done
r="$(row "$dry" p1-i1)"; has "$r" "would-change|" "dry run: the image whose file is the attachment's would write"
r="$(row "$app" p1-i1)"; has "$r" "changed|" "apply: the image whose file is the attachment's writes"
r="$(row "$app" p1-i3)"; has "$r" "changed|" "apply: a size on the page file matches an attachment whose own file is named -scaled"
r="$(row "$app" p1-i5)"; has "$r" "changed|" "apply: case, %20 and an edited-file suffix still match the attachment"
r="$(row "$app" p1-f1)"; has "$r" "changed|" "apply: a featured image is not checked against its file"
state="$(grep '^STATE ' <<<"$app")"
has   "$state" '"3491":"old ben"' "apply: the mismatched attachment's alt is unchanged"
has   "$state" '"700":""' "apply: the attachment of an image with no src is unchanged"
has   "$state" '"720":""' "apply: an attachment with no file, for an image with no src, is unchanged"
has   "$state" '"500":"Solo portrait"' "apply: the matching attachment's alt is written"

[ "$fail" = 0 ] && echo "  PASS alt-apply library guard"
exit "$fail"
