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
 * removed, so kses cannot strip HTML from the restored page, then reads it back. A library alt
 * is restored only if it still holds the value the apply wrote.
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
	if ( untrailingslashit( $data['site'] ) !== untrailingslashit( $site ) ) {
		$emit( array( 'error' => 'This backup is from ' . $data['site'] . ' but this run is on ' . $site . '. Check --url. Nothing was changed.' ) );
		return;
	}
	$posts   = array();
	$library = array();
	foreach ( $data['posts'] as $p ) {
		$id      = (int) $p['post_id'];
		$content = base64_decode( $p['content_b64'] );
		$entry   = array( 'post_id' => $id );
		if ( ! get_post( $id ) ) {
			$entry['status'] = 'skipped';
			$entry['reason'] = 'Post no longer exists.';
		} elseif ( (string) get_post_field( 'post_content', $id, 'raw' ) === $content ) {
			$entry['status'] = 'unchanged';
		} elseif ( $apply ) {
			$saved = isset( $GLOBALS['wp_filter']['content_save_pre'] ) ? $GLOBALS['wp_filter']['content_save_pre'] : null;
			remove_all_filters( 'content_save_pre' );
			$r = wp_update_post( wp_slash( array( 'ID' => $id, 'post_content' => $content ) ), true );
			if ( null !== $saved ) {
				$GLOBALS['wp_filter']['content_save_pre'] = $saved;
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
	foreach ( $data['library'] as $l ) {
		$id      = (int) $l['attachment_id'];
		$current = get_post_meta( $id, '_wp_attachment_image_alt', true );
		$item    = array( 'attachment_id' => $id, 'from' => $current, 'to' => $l['before'] );
		if ( $current !== $l['after'] ) {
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
