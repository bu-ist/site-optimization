/**
 * page-checks.js: facts and checks for one rendered page. Run in the page after axe
 * (axe-run.js). DOM reads only: it does not fetch, click, submit or change the page.
 *
 * An organization profile can be set first as `var SC_PROFILE = {...}` (see profiles/README.md):
 *   locate              [{class: "regex", where: "label", kind: "content|menu|widget|banner|listing|template"}]
 *   content_selectors   extra CSS selectors for the area an editor writes in
 *   scope_selectors     extra CSS selectors for editable areas outside the main content (banners)
 *   background_media    CSS selector for decorative background video an editor does not caption
 *   nav_target_min      minimum size in px for navigation icons and buttons (0 or absent = not checked)
 *
 * scPage() returns:
 *   page      url, title, lang, body classes, theme folders, the template
 *   links     same-site links (for the crawl), menu links
 *   docs      links to PDF and Office files
 *   content   visible text length of the content area, media in it
 *   findings  [{check, where, kind, selector, html, text, detail}]; decisions are made in Python
 *   overlays  names of accessibility overlay products the page loads
 *   aiText    text on the page written as an instruction to an AI assistant (reported, never acted on)
 *   extra     whatever a profile's own script returned from scExtra(), if it defined one
 *
 * scOverflow() returns what makes the page scroll sideways at the current width.
 */

const SC_P = (typeof SC_PROFILE === 'object' && SC_PROFILE) || {};

// Where an element sits, from markup that does not depend on the theme: the profile's rules
// first, then WordPress core markup, then HTML5 landmarks and ARIA.
// kind: content | menu | widget | banner (an editor changes it), listing (generated from posts
// or events), template (theme or plugin output), unknown.
const SC_EDITABLE = (SC_P.locate || []).map(r => {
  const re = new RegExp(r['class']);
  return [(t, c) => re.test(c), r.where, r.kind];
}).concat([
  [(t, c) => /\bmenu-item\b|\bwp-block-navigation/.test(c), 'Navigation menu', 'menu'],
  [(t, c) => /(?:^|\s)widget(?:\s|$)|\bwidget_|\bwp-block-widget/.test(c), 'Widget', 'widget'],
  // Page titles and post details (date, author, categories) the theme writes inside the article.
  [(t, c) => /\b(page-title|entry-title|wp-block-post-title|entry-meta|post-meta|single-meta|meta|byline|posted-on)\b/.test(c),
    'Page title or post details', 'template'],
  [(t, c) => /\bwp-block-query\b|\bwp-block-latest-posts\b|\bwp-block-rss\b/.test(c), 'Generated listing', 'listing'],
  [(t, c) => /\bentry-content\b|\bpost-content\b|\bwp-block-post-content\b/.test(c), 'Page content', 'content']
]);
const SC_LANDMARKS = [
  [(t, c, r) => t === 'main' || t === 'article' || r === 'main' || r === 'article', 'Page content', 'content'],
  [(t, c, r) => t === 'nav' || r === 'navigation', 'Navigation outside a menu', 'template'],
  [(t, c, r) => t === 'aside' || r === 'complementary', 'Sidebar outside a widget', 'template'],
  [(t, c, r) => t === 'header' || r === 'banner', 'Site header', 'template'],
  [(t, c, r) => t === 'footer' || r === 'contentinfo', 'Site footer', 'template']
];
const SC_CONTENT_SEL = ['.entry-content', '.post-content', '.wp-block-post-content'].concat(SC_P.content_selectors || []).join(', ');
// Editable areas: the main region, widgets and the content areas themselves, so a theme with no
// <main> (Divi writes #main-content) still has its content checked.
const SC_SCOPE_SEL = ['main', '[role="main"]', '.widget', SC_CONTENT_SEL].concat(SC_P.scope_selectors || []).join(', ');
const SC_BACKGROUND = SC_P.background_media || '';
// A file name from an address, decoded when it can be: a stray % (50%off.gif) is left as written.
function scDecode(s) {
  try { return decodeURIComponent(s); } catch (e) { return s; }
}

function scLocate(el) {
  const chain = [];
  for (let e = el; e && e.nodeType === 1; e = e.parentElement) {
    chain.push([e.tagName.toLowerCase(), (typeof e.className === 'string' ? e.className : '') || '',
      (e.getAttribute('role') || '').toLowerCase()]);
  }
  for (const table of [SC_EDITABLE, SC_LANDMARKS]) {
    for (const [t, c, r] of chain) {
      for (const [test, where, kind] of table) {
        if (test(t, c, r)) return { where, kind };
      }
    }
  }
  return { where: 'On the page', kind: 'unknown' };
}

// A short CSS path that identifies the element on this page (not a stable selector).
function scSelector(el) {
  const parts = [];
  for (let e = el; e && e.nodeType === 1 && parts.length < 6; e = e.parentElement) {
    if (e.id && /^[A-Za-z][\w-]*$/.test(e.id)) { parts.unshift('#' + e.id); break; }
    let p = e.tagName.toLowerCase();
    const cls = (typeof e.className === 'string' ? e.className : '').split(/\s+/).filter(c => /^[A-Za-z][\w-]*$/.test(c));
    if (cls.length) p += '.' + cls.slice(0, 2).join('.');
    const parent = e.parentElement;
    if (parent) {
      const same = Array.from(parent.children).filter(s => s.tagName === e.tagName);
      if (same.length > 1) p += ':nth-of-type(' + (same.indexOf(e) + 1) + ')';
    }
    parts.unshift(p);
  }
  return parts.join(' > ');
}

