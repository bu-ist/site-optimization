<?php
/**
 * Alt-text inventory for one WordPress site. Read-only.
 *
 * Developer path: for someone with WP-CLI where WordPress runs. The skill's main path needs
 * only the site's public address (references/developer-wp-cli.md has both).
 *
 * Run with WP-CLI, from a file or from STDIN:
 *   wp eval-file alt-inventory.php [key=value ...] --url=<site>
 *   wp eval-file - [key=value ...] --url=<site> < alt-inventory.php
 *
 * Options (all optional):
 *   mode=fill|review|all     fill: missing or empty alt, or a file name or placeholder word
 *                            (default); review: alt present; all: both
 *   scope=content|library    content: images placed in posts, featured images and [gallery]
 *                            images (default); library: every image attachment in the Media Library
 *   post_types=page,post     post types to scan (default: every type with a UI, except attachments)
 *   ids=12,34                only these post IDs (one page, or a handful)
 *   urls=<url>,<url>         only the posts at these addresses; any that do not resolve to a
 *                            post on this site are listed under unresolved_urls
 *   status=publish           post statuses, comma-separated (default publish)
 *   limit=0 offset=0         page through very large sites
 *
 * A password-protected post's images are listed without the text around them (heading,
 * caption, link text and the text before and after are empty).
 *
 * Output is JSON between the markers @@ALT-JSON-BEGIN@@ and @@ALT-JSON-END@@, each on a line
 * of its own, so PHP notices printed by plugins on the same stream do not corrupt it. Nothing
 * is written to the site.
 *
 * Works on WordPress 5.8 (PHP 7.4) and later.
 */

