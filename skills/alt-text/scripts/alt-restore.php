<?php
/**
 * Put back what alt-apply.php changed, from the backup in its output.
 *
 * Developer path: for someone with WP-CLI where WordPress runs (references/developer-wp-cli.md).
 *
 * Build the runnable file with
 *   python3 alt.py build-restore apply-result.json -o restore-run.php
 * then run it with WP-CLI (dry run unless apply=1):
 *   wp eval-file - --url=<site> < restore-run.php
 *   wp eval-file - apply=1 --url=<site> < restore-run.php
 *
 * Saves the same way the apply script does: wp_update_post() with the content_save_pre filters
 * removed for the save and put back after it, so kses cannot strip HTML from the restored page,
 * then reads it back. Refuses the run if the backup does not name its site, or names another
 * site or site ID. A post is restored only if its content is still what the apply left (the
 * SHA-256 hash the apply recorded) and its backup decodes; a library alt only if it still holds
 * the value the apply wrote and the item is an attachment.
 */

$alt_text_restore = static function ( $args, $data ) {
	$apply = in_array( 'apply=1', (array) $args, true );
	$emit  = static function ( $out ) {
		echo "\n@@ALT-JSON-BEGIN@@\n" . wp_json_encode( $out, JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE | JSON_PARTIAL_OUTPUT_ON_ERROR ) . "\n@@ALT-JSON-END@@\n";
	};
	if ( ! is_array( $data ) ) {
		$emit( array( 'error' => 'No restore data. Build the file with alt.py build-restore.' ) );
		return;
	}
	$site = home_url( '/' );
	if ( empty( $data['site'] ) || ! is_string( $data['site'] ) ) {
		$emit( array( 'error' => 'This backup does not say which site it is from. Build the file with alt.py build-restore. Nothing was changed.' ) );
		return;
	}
	if ( untrailingslashit( $data['site'] ) !== untrailingslashit( $site ) ) {
		$emit( array( 'error' => 'This backup is from ' . $data['site'] . ' but this run is on ' . $site . '. Check --url. Nothing was changed.' ) );
		return;
	}
	if ( isset( $data['blog_id'] ) && '' !== $data['blog_id'] && (int) $data['blog_id'] !== (int) get_current_blog_id() ) {
		$emit( array( 'error' => 'This backup is from site ID ' . (int) $data['blog_id'] . ' but this run is on site ID ' . (int) get_current_blog_id() . '. Check --url. Nothing was changed.' ) );
		return;
	}
	$posts   = array();
	$library = array();
	foreach ( ( isset( $data['posts'] ) && is_array( $data['posts'] ) ? $data['posts'] : array() ) as $p ) {
		$id      = isset( $p['post_id'] ) ? (int) $p['post_id'] : 0;
		$content = isset( $p['content_b64'] ) && is_string( $p['content_b64'] ) && '' !== $p['content_b64'] ? base64_decode( $p['content_b64'], true ) : false;
		$entry   = array( 'post_id' => $id );
		$current = $id && get_post( $id ) ? (string) get_post_field( 'post_content', $id, 'raw' ) : null;
		if ( false === $content || '' === $content ) {
			$entry['status'] = 'skipped';
			$entry['reason'] = 'The backup for this post is empty or not valid base64; not restored.';
		} elseif ( null === $current ) {
			$entry['status'] = 'skipped';
			$entry['reason'] = 'Post no longer exists.';
		} elseif ( $current === $content ) {
			$entry['status'] = 'unchanged';
		} elseif ( empty( $p['applied_sha256'] ) || ! is_string( $p['applied_sha256'] ) ) {
			$entry['status'] = 'skipped';
			$entry['reason'] = 'The backup does not record what the apply wrote, so a later edit cannot be told apart; not restored. Use the post\'s revisions in wp-admin.';
		} elseif ( ! hash_equals( strtolower( $p['applied_sha256'] ), hash( 'sha256', $current ) ) ) {
			$entry['status'] = 'skipped';
			$entry['reason'] = 'The post changed since the apply, not restored.';
		} elseif ( $apply ) {
			// remove_all_filters() empties the hook object in place, so the hook is put back
			// from a copy, whatever the save does.
			$saved = isset( $GLOBALS['wp_filter']['content_save_pre'] ) && is_object( $GLOBALS['wp_filter']['content_save_pre'] ) ? clone $GLOBALS['wp_filter']['content_save_pre'] : null;
			remove_all_filters( 'content_save_pre' );
			try {
				$r = wp_update_post( wp_slash( array( 'ID' => $id, 'post_content' => $content ) ), true );
			} finally {
				if ( null !== $saved ) {
					$GLOBALS['wp_filter']['content_save_pre'] = $saved;
				}
			}
			clean_post_cache( $id );
			$entry['status'] = is_wp_error( $r ) ? 'failed' : ( (string) get_post_field( 'post_content', $id, 'raw' ) === $content ? 'restored' : 'restored-with-differences' );
			if ( is_wp_error( $r ) ) {
				$entry['reason'] = $r->get_error_message();
			}
		} else {
			$entry['status'] = 'would-restore';
		}
		$posts[] = $entry;
	}
	foreach ( ( isset( $data['library'] ) && is_array( $data['library'] ) ? $data['library'] : array() ) as $l ) {
		$id      = isset( $l['attachment_id'] ) ? (int) $l['attachment_id'] : 0;
		$current = get_post_meta( $id, '_wp_attachment_image_alt', true );
		$item    = array( 'attachment_id' => $id, 'from' => $current, 'to' => isset( $l['before'] ) ? $l['before'] : null );
		if ( ! $id || 'attachment' !== get_post_type( $id ) ) {
			$item['status'] = 'skipped';
			$item['reason'] = 'Not a Media Library item on this site.';
		} elseif ( ! isset( $l['before'], $l['after'] ) || ! is_string( $l['before'] ) || ! is_string( $l['after'] ) ) {
			$item['status'] = 'skipped';
			$item['reason'] = 'The backup for this item is incomplete; not restored.';
		} elseif ( $current !== $l['after'] ) {
			$item['status'] = 'skipped';
			$item['reason'] = 'The library alt was changed again after the apply; left as it is.';
		} elseif ( $apply ) {
			update_post_meta( $id, '_wp_attachment_image_alt', wp_slash( $l['before'] ) );
			$item['status'] = get_post_meta( $id, '_wp_attachment_image_alt', true ) === $l['before'] ? 'restored' : 'failed';
		} else {
			$item['status'] = 'would-restore';
		}
		$library[] = $item;
	}
	$emit(
		array(
			'tool'    => 'alt-text restore 1',
			'site'    => $site,
			'applied' => $apply,
			'posts'   => $posts,
			'library' => $library,
		)
	);
};

$alt_text_restore( isset( $args ) ? $args : array(), isset( $alt_text_restore_data ) ? $alt_text_restore_data : null );
