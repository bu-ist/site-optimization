#!/usr/bin/env bash
# alt-apply.php and alt-restore.php refuse what they cannot trust and leave WordPress as they
# found it. The PHP runs under php-cli with stubbed WordPress functions; the hook stub behaves
# as WP_Hook does in WordPress 5.8 (remove_all_filters() empties the hook object in place).
#
#   - apply refuses decisions that name no site, another site, or another site ID;
#   - apply finds a tag's real alt and src attributes, never text inside another attribute's
#     value, and skips a tag with two alt or two src attributes;
#   - apply and restore put the content_save_pre filters back after each save, also when the
#     save throws, and the save itself runs without them;
#   - restore refuses a backup that names no site or another site ID, skips a post edited since
#     the apply ("changed since the apply, not restored"), a backup that is empty or not base64,
#     and a library item that is not an attachment.
set -uo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
ALT="$DIR/../skills/alt-text/scripts/alt.py"
APPLY="$DIR/../skills/alt-text/scripts/alt-apply.php"
RESTORE="$DIR/../skills/alt-text/scripts/alt-restore.php"
PY="${PYTHON:-python3}"
fail=0
command -v php >/dev/null 2>&1 || { echo "  skip: php not installed"; exit 0; }

TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
has()   { grep -qF -- "$2" <<<"$1" || { echo "  FAIL $3"; fail=1; }; }
hasnt() { grep -qF -- "$2" <<<"$1" && { echo "  FAIL $3"; fail=1; }; return 0; }
nodiag() { grep -qE '(Warning|Notice|Deprecated|Fatal)' <<<"$1" && { echo "  FAIL $2: $(grep -E 'Warning|Notice|Deprecated|Fatal' <<<"$1" | head -2)"; fail=1; }; return 0; }

cat > "$TMP/stubs.php" <<'PHP'
<?php
// WordPress as alt-apply.php and alt-restore.php see it, kept in a JSON state file between runs.
class WP_Hook {
	public $callbacks = array();
	public function remove_all_filters( $priority = false ) { $this->callbacks = array(); }
	public function has_filters() { return (bool) $this->callbacks; }
}
class WP_Error {
	public function get_error_message() { return 'error'; }
}
$GLOBALS['wp_filter'] = array( 'content_save_pre' => new WP_Hook() );
$GLOBALS['wp_filter']['content_save_pre']->callbacks[10]['wp_filter_post_kses'] = array( 'function' => 'wp_filter_post_kses', 'accepted_args' => 1 );
$GLOBALS['st'] = json_decode( file_get_contents( getenv( 'ALT_STATE' ) ), true );
$GLOBALS['saves'] = array();
function alt_test_save() {
	file_put_contents( getenv( 'ALT_STATE' ), json_encode( $GLOBALS['st'] ) );
	$hook = isset( $GLOBALS['wp_filter']['content_save_pre'] ) ? $GLOBALS['wp_filter']['content_save_pre']->callbacks : array();
	echo "\nHOOK " . json_encode( $hook ) . "\nSAVES " . json_encode( $GLOBALS['saves'] ) . "\n";
}
function remove_all_filters( $hook_name, $priority = false ) {
	global $wp_filter;
	if ( isset( $wp_filter[ $hook_name ] ) ) {
		$wp_filter[ $hook_name ]->remove_all_filters( $priority );
		if ( ! $wp_filter[ $hook_name ]->has_filters() ) {
			unset( $wp_filter[ $hook_name ] );
		}
	}
	return true;
}
function home_url( $p = '' ) { return 'https://example.edu' . $p; }
function untrailingslashit( $s ) { return rtrim( $s, '/\\' ); }
function wp_json_encode( $v, $f = 0 ) { return json_encode( $v, $f ); }
function wp_strip_all_tags( $s ) { return trim( strip_tags( $s ) ); }
function wp_parse_url( $u, $c = -1 ) { return parse_url( $u, $c ); }
function wp_slash( $v ) { return $v; }
function get_current_blog_id() { return 1; }
function is_wp_error( $v ) { return $v instanceof WP_Error; }
function clean_post_cache( $id ) {}
function wp_get_post_revisions( $id, $a = array() ) { return array(); }
function get_post( $id ) {
	$p = isset( $GLOBALS['st']['posts'][ $id ] ) ? $GLOBALS['st']['posts'][ $id ] : null;
	return $p ? (object) array( 'ID' => (int) $id, 'post_content' => $p['content'], 'post_title' => 'Post ' . $id ) : null;
}
function get_the_title( $post ) { return $post->post_title; }
function get_permalink( $post ) { return 'https://example.edu/p' . $post->ID . '/'; }
function get_post_field( $f, $id, $c = 'display' ) { return $GLOBALS['st']['posts'][ $id ]['content']; }
function get_post_type( $id ) { return isset( $GLOBALS['st']['posts'][ $id ] ) ? $GLOBALS['st']['posts'][ $id ]['type'] : false; }
function get_post_meta( $id, $key, $single = false ) { return isset( $GLOBALS['st']['meta'][ $id ][ $key ] ) ? $GLOBALS['st']['meta'][ $id ][ $key ] : ''; }
function update_post_meta( $id, $key, $v ) { $GLOBALS['st']['meta'][ $id ][ $key ] = $v; return true; }
function wp_update_post( $arr, $wp_error = false ) {
	$GLOBALS['saves'][] = array( 'id' => $arr['ID'], 'filters_during_save' => isset( $GLOBALS['wp_filter']['content_save_pre'] ) );
	if ( false !== strpos( $arr['post_content'], 'THROW-ON-SAVE' ) ) {
		throw new RuntimeException( 'the save failed' );
	}
	$GLOBALS['st']['posts'][ $arr['ID'] ]['content'] = $arr['post_content'];
	return $arr['ID'];
}
PHP

