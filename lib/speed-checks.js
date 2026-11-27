/**
 * speed-checks.js: what a page's loading looked like and what on it is heavy. Run after
 * page-checks.js (it uses scLocate, scSelector and scText to say where an element sits).
 * DOM reads only: it does not fetch, click or change the page.
 *
 * SC_SPEED_OBSERVE is installed before the page starts loading, so it sees the first paint,
 * every layout shift and every long task. scSpeed() is called once the page has settled.
 */

const SC_SPEED_OBSERVE = `(() => {
  if (window.__scSpeed) return;
  const S = window.__scSpeed = { lcp: null, shifts: [], blocked: 0, longTasks: 0 };
  const watch = (type, fn) => {
    try { new PerformanceObserver(l => l.getEntries().forEach(fn)).observe({ type, buffered: true }); } catch (e) {}
  };
  watch('largest-contentful-paint', e => { S.lcp = { time: e.startTime, size: e.size, url: e.url || '', el: e.element || null }; });
  watch('layout-shift', e => {
    if (!e.hadRecentInput) S.shifts.push({ t: e.startTime, v: e.value, nodes: (e.sources || []).map(s => s.node).filter(Boolean).slice(0, 2) });
  });
  watch('longtask', e => { S.blocked += Math.max(0, e.duration - 50); S.longTasks += 1; });
})()`;

// Layout shift as the Core Web Vitals define it: shifts less than a second apart form a
// window of at most five seconds, and the score is the worst window.
function scShiftScore(shifts) {
  let worst = 0, sum = 0, first = 0, last = -Infinity;
  for (const s of shifts) {
    if (s.t - last > 1000 || s.t - first > 5000) { sum = 0; first = s.t; }
    sum += s.v; last = s.t;
    if (sum > worst) worst = sum;
  }
  return worst;
}

function scSpeedPlace(el) {
  if (!el || el.nodeType !== 1) return { where: 'On the page', kind: 'unknown', selector: '', html: '' };
  const loc = scLocate(el);
  return { where: loc.where, kind: loc.kind, selector: scSelector(el), html: el.outerHTML.slice(0, 300) };
}

function scSpeed() {
  const S = window.__scSpeed || { lcp: null, shifts: [], blocked: 0, longTasks: 0 };
  const nav = performance.getEntriesByType('navigation')[0] || {};
  const paint = performance.getEntriesByType('paint').find(p => p.name === 'first-contentful-paint');
  const vh = window.innerHeight, vw = window.innerWidth;
  const round = n => Math.round(n || 0);

  let lcp = null;
  if (S.lcp) {
    const el = S.lcp.el;
    const isImg = !!el && el.tagName === 'IMG';
    lcp = Object.assign({
      time: round(S.lcp.time), url: S.lcp.url, tag: el ? el.tagName.toLowerCase() : '',
      image: isImg || (!!S.lcp.url && !isImg), background: !!S.lcp.url && !isImg,
      lazy: isImg && (el.getAttribute('loading') || '').toLowerCase() === 'lazy',
      priority: isImg ? (el.getAttribute('fetchpriority') || '') : '',
      text: el && !isImg ? scText(el).slice(0, 120) : (isImg ? (el.getAttribute('alt') || '') : '')
    }, scSpeedPlace(el));
  }

  const shifts = S.shifts.slice().sort((a, b) => b.v - a.v).slice(0, 3).map(s =>
    Object.assign({ value: Math.round(s.v * 1000) / 1000, time: round(s.t) }, scSpeedPlace(s.nodes[0])));

  const images = [];
  for (const img of document.images) {
    const r = img.getBoundingClientRect();
    if (!img.currentSrc || img.currentSrc.startsWith('data:') || r.width < 2 || r.height < 2) continue;
    const cs = getComputedStyle(img);
    images.push(Object.assign({
      src: img.currentSrc, alt: img.getAttribute('alt') || '',
      natural: [img.naturalWidth, img.naturalHeight], shown: [round(r.width), round(r.height)],
      lazy: (img.getAttribute('loading') || '').toLowerCase() === 'lazy',
      sized: (img.hasAttribute('width') && img.hasAttribute('height')) || (cs.aspectRatio && cs.aspectRatio !== 'auto'),
      first_screen: r.top < vh && r.bottom > 0 && r.left < vw,
      responsive: img.hasAttribute('srcset') || !!img.closest('picture')
    }, scSpeedPlace(img)));
  }

  const frames = Array.from(document.querySelectorAll('iframe[src]')).filter(f => /^https?:/.test(f.src)).map(f => {
    const r = f.getBoundingClientRect();
    return Object.assign({
      src: f.src, host: new URL(f.src).hostname, title: f.getAttribute('title') || '',
      lazy: (f.getAttribute('loading') || '').toLowerCase() === 'lazy', first_screen: r.top < vh && r.bottom > 0
    }, scSpeedPlace(f));
  });

  const videos = Array.from(document.querySelectorAll('video')).map(v => Object.assign({
    src: v.currentSrc || (v.querySelector('source') || {}).src || '', autoplay: v.autoplay, loop: v.loop,
    preload: v.getAttribute('preload') || '', poster: !!v.getAttribute('poster')
  }, scSpeedPlace(v)));

  const blocking = performance.getEntriesByType('resource').filter(r => r.renderBlockingStatus === 'blocking')
    .map(r => ({ url: r.name, type: r.initiatorType }));

  return {
    url: location.href, title: document.title, status: nav.responseStatus || 0,
    viewport: [vw, vh], dpr: window.devicePixelRatio || 1,
    timing: {
      first_byte: round(nav.responseStart), first_paint: round(paint && paint.startTime),
      main_content: lcp ? lcp.time : 0, loaded: round(nav.loadEventEnd),
      shift: Math.round(scShiftScore(S.shifts) * 1000) / 1000, blocked: round(S.blocked), long_tasks: S.longTasks
    },
    lcp, shifts, images, frames, videos, blocking,
    elements: document.getElementsByTagName('*').length
  };
}