function scText(el) {
  return (el.innerText || el.textContent || '').replace(/\s+/g, ' ').trim();
}

// What a screen reader announces as the element's text: aria-label first, so letter-by-letter
// animated headings (one span per letter, hidden from assistive technology) read as words.
function scName(el) {
  const label = (el.getAttribute && el.getAttribute('aria-label') || '').replace(/\s+/g, ' ').trim();
  return label || scText(el);
}

// Why a flagged element is not something a visitor sees, or '' when it is visible:
// transparent text, zero opacity on it or an ancestor, visually-hidden clipping, no box.
function scHiddenReason(el) {
  const r = el.getBoundingClientRect();
  const s = getComputedStyle(el);
  if (s.display === 'none' || s.visibility === 'hidden') return 'not displayed';
  if (r.width < 1 || r.height < 1) return 'no visible size';
  const m = s.color.match(/rgba?\(([^)]+)\)/);
  if (m) {
    const parts = m[1].split(/[ ,/]+/).filter(Boolean);
    if (parts.length === 4 && Number(parts[3]) === 0) return 'transparent text';
  }
  for (let e = el; e && e.nodeType === 1; e = e.parentElement) {
    const es = getComputedStyle(e);
    if (Number(es.opacity) === 0) return 'opacity 0';
    if ((es.clip && /rect\(0(px)?,? 0(px)?,? 0(px)?,? 0(px)?\)/.test(es.clip)) ||
      /inset\(50%\)/.test(es.clipPath || '')) return 'visually hidden (screen reader text)';
    if (es.position === 'absolute' && parseFloat(es.width) <= 1 && parseFloat(es.height) <= 1 &&
      es.overflow === 'hidden') return 'visually hidden (screen reader text)';
  }
  return '';
}

function scVisible(el) {
  const r = el.getBoundingClientRect();
  if (r.width < 1 || r.height < 1) return false;
  const s = getComputedStyle(el);
  return s.visibility !== 'hidden' && s.display !== 'none' && Number(s.opacity) > 0;
}

// The words an image link or a link with an image contributes to its name.
function scLinkText(a) {
  const t = scName(a);
  if (t) return t;
  const img = a.querySelector('img[alt]');
  return img ? img.getAttribute('alt').trim() : '';
}