runphp() {  # $1 = script, $2 = args as JSON, $3 = decisions JSON file or ""
  ALT_ARGS="$2" ALT_DECISIONS="$3" ALT_STATE="$TMP/state.json" php -d display_errors=1 -d error_reporting=-1 -r '
    $args = json_decode( getenv( "ALT_ARGS" ), true );
    require $argv[1];
    if ( getenv( "ALT_DECISIONS" ) ) { $alt_text_decisions = json_decode( file_get_contents( getenv( "ALT_DECISIONS" ) ), true ); }
    try { require $argv[2]; } catch ( Exception $e ) { echo "\nTHREW " . $e->getMessage() . "\n"; }
    alt_test_save();' "$TMP/stubs.php" "$1" 2>&1
}
jget() {  # $1 = output, $2 = Python expression over d (the JSON between the markers)
  "$PY" -I -c '
import json, re, sys
m = re.search(r"@@ALT-JSON-BEGIN@@\n([^\n]*)\n@@ALT-JSON-END@@", sys.stdin.read())
d = json.loads(m.group(1)) if m else {}
print(eval(sys.argv[1]))' "$2" <<<"$1"
}
post() { "$PY" -I -c 'import json, sys; print(json.load(open(sys.argv[1]))["posts"][sys.argv[2]]["content"])' "$TMP/state.json" "$1"; }

"$PY" -I - "$TMP" <<'PY'
import hashlib, json, re, sys
tmp = sys.argv[1]
posts = {
    "1": '<p>One</p><img title="a alt=b c" src="x.jpg">',
    "2": "<img data-x='alt=\"q\"' alt=\"old\" src=\"y.jpg\">",
    "3": '<img src="z.jpg" alt="a" alt="b">',
    "4": '<img alt = "spaced" src=bare.jpg>',
    "5": '<img title="x src=evil.jpg" src="w.jpg">',
}
new = {"1": "New one", "2": "New two", "3": "New three", "4": "New four", "5": "New five"}
state = {"posts": {k: {"content": v, "type": "page"} for k, v in posts.items()}, "meta": {}}
state["posts"]["900"] = {"content": "", "type": "attachment"}
state["posts"]["901"] = {"content": "", "type": "page"}
state["meta"] = {"900": {"_wp_attachment_image_alt": "applied alt"}, "901": {"_wp_attachment_image_alt": "applied alt"}}
json.dump(state, open(tmp + "/state0.json", "w"))
decisions = [{"key": "p%s-i0" % k, "kind": "content", "post_id": int(k), "index": 0, "tag_hash": hashlib.md5(re.search(r"<img\b[^>]*>", v).group(0).encode()).hexdigest(),
              "action": "set", "new_alt": new[k], "attachment_id": 0, "update_library": False} for k, v in posts.items()]