$alt_text_inventory = static function ( $args ) {
	$opt = array(
		'mode'       => 'fill',
		'scope'      => 'content',
		'post_types' => '',
		'ids'        => '',
		'urls'       => '',
		'status'     => 'publish',
		'limit'      => '0',
		'offset'     => '0',
	);
	foreach ( (array) $args as $arg ) {
		if ( false !== strpos( $arg, '=' ) ) {
			list( $k, $v ) = explode( '=', $arg, 2 );
			if ( array_key_exists( $k, $opt ) ) {
				$opt[ $k ] = $v;
			}
		}
	}
	// A file name or a placeholder word is alt text in name only: fill mode takes it, and so
	// does review mode, since it is existing alt. Same rules as state_of() in alt.py.
	$want = static function ( $state ) use ( $opt ) {
		if ( 'all' === $opt['mode'] ) {
			return true;
		}
		if ( 'review' === $opt['mode'] ) {
			return 'filled' === $state || 'placeholder' === $state;
		}
		return 'filled' !== $state;
	};

	$alt_state = static function ( $value, $src = '' ) {
		if ( null === $value ) {
			return 'missing';
		}
		$text = trim( html_entity_decode( $value, ENT_QUOTES, 'UTF-8' ) );
		if ( '' === $text ) {
			return 'empty';
		}
		if ( preg_match( '/\.(jpe?g|png|gif|webp|svg|bmp|tiff?|heic|avif)$/i', $text )
			|| preg_match( '/^(img|dsc|dscn|dcim|pxl|mvimg|screenshot|screen shot)[-_ ]?\d/i', $text )
			|| preg_match( '/^(image|img|photo|photograph|picture|pic|graphic|logo|banner|icon|thumbnail|untitled|spacer|placeholder|click here|alt|alt text|image description|describe the photo|null|none|undefined)$/i', $text ) ) {
			return 'placeholder';
		}
		if ( $src ) {
			$base = preg_replace( '/(?:-\d+x\d+|-scaled|-rotated|-e\d{10,})*\.\w+$/', '', wp_basename( (string) wp_parse_url( $src, PHP_URL_PATH ) ) );
			$norm = static function ( $s ) {
				return strtolower( trim( preg_replace( '/[-_\s]+/', ' ', $s ) ) );
			};
			if ( '' !== $base && $norm( $base ) === $norm( $text ) ) {
				return 'placeholder';
			}
		}
		return 'filled';
	};

	// A slice of content can hold half a shortcode ("New from our faculty[/caption]"), which
	// strip_shortcodes() leaves because it only matches whole ones; drop such lone tags too.
	$shortcode_names = empty( $GLOBALS['shortcode_tags'] ) ? array() : array_keys( $GLOBALS['shortcode_tags'] );
	$lone_shortcode  = $shortcode_names
		? '/\[\/?(?:' . implode( '|', array_map( static function ( $name ) { return preg_quote( $name, '/' ); }, $shortcode_names ) ) . ')(?![\w-])[^\]]*\]/'
		: '';

	$plain = static function ( $html ) use ( $lone_shortcode ) {
		$text = strip_shortcodes( (string) $html );
		if ( '' !== $lone_shortcode ) {
			$text = preg_replace( $lone_shortcode, ' ', $text );
		}
		$text = wp_strip_all_tags( $text, true );
		return trim( preg_replace( '/\s+/u', ' ', html_entity_decode( $text, ENT_QUOTES, 'UTF-8' ) ) );
	};

	$library_alt = static function ( $id ) {
		$v = get_post_meta( $id, '_wp_attachment_image_alt', true );
		return is_string( $v ) ? $v : '';
	};

	// An attachment ID from a src: the full-size URL, then the URL with a -WxH size suffix removed.
	$id_from_src = static function ( $src ) {
		if ( '' === $src ) {
			return 0;
		}
		$id = attachment_url_to_postid( $src );
		if ( ! $id ) {
			$full = preg_replace( '/-\d+x\d+(?=\.[a-z0-9]+(?:$|\?))/i', '', $src );
			if ( $full !== $src ) {
				$id = attachment_url_to_postid( $full );
			}
		}
		return (int) $id;
	};

	// Innermost block comment that opens before $offset and is still open there.
	$enclosing_block = static function ( $content, $offset ) {
		$stack = array();
		if ( preg_match_all( '/<!--\s+(\/)?wp:([a-z0-9\/-]+)(\s+(\{.*?\}))?\s*(\/)?-->/s', substr( $content, 0, $offset ), $m, PREG_SET_ORDER ) ) {
			foreach ( $m as $c ) {
				if ( ! empty( $c[1] ) ) {
					array_pop( $stack );
				} elseif ( empty( $c[5] ) ) {
					$stack[] = array(
						'name'  => $c[2],
						'attrs' => isset( $c[4] ) ? json_decode( $c[4], true ) : null,
					);
				}
			}
		}
		$top = end( $stack );
		if ( ! $top ) {
			return array( null, false );
		}
		$attrs       = is_array( $top['attrs'] ) ? $top['attrs'] : array();
		$alt_in_json = false;
		array_walk_recursive(
			$attrs,
			static function ( $v, $k ) use ( &$alt_in_json ) {
				if ( is_string( $k ) && preg_match( '/alt$/i', $k ) ) {
					$alt_in_json = true;
				}
			}
		);
		return array( false === strpos( $top['name'], '/' ) ? 'core/' . $top['name'] : $top['name'], $alt_in_json );
	};

	$unresolved = array();
	if ( '' !== $opt['urls'] ) {
		$found = array();
		foreach ( array_filter( array_map( 'trim', explode( ',', $opt['urls'] ) ) ) as $url ) {
			$id = url_to_postid( $url );
			if ( ! $id && untrailingslashit( strtok( $url, '?#' ) ) === untrailingslashit( home_url() ) ) {
				$id = (int) get_option( 'page_on_front' );
			}
			if ( $id ) {
				$found[] = $id;
			} else {
				$unresolved[] = $url;
			}
		}
		$opt['ids'] = implode( ',', array_filter( array_merge( $found, array_map( 'intval', array_filter( explode( ',', $opt['ids'] ) ) ) ) ) );
		if ( '' === $opt['ids'] ) {
			$opt['ids'] = '0';
		}
	}

	$images   = array();
	$featured = array();
	$gallery  = array();
	$library  = array();
	$placed   = array(); // attachment ID => number of placements found in content.

	if ( 'library' !== $opt['scope'] ) {
		$types = array_filter( array_map( 'trim', explode( ',', $opt['post_types'] ) ) );
		if ( ! $types ) {
			$types = array_values( array_diff( get_post_types( array( 'show_ui' => true ) ), array( 'attachment', 'wp_block', 'wp_template', 'wp_template_part', 'wp_navigation' ) ) );
		}
		$q = array(
			'post_type'              => $types,
			'post_status'            => array_filter( array_map( 'trim', explode( ',', $opt['status'] ) ) ),
			'posts_per_page'         => (int) $opt['limit'] > 0 ? (int) $opt['limit'] : -1,
			'offset'                 => (int) $opt['offset'],
			'orderby'                => 'ID',
			'order'                  => 'ASC',
			'fields'                 => 'ids',
			'no_found_rows'          => true,
			'suppress_filters'       => true,
			'update_post_term_cache' => false,
		);
		if ( '' !== $opt['ids'] ) {
			$q['post__in']    = array_map( 'intval', explode( ',', $opt['ids'] ) );
			$q['post_status'] = 'any';
		}
		$ids = get_posts( $q );

		foreach ( $ids as $post_id ) {
			$post = get_post( $post_id );
			if ( ! $post ) {
				continue;
			}
			$content = (string) $post->post_content;
			// A password-protected post's text is for those who have the password: its images
			// are listed, with none of the text around them.
			$locked = '' !== (string) $post->post_password;
			$page    = array(
				'post_id'      => (int) $post_id,
				'post_type'    => $post->post_type,
				'post_title'   => html_entity_decode( get_the_title( $post ), ENT_QUOTES, 'UTF-8' ),
				'permalink'    => get_permalink( $post ),
				'modified_gmt' => $post->post_modified_gmt,
			);

			if ( false !== stripos( $content, '<img' ) && preg_match_all( '/<img\b[^>]*>/i', $content, $tags, PREG_OFFSET_CAPTURE ) ) {
				// HTML comments (an unclosed one runs to the end): an <img> inside one is never
				// delivered, so it gets no record. $index stays the position among all <img>
				// matches, which is how the apply step finds the tag.
				$hidden = array();
				if ( preg_match_all( '/<!--.*?(?:-->|\z)/s', $content, $comment_hits, PREG_OFFSET_CAPTURE ) ) {
					foreach ( $comment_hits[0] as $comment_hit ) {
						$hidden[] = array( $comment_hit[1], $comment_hit[1] + strlen( $comment_hit[0] ) );
					}
				}
				foreach ( $tags[0] as $index => $hit ) {
					list( $tag, $offset ) = $hit;
					foreach ( $hidden as $range ) {
						if ( $offset > $range[0] && $offset < $range[1] ) {
							continue 2;
						}
					}
					$attrs                = wp_kses_hair( substr( $tag, 4, -1 ), wp_allowed_protocols() );
					$alt                  = isset( $attrs['alt'] ) ? $attrs['alt']['value'] : null;
					$src                  = isset( $attrs['src'] ) ? $attrs['src']['value'] : '';
					$state                = $alt_state( $alt, $src );
					$class                = isset( $attrs['class'] ) ? $attrs['class']['value'] : '';
					$aid                  = preg_match( '/\bwp-image-(\d+)\b/', $class, $cm ) ? (int) $cm[1] : $id_from_src( $src );
					if ( $aid ) {
						$placed[ $aid ] = isset( $placed[ $aid ] ) ? $placed[ $aid ] + 1 : 1;
					}
					if ( ! $want( $state ) ) {
						continue;
					}

					$before = substr( $content, 0, $offset );
					$after  = substr( $content, $offset + strlen( $tag ) );

					// Link around the image: the last <a ...> opened before it and not closed.
					$link_href = null;
					$last_a    = strripos( $before, '<a ' );
					if ( false !== $last_a && false === stripos( substr( $before, $last_a ), '</a>' ) && preg_match( '/<a\s[^>]*>/i', substr( $before, $last_a ), $am ) ) {
						$a_attrs   = wp_kses_hair( substr( $am[0], 2, -1 ), wp_allowed_protocols() );
						$link_href = isset( $a_attrs['href'] ) ? $a_attrs['href']['value'] : '';
					}
					// Visible text in the same link, beside the image.
					$link_text = '';
					if ( null !== $link_href ) {
						$close     = stripos( $after, '</a>' );
						$link_text = $plain( substr( $before, $last_a ) . ( false === $close ? '' : substr( $after, 0, $close ) ) );
					}

					// Caption: figcaption in the same figure, or a [caption] shortcode around the image.
					$caption = '';
					$fig     = strripos( $before, '<figure' );
					if ( false !== $fig && false === stripos( substr( $before, $fig ), '</figure>' ) ) {
						$fig_end = stripos( $after, '</figure>' );
						$inside  = false === $fig_end ? $after : substr( $after, 0, $fig_end );
						if ( preg_match( '/<figcaption[^>]*>(.*?)<\/figcaption>/is', $inside, $fm ) ) {
							$caption = $plain( $fm[1] );
						}
					}
					if ( '' === $caption ) {
						$open = strripos( $before, '[caption' );
						if ( false !== $open && false === stripos( substr( $before, $open ), '[/caption]' ) ) {
							$end = stripos( $after, '[/caption]' );
							if ( false !== $end ) {
								$caption = $plain( substr( $after, 0, $end ) );
							}
						}
					}

					$heading = '';
					if ( preg_match_all( '/<h([1-6])[^>]*>(.*?)<\/h\1>/is', $before, $hm ) ) {
						$heading = $plain( end( $hm[2] ) );
					}
					list( $block, $alt_in_block_attrs ) = $enclosing_block( $content, $offset );

					$images[] = $page + array(
						'key'                => 'p' . $post_id . '-i' . $index,
						'kind'               => 'content',
						'index'              => $index,
						'tag_hash'           => md5( $tag ),
						'tag'                => $tag,
						'src'                => $src,
						'attachment_id'      => $aid,
						'alt_state'          => $state,
						'alt'                => null === $alt ? null : html_entity_decode( $alt, ENT_QUOTES, 'UTF-8' ),
						'library_alt'        => $aid ? $library_alt( $aid ) : null,
						'title_attr'         => isset( $attrs['title'] ) ? html_entity_decode( $attrs['title']['value'], ENT_QUOTES, 'UTF-8' ) : null,
						'link_href'          => $link_href,
						'link_text'          => $locked ? '' : $link_text,
						'caption'            => $locked ? '' : $caption,
						'heading'            => $locked ? '' : $heading,
						'text_before'        => $locked ? '' : mb_substr( $plain( $before ), -300 ),
						'text_after'         => $locked ? '' : mb_substr( $plain( $after ), 0, 300 ),
						'block'              => $block,
						'alt_in_block_attrs' => $alt_in_block_attrs,
					);
				}
			}

			// [gallery] shortcodes render each image with its Media Library alt.
			// Each thumbnail is a link's only content: to the attachment page by default, to the
			// file with link="file", none with link="none" (gallery_shortcode() in wp-includes/media.php).
			if ( false !== strpos( $content, '[gallery' ) && preg_match_all( '/\[gallery\b([^\]]*)\]/i', $content, $gm, PREG_OFFSET_CAPTURE ) ) {
				foreach ( $gm[1] as $gn => $gallery_match ) {
					$gallery_atts = $gallery_match[0];
					// The text around the shortcode, as for an <img>: the heading above it and 300
					// characters either side.
					$g_before  = substr( $content, 0, $gm[0][ $gn ][1] );
					$g_after   = substr( $content, $gm[0][ $gn ][1] + strlen( $gm[0][ $gn ][0] ) );
					$g_heading = '';
					if ( preg_match_all( '/<h([1-6])[^>]*>(.*?)<\/h\1>/is', $g_before, $ghm ) ) {
						$g_heading = $plain( end( $ghm[2] ) );
					}
					$gatts = shortcode_parse_atts( $gallery_atts );
					$gatts = is_array( $gatts ) ? $gatts : array();
					$glink = isset( $gatts['link'] ) ? (string) $gatts['link'] : '';
					$list  = isset( $gatts['ids'] ) ? (string) $gatts['ids'] : '';
					foreach ( array_filter( array_map( 'intval', explode( ',', $list ) ) ) as $aid ) {
						$placed[ $aid ] = isset( $placed[ $aid ] ) ? $placed[ $aid ] + 1 : 1;
						$lib            = $library_alt( $aid );
						$lib_state      = $alt_state( $lib, (string) wp_get_attachment_url( $aid ) );
						if ( $want( $lib_state ) ) {
							$gallery[] = $page + array(
								'key'           => 'p' . $post_id . '-g' . $aid,
								'kind'          => 'gallery',
								'attachment_id' => $aid,
								'src'           => (string) wp_get_attachment_url( $aid ),
								'alt_state'     => $lib_state,
								'alt'           => $lib,
								'library_alt'   => $lib,
								'caption'       => $plain( wp_get_attachment_caption( $aid ) ),
								'link_href'     => 'none' === $glink ? null : ( 'file' === $glink ? (string) wp_get_attachment_url( $aid ) : (string) get_attachment_link( $aid ) ),
								'link_text'     => '',
								'heading'       => $locked ? '' : $g_heading,
								'text_before'   => $locked ? '' : mb_substr( $plain( $g_before ), -300 ),
								'text_after'    => $locked ? '' : mb_substr( $plain( $g_after ), 0, 300 ),
							);
						}
					}
				}
			}

			// Featured images render with their Media Library alt wherever the theme shows them.
			$thumb = (int) get_post_thumbnail_id( $post );
			if ( $thumb ) {
				$placed[ $thumb ] = isset( $placed[ $thumb ] ) ? $placed[ $thumb ] + 1 : 1;
				$lib              = $library_alt( $thumb );
				$lib_state        = $alt_state( $lib, (string) wp_get_attachment_url( $thumb ) );
				if ( $want( $lib_state ) ) {
					$featured[] = $page + array(
						'key'           => 'p' . $post_id . '-f' . $thumb,
						'kind'          => 'featured',
						'attachment_id' => $thumb,
						'src'           => (string) wp_get_attachment_url( $thumb ),
						'alt_state'     => $lib_state,
						'alt'           => $lib,
						'library_alt'   => $lib,
						'caption'       => $plain( wp_get_attachment_caption( $thumb ) ),
						'text_after'    => $locked ? '' : mb_substr( $plain( $content ), 0, 300 ),
					);
				}
			}
		}
	}

	if ( 'library' === $opt['scope'] ) {
		$att = get_posts(
			array(
				'post_type'      => 'attachment',
				'post_status'    => 'inherit',
				'post_mime_type' => 'image',
				'posts_per_page' => (int) $opt['limit'] > 0 ? (int) $opt['limit'] : -1,
				'offset'         => (int) $opt['offset'],
				'orderby'        => 'ID',
				'order'          => 'ASC',
				'no_found_rows'  => true,
			)
		);
		foreach ( $att as $a ) {
			$lib       = $library_alt( $a->ID );
			$lib_state = $alt_state( $lib, (string) wp_get_attachment_url( $a->ID ) );
			if ( ! $want( $lib_state ) ) {
				continue;
			}
			$parent    = $a->post_parent ? get_post( $a->post_parent ) : null;
			$library[] = array(
				'key'           => 'a' . $a->ID,
				'kind'          => 'library',
				'attachment_id' => (int) $a->ID,
				'src'           => (string) wp_get_attachment_url( $a->ID ),
				'alt_state'     => $lib_state,
				'alt'           => $lib,
				'library_alt'   => $lib,
				'post_title'    => html_entity_decode( $a->post_title, ENT_QUOTES, 'UTF-8' ),
				'caption'       => $plain( $a->post_excerpt ),
				'description'   => mb_substr( $plain( $a->post_content ), 0, 300 ),
				'parent_title'  => $parent ? html_entity_decode( get_the_title( $parent ), ENT_QUOTES, 'UTF-8' ) : null,
				'parent_link'   => $parent ? get_permalink( $parent ) : null,
			);
		}
	}

	$records = array_merge( $images, $gallery, $featured, $library );
	foreach ( $records as &$r ) {
		$r['placements'] = ! empty( $r['attachment_id'] ) && isset( $placed[ $r['attachment_id'] ] ) ? $placed[ $r['attachment_id'] ] : 0;
	}
	unset( $r );

	$out = array(
		'tool'          => 'alt-text inventory 1',
		'site'          => home_url( '/' ),
		'blog_id'       => get_current_blog_id(),
		'wp_version'    => get_bloginfo( 'version' ),
		'generated_gmt' => gmdate( 'Y-m-d\TH:i:s\Z' ),
		'options'       => $opt,
		'unresolved_urls' => $unresolved,
		'records'       => $records,
		'counts'        => array(
			'content'  => count( $images ),
			'gallery'  => count( $gallery ),
			'featured' => count( $featured ),
			'library'  => count( $library ),
		),
	);
	echo "\n@@ALT-JSON-BEGIN@@\n" . wp_json_encode( $out, JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE | JSON_PARTIAL_OUTPUT_ON_ERROR ) . "\n@@ALT-JSON-END@@\n";
};

$alt_text_inventory( isset( $args ) ? $args : array() );
