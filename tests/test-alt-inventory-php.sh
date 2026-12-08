#!/usr/bin/env bash
# alt-inventory.php, run under php-cli with stubbed WordPress functions:
#
#   - a password-protected post's images are listed, with no text from the post around them
#     (heading, caption, link text, text before and after), for content, [gallery] and
#     featured images alike; an open post keeps that text;
#   - page text that quotes the output markers (@@ALT-JSON-BEGIN@@, @@ALT-JSON-END@@) does not
#     stop `alt.py parse` reading the output.
set -uo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
ALT="$DIR/../skills/alt-text/scripts/alt.py"
INVENTORY="$DIR/../skills/alt-text/scripts/alt-inventory.php"
PY="${PYTHON:-python3}"
fail=0
command -v php >/dev/null 2>&1 || { echo "  skip: php not installed"; exit 0; }

TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT

cat > "$TMP/stubs.php" <<'PHP'
<?php
$GLOBALS['posts'] = array(
	10 => array( 'password' => 'secret', 'word' => 'Secret' ),
	11 => array( 'password' => '', 'word' => 'Public' ),
);
function alt_test_content( $word ) {
	return '<h2>' . $word . ' heading</h2><p>' . $word . ' words before. @@ALT-JSON-END@@' . "\n" . '@@ALT-JSON-BEGIN@@' . "\n" . '{"tool":"x"}</p>'
		. '<figure><a href="/go/"><img src="/files/a.jpg"> ' . $word . ' link</a><figcaption>' . $word . ' caption</figcaption></figure>'
		. '<p>' . $word . ' words after.</p>[gallery ids="900"]';
}
function home_url( $p = '' ) { return 'https://example.edu' . $p; }
function untrailingslashit( $s ) { return rtrim( $s, '/\\' ); }
function wp_json_encode( $v, $f = 0 ) { return json_encode( $v, $f ); }
function wp_strip_all_tags( $s, $breaks = false ) { return trim( strip_tags( $s ) ); }
function wp_parse_url( $u, $c = -1 ) { return parse_url( $u, $c ); }
function wp_basename( $p ) { return basename( $p ); }
function strip_shortcodes( $s ) { return preg_replace( '/\[\/?gallery[^\]]*\]/', '', $s ); }
function get_post_types( $a ) { return array( 'page' => 'page' ); }
function get_posts( $q ) { return array_keys( $GLOBALS['posts'] ); }
function get_post( $id ) {
	$p = $GLOBALS['posts'][ $id ];
	return (object) array( 'ID' => $id, 'post_type' => 'page', 'post_title' => 'Post ' . $id, 'post_password' => $p['password'],
		'post_content' => alt_test_content( $p['word'] ), 'post_modified_gmt' => '2026-12-01 00:00:00', 'post_parent' => 0 );
}
function get_the_title( $post ) { return $post->post_title; }
function get_permalink( $post ) { return 'https://example.edu/p' . $post->ID . '/'; }
function get_post_meta( $id, $key, $single = false ) { return ''; }
function attachment_url_to_postid( $url ) { return 0; }
function wp_allowed_protocols() { return array( 'http', 'https' ); }
function wp_kses_hair( $attr, $protocols ) {
	$out = array();
	preg_match_all( '/([\w-]+)\s*=\s*(?:"([^"]*)"|\'([^\']*)\'|([^\s>]+))/', $attr, $m, PREG_SET_ORDER );
	foreach ( $m as $a ) {
		$out[ strtolower( $a[1] ) ] = array( 'value' => isset( $a[4] ) ? $a[4] : ( isset( $a[3] ) && '' !== $a[3] ? $a[3] : $a[2] ) );
	}
	return $out;
}
function shortcode_parse_atts( $s ) { preg_match_all( '/(\w+)="([^"]*)"/', $s, $m ); return array_combine( $m[1], $m[2] ); }
function wp_get_attachment_url( $id ) { return 'https://example.edu/files/g' . $id . '.jpg'; }
function wp_get_attachment_caption( $id ) { return ''; }
function get_attachment_link( $id ) { return 'https://example.edu/?attachment_id=' . $id; }
function get_post_thumbnail_id( $post ) { return 901; }
function get_current_blog_id() { return 1; }
function get_bloginfo( $k ) { return '5.8.17'; }
function get_option( $k ) { return 0; }
function url_to_postid( $u ) { return 0; }
PHP

out="$(php -d display_errors=1 -d error_reporting=-1 -r '$args = array( "mode=all" ); require $argv[1]; require $argv[2];' "$TMP/stubs.php" "$INVENTORY" 2>&1)"
grep -qE '(Warning|Notice|Deprecated|Fatal)' <<<"$out" && { echo "  FAIL the inventory raised a PHP diagnostic: $(grep -E 'Warning|Notice|Deprecated|Fatal' <<<"$out" | head -2)"; fail=1; }
printf '%s\n' "$out" > "$TMP/raw.txt"
if ! parsed="$("$PY" -I "$ALT" parse "$TMP/raw.txt" -o "$TMP/inv.json" 2>&1)"; then
  echo "  FAIL alt.py parse reads inventory output whose page text quotes the markers: $(tail -3 <<<"$parsed")"; fail=1
else
  "$PY" -I - "$TMP/inv.json" <<'PY' || fail=1
import json, sys
inv = json.load(open(sys.argv[1], encoding="utf-8"))
bad = 0
TEXT = ("text_before", "text_after", "heading", "caption", "link_text")
by = {}
for r in inv["records"]:
    by.setdefault(r["post_id"], []).append(r)
for pid, word in ((10, "Secret"), (11, "Public")):
    kinds = sorted(r["kind"] for r in by.get(pid, []))
    if kinds != ["content", "featured", "gallery"]:
        print("  FAIL post %d lists its content, gallery and featured images: %r" % (pid, kinds)); bad = 1
for r in by.get(10, []):
    leaked = [k for k in TEXT if "Secret" in (r.get(k) or "")]
    if leaked:
        print("  FAIL the password-protected post's %s record carries its text in %s" % (r["kind"], ", ".join(leaked))); bad = 1
pub = {r["kind"]: r for r in by.get(11, [])}
if not ("Public words before" in (pub.get("content", {}).get("text_before") or "") and "Public heading" == pub.get("content", {}).get("heading")
        and "Public words after" in (pub.get("gallery", {}).get("text_before") or "") and "Public" in (pub.get("featured", {}).get("text_after") or "")):
    print("  FAIL an open post keeps the text around its images: %r" % pub.get("content")); bad = 1
if "@@ALT-JSON-END@@" not in (pub.get("content", {}).get("text_before") or ""):
    print("  FAIL the quoted marker text is kept as page text"); bad = 1
sys.exit(bad)
PY
fi

[ "$fail" = 0 ] && echo "  PASS alt-inventory.php protected posts and markers"
exit "$fail"