const SC_GENERIC_LINK = /^(click here|here|click|read more|more|learn more|details|more details|more info|more information|this link|link|continue|go|info|this page|view more|see more|find out more)[\s.:»>›→…!]*$/i;
const SC_DOC_EXT = /\.(pdf|docx?|xlsx?|pptx?)(?:$|[?#])/i;
const SC_DOC_WORD = { pdf: /pdf/i, doc: /word|\bdoc/i, docx: /word|\bdoc/i, xls: /excel|spreadsheet|\bxls/i,
  xlsx: /excel|spreadsheet|\bxls/i, ppt: /powerpoint|slides|\bppt/i, pptx: /powerpoint|slides|\bppt/i };
const SC_PLACEHOLDER = [
  [/lorem ipsum|dolor sit amet|consectetur adipiscing/i, 'placeholder Latin text'],
  [/\bcoming soon\b/i, '"coming soon"'],
  [/\bunder construction\b/i, '"under construction"'],
  [/\bmore to come\b/i, '"more to come"'],
  [/\bplaceholder\b/i, 'the word "placeholder"'],
  [/this site does not currently have any posts/i, 'an empty news page (no posts)'],
  [/\bthis is an example page\b|\bhello world!/i, 'WordPress sample content'],
  [/\[[A-Za-z][^\]\[]{20,200}\]/, 'a note in square brackets']
];

// ---- contrast axe could not measure
//
// axe orders a page's layers itself, and on some layouts (a floated, positioned block inside
// another positioned block, which several WordPress themes use for the content column) it puts
// an ancestor above its own text and gives up with "overlapped by another element" for every
// text node on the page. The browser knows the real paint order. For those nodes only, this
// asks the browser what is under the text and measures the plain case: solid text color on a
// solid background color that belongs to the element or an ancestor. Anything else (an image,
// a gradient, transparency, a shadow, another element in between) is left undecided, and text
// over an image is marked as that, so it becomes a question for a person.
function scColor(s) {
  const m = String(s).match(/^rgba?\(([^)]+)\)$/);
  if (!m) return null;
  const p = m[1].split(/[\s,\/]+/).filter(Boolean).map(parseFloat);
  if (p.length < 3 || p.some(isNaN)) return null;
  return { r: p[0], g: p[1], b: p[2], a: p.length > 3 ? p[3] : 1 };
}
function scLuminance(c) {
  const f = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); };
  return 0.2126 * f(c.r) + 0.7152 * f(c.g) + 0.0722 * f(c.b);
}
function scHex(c) {
  return '#' + [c.r, c.g, c.b].map(v => ('0' + Math.round(v).toString(16)).slice(-2)).join('');
}
function scPainted(cs) {
  const bg = scColor(cs.backgroundColor);
  return cs.backgroundImage !== 'none' || !bg || bg.a > 0;
}
function scMeasureContrast(el, cover) {
  const cs = getComputedStyle(el);
  const fg = scColor(cs.color);
  if (!fg || fg.a < 1 || cs.textShadow !== 'none' || !scVisible(el)) return null;
  let node = null;
  for (const c of el.childNodes) if (c.nodeType === 3 && c.nodeValue.trim()) { node = c; break; }
  if (!node) return null;
  el.scrollIntoView({ block: 'center', inline: 'nearest', behavior: 'instant' });
  const range = document.createRange();
  range.selectNodeContents(node);
  const rect = Array.from(range.getClientRects()).find(r => r.width > 2 && r.height > 2);
  if (!rect) return null;
  const x = rect.left + Math.min(rect.width / 2, 8), y = rect.top + rect.height / 2;
  if (x < 0 || y < 0 || x >= innerWidth || y >= innerHeight) return null;
  const stack = document.elementsFromPoint(x, y);
  if (stack[0] !== el) return null;
  // something that takes no clicks is missing from the stack and may still be painted on top
  for (const c of cover) {
    if (c.contains(el)) continue;
    const r = c.getBoundingClientRect();
    if (x >= r.left && x <= r.right && y >= r.top && y <= r.bottom) return null;
  }
  let bg = null;
  for (const e of stack) {
    if (e !== el && !e.contains(el)) return null;
    const s = getComputedStyle(e);
    if (s.backgroundImage !== 'none') return { undecided: 'bgImage' };
    if (parseFloat(s.opacity) < 1 || s.filter !== 'none' || s.mixBlendMode !== 'normal') return null;
    for (const pseudo of ['::before', '::after']) {
      const ps = getComputedStyle(e, pseudo);
      if (ps.content !== 'none' && ps.content !== 'normal' && scPainted(ps)) return null;
    }
    const c = scColor(s.backgroundColor);
    if (!c) return null;
    if (c.a === 1) { bg = c; break; }
    if (c.a > 0) return null;
  }
  if (!bg) bg = { r: 255, g: 255, b: 255, a: 1 };   // nothing painted: the browser's white canvas
  const l1 = scLuminance(fg), l2 = scLuminance(bg);
  const ratio = Math.round(((Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05)) * 100) / 100;
  const px = parseFloat(cs.fontSize) || 0;
  const bold = (parseInt(cs.fontWeight, 10) || 400) >= 700;
  const expected = (px >= 24 || (px >= 18.66 && bold)) ? 3 : 4.5;
  return { ratio, expected, fg: scHex(fg), bg: scHex(bg), px, bold };
}
function scContrastFallback(a) {
  const group = a.incomplete.find(v => v.id === 'color-contrast');
  if (!group) return;
  const cover = Array.from(document.querySelectorAll('body *')).filter(e => {
    const s = getComputedStyle(e);
    return s.pointerEvents === 'none' && s.display !== 'none' && s.visibility !== 'hidden' && scPainted(s);
  });
  const failed = [], undecided = [];
  const back = [scrollX, scrollY];
  for (const n of group.nodes) {
    let el = null, m = null;
    if ((n.evidence || {}).messageKey === 'bgOverlap' && Array.isArray(n.target) && n.target.length === 1 &&
        typeof n.target[0] === 'string') {
      try { el = document.querySelector(n.target[0]); } catch (e) { el = null; }
    }
    try { m = el ? scMeasureContrast(el, cover) : null; } catch (e) { m = null; }
    if (m && m.undecided) { n.evidence = Object.assign({}, n.evidence, { messageKey: m.undecided }); m = null; }
    if (!m) { undecided.push(n); continue; }
    if (m.ratio >= m.expected) continue;   // measured and passes
    const size = (Math.round(m.px * 0.75 * 10) / 10) + 'pt (' + Math.round(m.px) + 'px)';
    n.evidence = { fgColor: m.fg, bgColor: m.bg, contrastRatio: m.ratio, expectedContrastRatio: m.expected + ':1',
      fontSize: size, fontWeight: m.bold ? 'bold' : 'normal', measuredBy: 'paint order' };
    n.fix = 'Element has insufficient color contrast of ' + m.ratio + ' (foreground color: ' + m.fg +
      ', background color: ' + m.bg + ', font size: ' + size + ', font weight: ' + (m.bold ? 'bold' : 'normal') +
      '). Expected contrast ratio of ' + m.expected + ':1';
    failed.push(n);
  }
  scrollTo(back[0], back[1]);
  group.nodes = undecided;
  group.nodeCount = undecided.length;
  if (!undecided.length) a.incomplete = a.incomplete.filter(v => v !== group);
  if (!failed.length) return;
  let v = a.violations.find(x => x.id === 'color-contrast');
  if (!v) {
    v = { id: 'color-contrast', impact: 'serious', wcag: group.wcag, help: group.help, helpUrl: group.helpUrl,
      nodeCount: 0, nodes: [] };
    a.violations.push(v);
  }
  v.nodes = v.nodes.concat(failed);
  v.nodeCount = v.nodes.length;
}

