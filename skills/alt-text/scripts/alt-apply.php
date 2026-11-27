<?php
/**
 * Apply approved alt-text decisions to one WordPress site.
 *
 * Developer path: for someone with WP-CLI where WordPress runs (references/developer-wp-cli.md).
 *
 * Dry run unless the argument apply=1 is given. Build the runnable file with
 *   python3 alt.py build-apply inventory.json decisions.json -o apply-run.php
 * which puts the decisions inside the file, then run it with WP-CLI, from a file or STDIN:
 *   wp eval-file - --url=<site> < apply-run.php              (dry run)
 *   wp eval-file - apply=1 --url=<site> < apply-run.php      (write)
 * Run without the build step, the decisions come from decisions=<path on the server>.
 *
 * For each decision it:
 *   - refuses the whole run if the decisions were made for a different site;
 *   - finds the same <img> tag that the inventory saw (same position and byte-for-byte the same
 *     tag, or the only tag with those bytes) and skips it if the tag has changed since;
 *   - skips images whose block keeps alt in its block settings (the editor would undo the edit);
 *   - changes only the alt attribute, and only on that tag;
 *   - saves through wp_update_post(), so WordPress keeps a revision and runs its save hooks,
 *     with the content_save_pre filters removed for the save: with no logged-in user WP-CLI
 *     would otherwise run kses and strip HTML the author was allowed to use;
 *   - reads the content back and reports whether it is exactly the expected content;
 *   - updates the Media Library alt only when asked, only if it still holds the value the
 *     inventory saw, and, for an image placed in a page, only if the file on the page is the
 *     library item's own file (a wp-image-N class copied onto another image names the wrong item).
 *
 * Output is JSON between @@ALT-JSON-BEGIN@@ and @@ALT-JSON-END@@. In apply mode it includes each
 * changed post's original content (base64) and each library item's previous alt, as the backup.
 */