for name, extra in (("ok", {"site": "https://example.edu/", "blog_id": 1}), ("nosite", {}), ("emptysite", {"site": ""}),
                    ("othersite", {"site": "https://other.edu/"}), ("otherblog", {"site": "https://example.edu/", "blog_id": 2})):
    json.dump(dict(extra, decisions=decisions), open("%s/dec-%s.json" % (tmp, name), "w"))
json.dump({"site": "https://example.edu/", "decisions": [dict(decisions[0], new_alt="THROW-ON-SAVE")]}, open(tmp + "/dec-throw.json", "w"))
PY

# --- finding 11: the site guard ---------------------------------------------------------------
for name in nosite emptysite othersite otherblog; do
  cp "$TMP/state0.json" "$TMP/state.json"
  out="$(runphp "$APPLY" '["apply=1"]' "$TMP/dec-$name.json")"
  has "$(jget "$out" 'd.get("error", "")')" "Nothing was changed" "apply refuses decisions with $name"
  has "$(jget "$out" 'd.get("error", "")')" "$( [ $name = otherblog ] && echo 'site ID 2' || echo 'Nothing' )" "the $name refusal says why"
  has "$(post 1)" 'title="a alt=b c" src="x.jpg">' "[$name] nothing is written"
  nodiag "$out" "[$name] the refusal raises no PHP diagnostic"
done

# --- findings 12 and 13: the edit, and the filters around the save ----------------------------
cp "$TMP/state0.json" "$TMP/state.json"
out="$(runphp "$APPLY" '["apply=1"]' "$TMP/dec-ok.json")"
nodiag "$out" "the apply raises no PHP diagnostic"
has "$(post 1)" '<img title="a alt=b c" src="x.jpg" alt="New one">' "alt= inside a title value is not taken for the alt attribute"
has "$(post 2)" "<img data-x='alt=\"q\"' alt=\"New two\" src=\"y.jpg\">" "alt= inside a single-quoted value is left alone and the real alt is set"
has "$(post 3)" '<img src="z.jpg" alt="a" alt="b">' "a tag with two alt attributes is not edited"
has "$(jget "$out" '[r["reason"] for r in d["results"] if r["key"] == "p3-i0"]')" "cannot be read unambiguously" "the skip says why"
has "$(post 4)" '<img alt="New four" src=bare.jpg>' "a spaced alt and a bare src are read"
has "$(post 5)" '<img title="x src=evil.jpg" src="w.jpg" alt="New five">' "src= inside a title value is not taken for the src attribute"
has "$out" 'HOOK {"10":{"wp_filter_post_kses"' "apply puts the content_save_pre filters back after the save"
hasnt "$out" '"filters_during_save":true' "apply saves with the content_save_pre filters removed"
"$PY" -I -c 'import hashlib,json,sys; s=json.load(open(sys.argv[1])); print(hashlib.sha256(s["posts"]["1"]["content"].encode()).hexdigest())' "$TMP/state.json" > "$TMP/h1"
has "$(jget "$out" '[p.get("applied_sha256") for p in d["posts"] if p["post_id"] == 1]')" "$(cat "$TMP/h1")" "apply records the SHA-256 of the content it left"
printf '%s\n' "$out" > "$TMP/apply-raw.txt"
cp "$TMP/state.json" "$TMP/state-applied.json"