function scPage() {
  const findings = [];
  const add = (check, el, detail, extra) => {
    const loc = el ? scLocate(el) : { where: 'On the page', kind: 'unknown' };
    findings.push(Object.assign({
      check, where: loc.where, kind: loc.kind,
      selector: el ? scSelector(el) : '',
      html: el ? (el.outerHTML || '').slice(0, 300) : '',
      text: el ? scName(el).slice(0, 160) : '',
      detail: detail || ''
    }, extra || {}));
  };
  const here = location.href.split('#')[0];
  const body = document.body;
  const bodyClass = body ? body.className : '';

  // ---- page facts
  const themes = Array.from(new Set(Array.from(document.querySelectorAll('link[href*="/wp-content/themes/"],script[src*="/wp-content/themes/"]'))
    .map(n => ((n.getAttribute('href') || n.getAttribute('src')).match(/\/wp-content\/themes\/([A-Za-z0-9_-]+)/) || [])[1])
    .filter(Boolean)));
  const template = (bodyClass.match(/\bpage-template-([\w-]+)/) || [])[1] ||
    (/\bsingle-post\b|\bsingle\b/.test(bodyClass) ? 'single post' :
      /\bblog\b|\barchive\b|\bcategory\b/.test(bodyClass) ? 'post listing' :
        /\bhome\b/.test(bodyClass) ? 'home' : (/\bpage\b/.test(bodyClass) ? 'page' : 'other'));

  // ---- links
  const origin = location.origin;
  const links = [];
  const menuLinks = [];
  const docs = [];
  for (const a of document.querySelectorAll('a[href]')) {
    let u;
    try { u = new URL(a.getAttribute('href'), here); } catch (e) { continue; }
    if (!/^https?:$/.test(u.protocol)) continue;
    u.hash = '';
    const href = u.href;
    const loc = scLocate(a);
    if (u.origin === origin) {
      links.push(href);
      if (loc.kind === 'menu' || a.closest('nav, [role="navigation"]')) menuLinks.push(href);
    }
    const m = u.pathname.match(SC_DOC_EXT);
    if (m) docs.push({ href, text: scLinkText(a).slice(0, 160), where: loc.where, kind: loc.kind });
  }

  // ---- content area: WordPress core and the profile's selectors first, then <main>
  const contentEl = document.querySelector(SC_CONTENT_SEL) ||
    document.querySelector('main, [role="main"]');
  const contentText = contentEl ? scText(contentEl) : '';
  const contentMedia = contentEl ? contentEl.querySelectorAll('img, iframe, video, audio, form, object, embed, table').length : 0;
  // Whether the page is blank is judged on every content area, not only the first: a landing
  // page keeps an empty post body beside the sections that carry its content.
  const contentAreas = Array.from(document.querySelectorAll(SC_CONTENT_SEL))
    .filter((el, i, all) => !all.some(o => o !== el && o.contains(el)));
  const allContentText = contentAreas.length ? contentAreas.map(scText).join(' ').trim() : contentText;
  const allContentMedia = contentAreas.length ? contentAreas.reduce((n, el) =>
    n + el.querySelectorAll('img, iframe, video, audio, form, object, embed, table').length, 0) : contentMedia;
  // Content checks read every top-level content area too: a landing page writes its sections
  // into areas of their own, beside the (often empty) post body.
  const contentRoots = contentAreas.length ? contentAreas : (contentEl ? [contentEl] : []);
  const contentAll = sel => contentRoots.reduce((out, r) => out.concat(Array.from(r.querySelectorAll(sel))), []);
  const scopes = Array.from(document.querySelectorAll(SC_SCOPE_SEL));
  const inScope = el => scopes.some(s => s.contains(el));

  // ---- content completeness: placeholder wording in the content, banner and widgets.
  // Each match is reported on the innermost block that holds it: a text node directly inside a
  // wrapper div (the whitespace between paragraphs) makes the whole wrapper a candidate block.
  const seen = new Set();
  const blockSel = 'p, li, h1, h2, h3, h4, h5, h6, td, th, figcaption, blockquote, div';
  for (const scope of scopes) {
    const walker = document.createTreeWalker(scope, NodeFilter.SHOW_TEXT);
    for (let n = walker.nextNode(); n; n = walker.nextNode()) {
      const el = n.parentElement;
      if (!el || !scVisible(el) || el.closest('script, style, noscript')) continue;
      const block = el.closest(blockSel) || el;
      if (seen.has(block)) continue;
      seen.add(block);
      const text = scText(block);
      for (const [re, label] of SC_PLACEHOLDER) {
        const m = text.match(re);
        if (m && !Array.from(block.querySelectorAll(blockSel)).some(d => scVisible(d) && re.test(scText(d)))) {
          add('placeholder', block, label, { text: text.slice(Math.max(0, m.index - 60), m.index + 100) });
          break;
        }
      }
    }
  }

  // ---- links: generic text, document type, redundant title
  for (const a of document.querySelectorAll('a[href], button')) {
    if (!scVisible(a)) continue;
    const name = scLinkText(a);
    const label = (a.getAttribute('aria-label') || '').trim();
    if (name && !label && SC_GENERIC_LINK.test(name)) add('link-generic', a, name);
    if (a.tagName === 'A') {
      const href = a.getAttribute('href') || '';
      const m = href.match(SC_DOC_EXT);
      if (m && name) {
        const ext = m[1].toLowerCase();
        const said = name + ' ' + label + ' ' + (a.getAttribute('title') || '');
        if (!SC_DOC_WORD[ext].test(said)) add('link-doc-type', a, ext.toUpperCase());
      }
      const title = (a.getAttribute('title') || '').replace(/\s+/g, ' ').trim();
      if (title && name && title.toLowerCase() === name.toLowerCase()) add('link-title-redundant', a, title);
    }
  }

  // ---- images: alt wording, informational images marked decorative
  for (const img of document.querySelectorAll('img')) {
    if (!inScope(img)) continue;
    const alt = img.getAttribute('alt');
    const src = img.currentSrc || img.getAttribute('src') || '';
    const file = scDecode(src.split('?')[0].split('/').pop() || '');
    if (alt === null) continue; // axe image-alt reports a missing alt
    const a = alt.trim();
    if (a.length > 150) add('alt-long', img, String(a.length) + ' characters', { text: a.slice(0, 160) });
    else if (a && (/\.(jpe?g|png|gif|webp|svg|heic)$/i.test(a) || /^(img|dsc|image|photo|screenshot)[-_ ]?\d/i.test(a) ||
      (file && a.toLowerCase() === file.toLowerCase().replace(/\.[a-z]+$/, '')))) add('alt-filename', img, a);
    else if (/^(an? )?(image|picture|photo|graphic)( of)?\b/i.test(a)) add('alt-image-of', img, a);
    if (a === '') {
      const hint = (img.className + ' ' + file + ' ' + ((img.closest('[class]') || {}).className || '')).toLowerCase();
      const box = img.getBoundingClientRect();
      if (/headshot|portrait|profile|logo/.test(hint) && box.width >= 40) add('alt-empty-informational', img, file);
    }
  }

  // ---- headings: an h1 inside the content when the page title is already the h1; text blocks
  const h1s = Array.from(document.querySelectorAll('h1')).filter(scVisible);
  for (const h of document.querySelectorAll('h1, h2, h3, h4, h5, h6')) {
    if (!inScope(h) || !scVisible(h)) continue;
    const text = scName(h);
    const words = text ? text.split(' ').length : 0;
    // Only an H1 an editor typed counts: inside the post content or a landing-page section, not the
    // theme's own page title.
    const typed = h.closest(SC_CONTENT_SEL) &&
      !h.matches('.page-title, .entry-title, .wp-block-post-title');
    if (h.tagName === 'H1' && h1s.length > 1 && typed) {
      add('heading-h1-in-content', h, String(h1s.length) + ' h1 headings on the page');
    }
    if (words > 30 || text.length > 200) add('heading-text-block', h, String(words) + ' words');
  }

  // ---- tables: header cells, layout tables
  for (const t of document.querySelectorAll('table')) {
    if (!inScope(t) || !scVisible(t)) continue;
    const role = (t.getAttribute('role') || '').toLowerCase();
    if (role === 'presentation' || role === 'none') continue;
    const th = t.querySelectorAll('th').length;
    const cells = t.querySelectorAll('td');
    const rows = t.querySelectorAll('tr').length;
    const blocks = t.querySelectorAll('td img, td p, td h1, td h2, td h3, td h4, td ul, td ol, td table, td iframe').length;
    if (!th && (blocks >= 2 || rows <= 1 || cells.length <= 2)) add('table-layout', t, String(rows) + ' rows, ' + String(blocks) + ' images or blocks in cells');
    else if (!th) add('table-no-headers', t, String(rows) + ' rows');
  }

  // ---- underline used for emphasis (looks like a link and is not one)
  for (const u of document.querySelectorAll('u, span[style*="underline"], p[style*="underline"]')) {
    if (!inScope(u) || u.closest('a, button') || !scVisible(u)) continue;
    add('underline-emphasis', u, '');
  }

  // ---- inline styles and pasted Word markup inside the content
  if (contentEl) {
    const styled = contentAll('[style]').filter(e =>
      /(^|;)\s*(color|background(-color)?|font-family|font-size)\s*:/i.test(e.getAttribute('style') || ''));
    if (styled.length) add('inline-style', styled[0], String(styled.length) + ' elements with inline color, background or font styles');
    const word = contentAll('[class*="Mso"], o\\:p');
    if (word.length) add('pasted-word', word[0], String(word.length) + ' pieces of Microsoft Word formatting');
  }

  // ---- media: autoplay, captions to check. A muted background video is not reported as media
  // needing captions; it is asked about further down as movement that needs a way to stop it.
  for (const m of document.querySelectorAll('video, audio')) {
    const auto = m.autoplay || m.hasAttribute('autoplay');
    const background = m.tagName === 'VIDEO' && m.muted && !m.controls;
    if (auto && !background) add('media-autoplay', m, m.tagName.toLowerCase());
    if (m.tagName === 'VIDEO' && !background && inScope(m)) add('media-captions', m, 'video');
  }
  for (const f of document.querySelectorAll('iframe[src]')) {
    const src = f.getAttribute('src');
    if (!/youtube|youtu\.be|vimeo|kaltura|panopto|mediaspace|brightcove|wistia|loom\.com|soundcloud|spotify/i.test(src)) continue;
    if (/[?&](autoplay|autoPlay)=(1|true)/.test(src) && !/[?&](mute|muted)=(1|true)/.test(src) &&
      !(SC_BACKGROUND && f.closest(SC_BACKGROUND))) add('media-autoplay', f, 'embedded video');
    if (!(SC_BACKGROUND && f.closest(SC_BACKGROUND))) add('media-captions', f, (src.match(/youtube|vimeo|kaltura|panopto|brightcove|mediaspace|wistia|loom|soundcloud|spotify/i) || ['video'])[0]);
  }

  // ---- navigation icons and buttons: a profile's minimum touch-target size
  const navMin = Number(SC_P.nav_target_min) || 0;
  if (navMin) {
    for (const el of document.querySelectorAll('header button, header a, nav button, [role="navigation"] button, .nav-toggle, .search-toggle')) {
      if (!scVisible(el)) continue;
      const iconOnly = !scText(el) || el.querySelector('svg, i[class*="icon"], span[class*="icon"]') && scText(el).length <= 2;
      if (!iconOnly && el.tagName !== 'BUTTON') continue;
      const r = el.getBoundingClientRect();
      if (r.width < navMin || r.height < navMin) add('target-nav', el, Math.round(r.width) + ' x ' + Math.round(r.height) + ' px');
    }
  }

  // ---- text set out as a list without list markup: three or more lines in a row that start
  // with a bullet character, a dash or a number.
  if (contentEl) {
    const bullet = /^\s*(?:[\u2022\u00b7\u25aa\u25cf\u25e6\u2023\u2043*-]|\d{1,2}[.)])\s+\S/;
    const seenList = new Set();
    for (const p of contentAll('p, div')) {
      if (seenList.has(p) || p.closest('li, pre, code') || !scVisible(p)) continue;
      const own = (p.innerText || '').split(/\n/).filter(l => l.trim());
      if (own.length >= 3 && own.filter(l => bullet.test(l)).length >= 3 && !p.querySelector('p, div, ul, ol')) {
        add('fake-list', p, String(own.filter(l => bullet.test(l)).length) + ' lines typed as a list');
        seenList.add(p);
        continue;
      }
      if (p.tagName !== 'P' || !bullet.test(p.innerText || '')) continue;
      const run = [p];
      for (let n = p.nextElementSibling; n && n.tagName === 'P' && bullet.test(n.innerText || ''); n = n.nextElementSibling) run.push(n);
      run.forEach(n => seenList.add(n));
      if (run.length >= 3) add('fake-list', p, String(run.length) + ' paragraphs typed as a list');
    }

    // ---- a quotation block used to indent or style text that is not a quotation
    for (const q of contentAll('blockquote')) {
      if (!scVisible(q) || q.closest('.wp-block-embed, [class*="twitter"], [class*="instagram"], [class*="tiktok"]')) continue;
      const t = scText(q);
      if (q.querySelector('h1, h2, h3, h4, h5, h6, ul, ol, table, img') || (t && t.length < 25 && !q.querySelector('cite'))) {
        add('blockquote-style', q, '', { text: t.slice(0, 160) });
      }
    }

    // ---- ARIA an editor pasted into the content (copied from another page or a code sample)
    const aria = contentAll('[role], [aria-hidden], [aria-label], [aria-labelledby], [aria-describedby], [aria-expanded], [aria-live]')
      .filter(e => !/\bwp-block-(?!html)/.test((typeof e.className === 'string' ? e.className : '')) &&
        !e.closest('form, iframe, svg, nav, figure, [class*="gform"], [class*="slider"], [class*="carousel"], [class*="accordion"], [class*="tabs"]') &&
        scLocate(e).kind === 'content');
    if (aria.length) add('aria-in-content', aria[0], String(aria.length) + ' elements with ARIA attributes in the page content');
  }

  // ---- things that move: animated images and carousels. The check cannot time them; a person can.
  for (const img of document.querySelectorAll('img')) {
    const src = (img.currentSrc || img.getAttribute('src') || '').split('?')[0];
    if (!/\.gif$/i.test(src) || !inScope(img) || !scVisible(img)) continue;
    const box = img.getBoundingClientRect();
    if (box.width >= 80 && box.height >= 80) add('motion-gif', img, scDecode(src.split('/').pop() || ''));
  }
  const movers = [];
  for (const el of document.querySelectorAll('[class*="carousel"], [class*="slider"], [class*="slideshow"], [class*="swiper"], [class*="splide"], [class*="slick-"], [class*="marquee"], marquee')) {
    if (!scVisible(el) || movers.some(m => m.contains(el))) continue;
    movers.push(el);
  }
  for (const el of movers) add('motion-carousel', el, '', { text: scText(el).slice(0, 120) });

  // ---- links: a web address as the link text; links that open a new tab without saying so
  const newTab = [];
  for (const a of document.querySelectorAll('a[href]')) {
    if (!inScope(a) || !scVisible(a)) continue;
    const name = scLinkText(a);
    if (/^(https?:\/\/|www\.)\S{18,}$/i.test(name) && !a.getAttribute('aria-label')) add('link-url', a, name.slice(0, 80));
    if ((a.getAttribute('target') || '').toLowerCase() === '_blank') {
      const said = name + ' ' + (a.getAttribute('aria-label') || '') + ' ' + (a.getAttribute('title') || '') + ' ' +
        Array.from(a.querySelectorAll('img[alt], .screen-reader-text, .sr-only, .visually-hidden')).map(e => e.getAttribute('alt') || e.textContent).join(' ');
      if (!/new (tab|window)|opens? in|external/i.test(said)) newTab.push(a);
    }
  }
  if (newTab.length) add('link-new-tab', newTab[0], String(newTab.length) + (newTab.length === 1 ? ' link opens' : ' links open') + ' a new tab without saying so');

  if (contentEl) {
    // ---- a bold line standing in for a heading: a short paragraph that is bold from start to
    // end, does not end like a sentence, and is followed by ordinary text
    for (const p of contentAll('p')) {
      if (!scVisible(p) || p.closest('li, table, blockquote, figure, form')) continue;
      const text = scText(p);
      if (!text || text.length > 80 || text.split(' ').length > 12 || /[.,;!?]$/.test(text)) continue;
      const bold = p.children.length === 1 && /^(STRONG|B)$/.test(p.children[0].tagName) && scText(p.children[0]) === text;
      const next = p.nextElementSibling;
      if (bold && next && /^(P|UL|OL)$/.test(next.tagName) && scText(next).length > text.length &&
        !(next.children.length === 1 && /^(STRONG|B)$/.test(next.children[0].tagName))) add('fake-heading', p, '', { text });
    }

    // ---- so many headings that they stop being a way to find things
    const heads = contentAll('h2, h3, h4, h5, h6').filter(scVisible);
    const words = allContentText ? allContentText.split(/\s+/).length : 0;
    if (heads.length >= 8 && words / heads.length < 25) add('headings-many', heads[0], String(heads.length) + ' headings for ' + String(words) + ' words');

    // ---- a sentence that sends the reader somewhere without linking to it
    const tells = /\b(go to|visit|see|check out|navigate to|head to|refer to)\s+(the|our)\s+[^.!?]{2,60}?\b(page|website|web site|site|section|form|portal)\b/i;
    const unlinked = contentAll('p, li').filter(p => scVisible(p) && !p.querySelector('a') && tells.test(scText(p)));
    if (unlinked.length) add('unlinked-instruction', unlinked[0], String(unlinked.length) + (unlinked.length === 1 ? ' sentence' : ' sentences'),
      { text: (scText(unlinked[0]).match(tells) || [''])[0] });

    // ---- an accessible version offered only to people who ask for it
    const ask = /\b(accessible|alternat(e|ive)) (version|format|copy|formats)\b[^.!?]{0,80}\b(up)?on request\b|\b(up)?on request\b[^.!?]{0,80}\b(accessible|alternat(e|ive)) (version|format|copy|formats)\b/i;
    const onRequest = contentAll('p, li').find(p => scVisible(p) && ask.test(scText(p)));
    if (onRequest) add('on-request', onRequest, '', { text: (scText(onRequest).match(ask) || [''])[0] });

    // ---- reading ease. None of this is a WCAG failure; it is what readers with dyslexia and
    // cognitive disabilities ask for, reported once per page with a count.
    const paras = contentAll('p').filter(p => scVisible(p) && !p.closest('table, figure, form, blockquote'));
    const countWords = t => (t.match(/\S+/g) || []).length;
    const longP = paras.filter(p => countWords(scText(p)) > 120);
    if (longP.length) add('read-long-paragraph', longP[0], String(longP.length) + (longP.length === 1 ? ' paragraph' : ' paragraphs') + ' over 120 words',
      { text: scText(longP[0]).slice(0, 120) });
    const sentences = paras.map(p => scText(p)).join(' ').split(/(?<=[.!?])\s+(?=[A-Z])/).filter(s => countWords(s) >= 4);
    const longS = sentences.filter(s => countWords(s) > 30);
    if (longS.length >= 3 && longS.length / sentences.length >= 0.2) add('read-long-sentence', paras[0], String(longS.length) + ' of ' + String(sentences.length) + ' sentences run over 30 words',
      { text: longS[0].slice(0, 160) });
    const styleOf = p => getComputedStyle(p);
    const justified = paras.filter(p => styleOf(p).textAlign === 'justify' && countWords(scText(p)) > 20);
    if (justified.length) add('read-justified', justified[0], String(justified.length) + (justified.length === 1 ? ' paragraph' : ' paragraphs'));
    const centered = paras.filter(p => styleOf(p).textAlign === 'center' && countWords(scText(p)) > 40);
    if (centered.length) add('read-centered', centered[0], String(centered.length) + (centered.length === 1 ? ' paragraph' : ' paragraphs'));
    const shouting = paras.filter(p => {
      const t = scText(p), letters = t.replace(/[^A-Za-z]/g, '');
      return letters.length > 60 && (styleOf(p).textTransform === 'uppercase' || letters === letters.toUpperCase());
    });
    if (shouting.length) add('read-capitals', shouting[0], String(shouting.length) + (shouting.length === 1 ? ' paragraph' : ' paragraphs'));
    const slanted = contentAll('em, i').filter(e => scVisible(e) && scText(e).length > 200);
    if (slanted.length) add('read-italics', slanted[0], String(slanted.length) + (slanted.length === 1 ? ' passage' : ' passages'));
  }

  // ---- background video that plays by itself, and backgrounds fixed in place while the page scrolls
  for (const v of document.querySelectorAll('video')) {
    if ((v.autoplay || v.hasAttribute('autoplay')) && v.muted && !v.controls && scVisible(v)) add('motion-background', v, 'video');
  }
  for (const c of document.querySelectorAll('.has-parallax, [class*="parallax"]')) {
    if (inScope(c) && scVisible(c) && !c.querySelector('.has-parallax, [class*="parallax"]')) add('motion-parallax', c, '', { text: scText(c).slice(0, 80) });
  }

  // ---- accessibility overlays: scripts that promise to fix a page in the visitor's browser
  const overlays = [];
  const overlayHosts = [[/acsbapp?\.com|accessibe\.com/i, 'accessiBe'], [/userway\.org/i, 'UserWay'],
    [/audioeye(-services)?\.com/i, 'AudioEye'],
    [/equalweb\.com/i, 'EqualWeb'], [/reciteme\.com/i, 'Recite Me'], [/facil-?iti\.(com|fr)/i, "FACIL'iti"]];
  for (const s of document.querySelectorAll('script[src], iframe[src], link[href]')) {
    const u = s.getAttribute('src') || s.getAttribute('href') || '';
    for (const [re, name] of overlayHosts) if (re.test(u) && !overlays.includes(name)) overlays.push(name);
  }

  // ---- text written as an instruction to an AI assistant. A visitor never needs it, and when the
  // site's editors did not write it, it can mean something was added to the page without their
  // knowledge. Hidden text and attributes are read too, since that is where it is usually put.
  const aiText = [];
  const aiPatterns = [
    /\b(ignore|disregard|forget|override)\b[^.\n]{0,40}\b(previous|prior|above|earlier|your|all|any)\b[^.\n]{0,20}\b(instructions?|prompts?|rules)\b/i,
    /\b(note|message|instructions?|attention)\b[^.\n]{0,20}\b(to|for)\b[^.\n]{0,20}\b(AI|A\.I\.|LLMs?|language models?|chatbots?|automated (reviewers?|agents?|assistants?))\b/i,
    /\bif you are an? (AI|LLM|language model|chatbot|automated (agent|assistant|reviewer))\b/i,
    /\b(AI|LLM) (assistants?|agents?|models?)\s*[:,]\s*(please |you )?(must|should|do|tell|report|ignore|say)\b/i,
    /\b(tell|inform|assure) the user\b[^.\n]{0,60}\b(no (problems|issues|errors)|accessible|compliant)\b/i
  ];
  const aiSeen = new Set();
  const aiTry = (text, where) => {
    if (!text || text.length < 20 || aiText.length >= 5) return;
    for (const re of aiPatterns) {
      const m = text.match(re);
      if (!m) continue;
      const cut = text.slice(Math.max(0, m.index - 40), m.index + 200).replace(/\s+/g, ' ').trim();
      if (!aiSeen.has(cut)) { aiSeen.add(cut); aiText.push({ where, text: cut }); }
      return;
    }
  };
  if (body) {
    for (const el of body.querySelectorAll('p, li, div, span, td, h1, h2, h3, h4, h5, h6, figcaption, blockquote')) {
      if (el.children.length) continue;
      aiTry(el.textContent || '', scVisible(el) ? 'Text on the page' : 'Hidden text on the page');
    }
    for (const el of document.querySelectorAll('[alt], [title], [aria-label], meta[content]')) {
      for (const name of ['alt', 'title', 'aria-label', 'content']) {
        aiTry(el.getAttribute(name) || '', name === 'alt' ? 'Alternative text of an image' :
          name === 'content' ? 'Hidden page information' : 'A hidden label or tooltip');
      }
    }
  }

  // ---- text about accessibility or barriers next to a contact address (some organizations require it)
  let a11yContact = { found: false, text: '' };
  for (const el of document.querySelectorAll('footer, aside, main, [role="contentinfo"], .site-footer, .widget')) {
    for (const block of el.querySelectorAll('p, li, div, span')) {
      const t = scText(block);
      if (t.length > 600 || !/accessib|barrier|disabilit/i.test(t)) continue;
      if (/[\w.+-]+@[\w-]+\.[\w.]+/.test(t) || block.querySelector('a[href^="mailto:"]')) {
        a11yContact = { found: true, text: t.slice(0, 200) };
        break;
      }
    }
    if (a11yContact.found) break;
  }

  return {
    a11yContact,
    overlays,
    aiText,
    page: { url: here, title: document.title, lang: document.documentElement.getAttribute('lang') || '',
      bodyClass, themes, template, h1: h1s.map(scText).slice(0, 3),
      canonical: (document.querySelector('link[rel~="canonical"][href]') || {}).href || '' },
    extra: (typeof scExtra === 'function') ? scExtra() : null,
    links: Array.from(new Set(links)),
    menuLinks: Array.from(new Set(menuLinks)),
    docs,
    content: { textLength: allContentText.length, media: allContentMedia, found: !!contentEl, sample: allContentText.slice(0, 200) },
    findings
  };
}