$alt_text_apply = static function ( $args, $embedded ) {
	$opt = array(
		'apply'     => '0',
		'decisions' => '',
	);
	foreach ( (array) $args as $arg ) {
		if ( false !== strpos( $arg, '=' ) ) {
			list( $k, $v ) = explode( '=', $arg, 2 );
			if ( array_key_exists( $k, $opt ) ) {
				$opt[ $k ] = $v;
			}
		}
	}
	$apply = '1' === $opt['apply'];
	$emit  = static function ( $out ) {
		echo "\n@@ALT-JSON-BEGIN@@\n" . wp_json_encode( $out, JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE | JSON_PARTIAL_OUTPUT_ON_ERROR ) . "\n@@ALT-JSON-END@@\n";
	};

	$data = $embedded;
	if ( null === $data && '' !== $opt['decisions'] && is_readable( $opt['decisions'] ) ) {
		$data = json_decode( (string) file_get_contents( $opt['decisions'] ), true );
	}
	if ( ! is_array( $data ) || empty( $data['decisions'] ) || ! is_array( $data['decisions'] ) ) {
		$emit( array( 'error' => 'No decisions. Build the file with alt.py build-apply, or pass decisions=<path>.' ) );
		return;
	}

	$site = home_url( '/' );
	if ( isset( $data['site'] ) && untrailingslashit( $data['site'] ) !== untrailingslashit( $site ) ) {
		$emit(
			array(
				'error' => 'These decisions were made for ' . $data['site'] . ' but this run is on ' . $site . '. Check --url. Nothing was changed.',
			)
		);
		return;
	}

	// Plain text in, an HTML attribute value out. Only &, ", < and > are encoded, which is what
	// the block editor's own serializer does, so the edited tag reads as the editor would write it.
	$attr_value = static function ( $text ) {
		$text = trim( preg_replace( '/\s+/u', ' ', wp_strip_all_tags( (string) $text ) ) );
		return str_replace( array( '&', '"', '<', '>' ), array( '&amp;', '&quot;', '&lt;', '&gt;' ), $text );
	};

	// The uploaded file's name without size suffix or extension, as alt.py file_stem() reads it.
	$file_stem = static function ( $path ) {
		$name = rawurldecode( basename( (string) wp_parse_url( (string) $path, PHP_URL_PATH ) ) );
		return strtolower( preg_replace( '/(?:-\d+x\d+|-scaled|-rotated|-e\d{10,})*\.\w+$/', '', $name ) );
	};

	$set_alt = static function ( $tag, $value ) {
		$alt_re = '/(\s)alt(\s*=\s*(?:"[^"]*"|\'[^\']*\'|[^\s"\'>]+))?(?=[\s\/>])/i';
		if ( preg_match( $alt_re, $tag ) ) {
			return preg_replace_callback(
				$alt_re,
				static function ( $m ) use ( $value ) {
					return $m[1] . 'alt="' . $value . '"';
				},
				$tag,
				1
			);
		}
		$src_re = '/(\ssrc\s*=\s*(?:"[^"]*"|\'[^\']*\'|[^\s"\'>]+))/i';
		if ( preg_match( $src_re, $tag ) ) {
			return preg_replace( $src_re, '$1 alt="' . str_replace( array( '\\', '$' ), array( '\\\\', '\\$' ), $value ) . '"', $tag, 1 );
		}
		return preg_replace( '/^<img\b/i', '<img alt="' . str_replace( array( '\\', '$' ), array( '\\\\', '\\$' ), $value ) . '"', $tag, 1 );
	};

	$block_keeps_alt = static function ( $content, $offset ) {
		$stack = array();
		if ( preg_match_all( '/<!--\s+(\/)?wp:([a-z0-9\/-]+)(\s+(\{.*?\}))?\s*(\/)?-->/s', substr( $content, 0, $offset ), $m, PREG_SET_ORDER ) ) {
			foreach ( $m as $c ) {
				if ( ! empty( $c[1] ) ) {
					array_pop( $stack );
				} elseif ( empty( $c[5] ) ) {
					$stack[] = isset( $c[4] ) ? json_decode( $c[4], true ) : null;
				}
			}
		}
		$top   = end( $stack );
		$found = false;
		if ( is_array( $top ) ) {
			array_walk_recursive(
				$top,
				static function ( $v, $k ) use ( &$found ) {
					if ( is_string( $k ) && preg_match( '/alt$/i', $k ) ) {
						$found = true;
					}
				}
			);
		}
		return $found;
	};

	$results = array();
	$posts   = array();
	$library = array();
	$by_post = array();
	$lib_ops = array();

	foreach ( $data['decisions'] as $d ) {
		$action = isset( $d['action'] ) ? $d['action'] : 'skip';
		if ( 'skip' === $action ) {
			continue;
		}
		$new = 'decorative' === $action ? '' : (string) ( isset( $d['new_alt'] ) ? $d['new_alt'] : '' );
		if ( 'set' === $action && '' === trim( $new ) ) {
			$results[] = array(
				'key'    => $d['key'],
				'status' => 'skipped',
				'reason' => 'Approved text is empty; use action decorative for alt="".',
			);
			continue;
		}
		if ( 'content' === ( isset( $d['kind'] ) ? $d['kind'] : '' ) ) {
			$by_post[ (int) $d['post_id'] ][] = $d + array( '_new' => $new );
		}
		$aid = isset( $d['attachment_id'] ) ? (int) $d['attachment_id'] : 0;
		$lib = ! empty( $d['update_library'] ) || in_array( isset( $d['kind'] ) ? $d['kind'] : '', array( 'featured', 'gallery', 'library' ), true );
		if ( $aid && $lib && ( 'set' === $action || ! empty( $d['update_library'] ) ) ) {
			// A content image takes its attachment id from its wp-image-N class, and copied markup
			// can carry that class onto another file. The library alt is written only when the
			// file on the page is the attachment's own; the page's own alt is written either way.
			$page_file = isset( $d['src'] ) ? (string) $d['src'] : '';
			$lib_file  = (string) get_post_meta( $aid, '_wp_attached_file', true );
			if (
				'content' === ( isset( $d['kind'] ) ? $d['kind'] : '' )
				&& 'attachment' === get_post_type( $aid )
				&& ( '' === $file_stem( $page_file ) || $file_stem( $page_file ) !== $file_stem( $lib_file ) )
			) {
				$was       = get_post_meta( $aid, '_wp_attachment_image_alt', true );
				$library[] = array(
					'key'           => $d['key'],
					'attachment_id' => $aid,
					'before'        => is_string( $was ) ? $was : '',
					'after'         => trim( preg_replace( '/\s+/u', ' ', wp_strip_all_tags( $new ) ) ),
					'status'        => 'skipped',
					'reason'        => sprintf(
						'The image on the page is %s, but Media Library item %d is %s, so its library alt is left alone.',
						'' === $page_file ? '(no file)' : basename( (string) wp_parse_url( $page_file, PHP_URL_PATH ) ),
						$aid,
						'' === $lib_file ? '(no file)' : basename( $lib_file )
					),
				);
			} else {
				$lib_ops[ $aid ] = array(
					'key'      => $d['key'],
					'new'      => $new,
					'expected' => isset( $d['library_alt'] ) ? (string) $d['library_alt'] : '',
				);
			}
		}
	}

	foreach ( $by_post as $post_id => $list ) {
		$post = get_post( $post_id );
		if ( ! $post ) {
			foreach ( $list as $d ) {
				$results[] = array(
					'key'    => $d['key'],
					'status' => 'skipped',
					'reason' => 'Post no longer exists.',
				);
			}
			continue;
		}
		$content = (string) $post->post_content;
		preg_match_all( '/<img\b[^>]*>/i', $content, $tags, PREG_OFFSET_CAPTURE );
		$tags  = $tags[0];
		$edits = array();
		foreach ( $list as $d ) {
			$hit = null;
			$i   = (int) $d['index'];
			if ( isset( $tags[ $i ] ) && md5( $tags[ $i ][0] ) === $d['tag_hash'] ) {
				$hit = $tags[ $i ];
			} else {
				$same = array_values(
					array_filter(
						$tags,
						static function ( $t ) use ( $d ) {
							return md5( $t[0] ) === $d['tag_hash'];
						}
					)
				);
				if ( 1 === count( $same ) ) {
					$hit = $same[0];
				}
			}
			if ( ! $hit ) {
				$results[] = array(
					'key'     => $d['key'],
					'post_id' => $post_id,
					'status'  => 'skipped',
					'reason'  => 'The image tag changed since the inventory. Run the inventory again.',
				);
				continue;
			}
			if ( $block_keeps_alt( $content, $hit[1] ) ) {
				$results[] = array(
					'key'     => $d['key'],
					'post_id' => $post_id,
					'status'  => 'skipped',
					'reason'  => 'This block keeps its alt text in the block settings; change it in the editor.',
				);
				continue;
			}
			$new_tag = $set_alt( $hit[0], $attr_value( $d['_new'] ) );
			if ( isset( $edits[ $hit[1] ] ) ) {
				continue;
			}
			$edits[ $hit[1] ] = array( $hit[0], $new_tag, $d );
		}
		if ( ! $edits ) {
			continue;
		}
		krsort( $edits );
		$new_content = $content;
		foreach ( $edits as $offset => $e ) {
			$new_content = substr_replace( $new_content, $e[1], $offset, strlen( $e[0] ) );
		}
		$entry = array(
			'post_id'   => $post_id,
			'title'     => html_entity_decode( get_the_title( $post ), ENT_QUOTES, 'UTF-8' ),
			'permalink' => get_permalink( $post ),
			'images'    => count( $edits ),
		);
		if ( $apply ) {
			$entry['backup_b64'] = base64_encode( $content );
			$saved_filters       = isset( $GLOBALS['wp_filter']['content_save_pre'] ) ? $GLOBALS['wp_filter']['content_save_pre'] : null;
			remove_all_filters( 'content_save_pre' );
			$r = wp_update_post(
				wp_slash(
					array(
						'ID'           => $post_id,
						'post_content' => $new_content,
					)
				),
				true
			);
			if ( null !== $saved_filters ) {
				$GLOBALS['wp_filter']['content_save_pre'] = $saved_filters;
			}
			if ( is_wp_error( $r ) ) {
				$entry['status'] = 'failed';
				$entry['reason'] = $r->get_error_message();
			} else {
				clean_post_cache( $post_id );
				$stored            = (string) get_post_field( 'post_content', $post_id, 'raw' );
				$entry['verified'] = $stored === $new_content;
				$entry['status']   = $entry['verified'] ? 'saved' : 'saved-with-differences';
				if ( ! $entry['verified'] ) {
					$at                = strspn( $stored ^ $new_content, "\0" );
					$entry['reason']   = 'WordPress stored different content from what was sent; first difference at byte ' . $at . '. The backup has the original.';
					$entry['expected'] = substr( $new_content, max( 0, $at - 80 ), 200 );
					$entry['stored']   = substr( $stored, max( 0, $at - 80 ), 200 );
				}
				$revs                 = wp_get_post_revisions( $post_id, array( 'numberposts' => 1 ) );
				$entry['revision_id'] = $revs ? (int) key( $revs ) : null;
			}
		} else {
			$entry['status'] = 'would-save';
		}
		$posts[] = $entry;
		foreach ( $edits as $e ) {
			$results[] = array(
				'key'     => $e[2]['key'],
				'post_id' => $post_id,
				'status'  => $apply ? ( isset( $entry['status'] ) && 'failed' === $entry['status'] ? 'failed' : 'changed' ) : 'would-change',
				'before'  => $e[0],
				'after'   => $e[1],
			);
		}
	}

	foreach ( $lib_ops as $aid => $op ) {
		$current = get_post_meta( $aid, '_wp_attachment_image_alt', true );
		$current = is_string( $current ) ? $current : '';
		$item    = array(
			'key'           => $op['key'],
			'attachment_id' => $aid,
			'before'        => $current,
			'after'         => trim( preg_replace( '/\s+/u', ' ', wp_strip_all_tags( $op['new'] ) ) ),
		);
		if ( 'attachment' !== get_post_type( $aid ) ) {
			$item['status'] = 'skipped';
			$item['reason'] = 'Not a Media Library item on this site.';
		} elseif ( $current !== $op['expected'] ) {
			$item['status'] = 'skipped';
			$item['reason'] = 'The Media Library alt changed since the inventory.';
		} elseif ( $current === $item['after'] ) {
			$item['status'] = 'unchanged';
		} elseif ( $apply ) {
			update_post_meta( $aid, '_wp_attachment_image_alt', wp_slash( $item['after'] ) );
			$stored         = get_post_meta( $aid, '_wp_attachment_image_alt', true );
			$item['status'] = $stored === $item['after'] ? 'changed' : 'failed';
		} else {
			$item['status'] = 'would-change';
		}
		$library[] = $item;
	}

	$emit(
		array(
			'tool'          => 'alt-text apply 1',
			'site'          => $site,
			'blog_id'       => get_current_blog_id(),
			'applied'       => $apply,
			'generated_gmt' => gmdate( 'Y-m-d\TH:i:s\Z' ),
			'posts'         => $posts,
			'library'       => $library,
			'results'       => $results,
		)
	);
};

$alt_text_apply( isset( $args ) ? $args : array(), isset( $alt_text_decisions ) ? $alt_text_decisions : null );