cp "$TMP/state0.json" "$TMP/state.json"
out="$(runphp "$APPLY" '["apply=1"]' "$TMP/dec-throw.json")"
has "$out" "THREW the save failed" "the stubbed save throws"
has "$out" 'HOOK {"10":{"wp_filter_post_kses"' "apply puts the filters back when the save throws"

# --- finding 10: restore ----------------------------------------------------------------------
"$PY" -I "$ALT" parse "$TMP/apply-raw.txt" -o "$TMP/applied.json" >/dev/null 2>&1 || { echo "  FAIL parse of the apply output"; fail=1; }
"$PY" -I "$ALT" report "$TMP/applied.json" --dir "$TMP/run" >/dev/null 2>&1
"$PY" -I "$ALT" build-restore "$TMP"/run/apply-result-*.json -o "$TMP/restore-run.php" >/dev/null 2>&1 || { echo "  FAIL build-restore"; fail=1; }
cp "$TMP/state-applied.json" "$TMP/state.json"
"$PY" -I -c 'import json,sys; s=json.load(open(sys.argv[1])); s["posts"]["2"]["content"] += "<p>Edited later.</p>"; json.dump(s, open(sys.argv[1], "w"))' "$TMP/state.json"
out="$(runphp "$TMP/restore-run.php" '["apply=1"]' "")"
nodiag "$out" "the restore raises no PHP diagnostic"
has "$(post 1)" '<p>One</p><img title="a alt=b c" src="x.jpg">' "a post the apply left as it was is restored"
has "$(post 2)" "Edited later." "a post edited after the apply is not restored"
has "$(jget "$out" '[p.get("reason") for p in d["posts"] if p["post_id"] == 2]')" "changed since the apply, not restored" "the restore says the post changed since the apply"
has "$out" 'HOOK {"10":{"wp_filter_post_kses"' "restore puts the content_save_pre filters back after the save"

# Hand-made restore data: what build-restore would never write.
restore_with() {  # $1 = restore data as JSON
  local b64; b64="$(printf '%s' "$1" | base64 | tr -d '\n')"
  { printf "<?php\n\$alt_text_restore_data = json_decode( base64_decode( '%s' ), true );\n" "$b64"; sed '1s/^<?php//' "$RESTORE"; } > "$TMP/hand.php"
  cp "$TMP/state0.json" "$TMP/state.json"
  runphp "$TMP/hand.php" '["apply=1"]' ""
}
out="$(restore_with '{"posts":[],"library":[]}')"
has "$(jget "$out" 'd.get("error", "")')" "does not say which site" "restore refuses a backup that names no site"
nodiag "$out" "the no-site refusal raises no PHP diagnostic"
out="$(restore_with '{"site":"https://example.edu/","blog_id":3,"posts":[],"library":[]}')"
has "$(jget "$out" 'd.get("error", "")')" "site ID 3" "restore refuses a backup from another site ID"
out="$(restore_with '{"site":"https://example.edu/","posts":[{"post_id":1,"content_b64":"","applied_sha256":"x"},{"post_id":3,"content_b64":"!!not base64!!","applied_sha256":"x"}],"library":[{"attachment_id":901,"before":"old","after":"applied alt"},{"attachment_id":900,"before":"old","after":"applied alt"}]}')"
has "$(post 1)" '<img title="a alt=b c" src="x.jpg">' "an empty backup is not written over the post"
has "$(post 3)" '<img src="z.jpg" alt="a" alt="b">' "a backup that is not base64 is not written"
has "$(jget "$out" '[p["status"] for p in d["posts"]]')" "['skipped', 'skipped']" "both bad backups are skipped"
has "$(jget "$out" '[(i["attachment_id"], i["status"]) for i in d["library"]]')" "[(901, 'skipped'), (900, 'restored')]" "a library alt is restored only on an attachment"

[ "$fail" = 0 ] && echo "  PASS alt-text apply and restore guards"
exit "$fail"