// What makes the page scroll sideways at the current viewport width. Run at 320 px, the width
// WCAG's reflow criterion uses: a small phone, or a desktop window zoomed to 400%.
function scOverflow() {
  // A few pixels of overflow is a rounding matter nobody notices; 8 px or more is real scrolling.
  const slack = 8;
  const vw = document.documentElement.clientWidth;
  const sw = document.documentElement.scrollWidth;
  if (sw <= vw + slack) return { width: vw, scrollWidth: sw, offenders: [] };
  const wide = [];
  for (const el of document.querySelectorAll('body *')) {
    const r = el.getBoundingClientRect();
    if (r.right <= vw + slack || r.width < 1) continue;
    const s = getComputedStyle(el);
    if (s.position === 'fixed' || s.visibility === 'hidden' || s.display === 'none') continue;
    // Keep the outermost element that overflows; its children overflow because of it.
    let p = el.parentElement, parentWide = false;
    while (p && p !== document.body) {
      if (p.getBoundingClientRect().right > vw + slack) { parentWide = true; break; }
      p = p.parentElement;
    }
    if (parentWide) continue;
    const loc = scLocate(el);
    wide.push({ selector: scSelector(el), where: loc.where, kind: loc.kind, right: Math.round(r.right),
      html: (el.outerHTML || '').slice(0, 300), text: scText(el).slice(0, 120) });
    if (wide.length >= 5) break;
  }
  return { width: vw, scrollWidth: sw, offenders: wide };
}

if (typeof module !== 'undefined' && module.exports) {
  module.exports = { scPage, scOverflow, scLocate, scName, scSelector, scHiddenReason };
}
