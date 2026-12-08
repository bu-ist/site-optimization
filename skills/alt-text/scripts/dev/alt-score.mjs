#!/usr/bin/env node
// Optional developer extra: image accessibility scores for a list of pages, from two free,
// published checkers. The skill's own before and after check is `alt.py count`, which needs
// no Node.
//   axe-core (Deque, MPL-2.0): each image rule, how many elements pass and fail.
//   Lighthouse (Google, Apache-2.0): the page's 0-100 accessibility score and its image audits.
// Run once before the alt text is written and once after; `alt.py score-compare` puts the two
// side by side. Read-only: it loads public pages in headless Chrome and changes nothing.
//
//   node alt-score.mjs --urls-from inventory.json -o scores-before.json
//   node alt-score.mjs --urls-from scores-before.json --nocache -o scores-after.json
//
// Options:
//   --urls-from FILE   inventory JSON (records[].permalink), an earlier scores JSON, an apply
//                      result (posts[].permalink), or a text file with one URL per line
//   URL ...            pages given directly (may be combined with --urls-from)
//   -o FILE            output JSON (required)
//   --no-lighthouse    axe only (about 2 s a page instead of about 10 s)
//   --nocache          add nocache=<time> to each URL, to read past a page cache or CDN
//   --max N            score at most N pages (default 200)
//   --delay S          seconds between pages (default 1)
//   --insecure         accept self-signed certificates (local development sites only)
//   --chrome-flag F    extra Chrome flag, repeatable (e.g. --host-resolver-rules=...)
//
// Needs Node 22.19+, Google Chrome (or CHROME_PATH), and the pinned packages installed once:
//   npm install --prefix ~/.cache/alt-text-score --save-exact lighthouse@13.6.0 axe-core@4.14.0 puppeteer-core@25.16.0 chrome-launcher@1.2.2
// ALT_SCORE_DEPS points somewhere else if they were installed elsewhere.

import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { createRequire } from 'node:module';
import { pathToFileURL } from 'node:url';

const DEPS = process.env.ALT_SCORE_DEPS || path.join(os.homedir(), '.cache', 'alt-text-score');
const INSTALL = `npm install --prefix ${DEPS} --save-exact lighthouse@13.6.0 axe-core@4.14.0 puppeteer-core@25.16.0 chrome-launcher@1.2.2`;

// axe-core rules about text alternatives for images (axe-core 4.14 rule ids). Links whose only
// content is an image are counted separately, as image-link-name (from axe's link-name rule).
const AXE_RULES = ['image-alt', 'input-image-alt', 'role-img-alt', 'svg-img-alt', 'area-alt', 'object-alt', 'image-redundant-alt'];
// Lighthouse audits built on those rules. Only the first three carry weight in its score.
const LH_IMAGE_AUDITS = ['image-alt', 'input-image-alt', 'object-alt', 'image-redundant-alt', 'role-img-alt', 'svg-img-alt'];

function die(msg) { console.error(msg); process.exit(1); }

function args(argv) {
	const o = { urls: [], flags: [], lighthouse: true, nocache: false, max: 200, delay: 1, insecure: false };
	for (let i = 0; i < argv.length; i++) {
		const a = argv[i];
		const next = () => { if (i + 1 >= argv.length) die(`${a} needs a value`); return argv[++i]; };
		if (a === '-o' || a === '--out') o.out = next();
		else if (a === '--urls-from') o.from = next();
		else if (a === '--no-lighthouse') o.lighthouse = false;
		else if (a === '--nocache') o.nocache = true;
		else if (a === '--max') o.max = parseInt(next(), 10);
		else if (a === '--delay') o.delay = parseFloat(next());
		else if (a === '--insecure') o.insecure = true;
		else if (a === '--chrome-flag') o.flags.push(next());
		else if (a.startsWith('--chrome-flag=')) o.flags.push(a.slice('--chrome-flag='.length));
		else if (/^https?:\/\//i.test(a)) o.urls.push(a);
		else if (a === '-h' || a === '--help') { console.log(fs.readFileSync(new URL(import.meta.url)).toString().split('\n').filter(l => l.startsWith('//')).map(l => l.slice(3)).join('\n')); process.exit(0); }
		else die(`unknown argument: ${a}`);
	}
	if (!o.out) die('-o FILE is required');
	return o;
}

function urlsFrom(file) {
	const text = fs.readFileSync(file, 'utf8');
	let doc;
	try { doc = JSON.parse(text); } catch { return text.split(/\r?\n/).map(s => s.trim()).filter(s => /^https?:\/\//i.test(s)); }
	if (Array.isArray(doc.records)) return doc.records.filter(r => r.kind !== 'library' && r.permalink).map(r => r.permalink);
	if (Array.isArray(doc.pages)) return doc.pages.map(p => p.url);
	if (Array.isArray(doc.posts)) return doc.posts.filter(p => p.permalink).map(p => p.permalink);
	die(`${file}: no page addresses found (expected an inventory, a scores file or an apply result)`);
}

async function load(name) {
	const req = createRequire(path.join(DEPS, 'package.json'));
	let resolved;
	try { resolved = req.resolve(name); } catch { die(`${name} is not installed in ${DEPS}. Install the score tools once:\n  ${INSTALL}`); }
	return import(pathToFileURL(resolved).href);
}

function withNocache(url, stamp) {
	const u = new URL(url);
	u.searchParams.set('nocache', stamp);
	return u.href;
}

const sleep = (s) => new Promise(r => setTimeout(r, s * 1000));

// Every page load names this project, as the skill's other requests do: the browser's own user
// agent with HeadlessChrome written as Chrome, then the project token.
const PLUGIN_VERSION = (() => {
	try {
		const manifest = new URL('../../../../.claude-plugin/plugin.json', import.meta.url);
		return JSON.parse(fs.readFileSync(manifest, 'utf8')).version || 'unknown';
	} catch (e) {
		return 'unknown';
	}
})();
const AGENT_TOKEN = `site-optimization/${PLUGIN_VERSION} (+https://github.com/bu-ist/site-optimization)`;
const userAgentOf = (browserAgent) => `${browserAgent.replace('HeadlessChrome', 'Chrome')} ${AGENT_TOKEN}`;

async function axeOnPage(browser, url, axeSource) {
	const page = await browser.newPage();
	try {
		await page.setUserAgent(userAgentOf(await browser.userAgent()));
		await page.setBypassCSP(true);
		const resp = await page.goto(url, { waitUntil: 'load', timeout: 60000 });
		await page.addScriptTag({ content: axeSource });
		const r = await page.evaluate(async (rules) => {
			const known = new Set(window.axe.getRules().map(x => x.ruleId));
			const run = rules.filter(x => known.has(x));
			// link-name runs too, but only links that contain an image are counted: an image that
			// is a link's only content and has empty or missing alt leaves the link with no name.
			const runAll = known.has('link-name') ? [...run, 'link-name'] : run;
			// Asked of the element, not axe's snippet: axe cuts an element whose HTML is over 300
			// characters down to its opening tag, so a link around an image with a long srcset
			// shows no <img>. The snippet is the fallback for elements in frames or shadow roots.
			const hasImg = (n) => {
				if (n.target.length === 1 && typeof n.target[0] === 'string') {
					try {
						const el = document.querySelector(n.target[0]);
						if (el) return el.querySelector('img') !== null;
					} catch (e) { /* selector this document cannot parse: use the snippet */ }
				}
				return /<img\b/i.test(n.html);
			};
			const res = await window.axe.run(document, { runOnly: { type: 'rule', values: runAll }, resultTypes: ['violations', 'incomplete', 'passes'] });
			const rule = {};
			for (const id of run) rule[id] = { pass: 0, fail: 0, review: 0 };
			rule['image-link-name'] = { pass: 0, fail: 0, review: 0 };
			const nodesOf = (v) => (v.id === 'link-name' ? v.nodes.filter(hasImg) : v.nodes);
			const key = (v) => (v.id === 'link-name' ? 'image-link-name' : v.id);
			for (const v of res.passes) rule[key(v)].pass = nodesOf(v).length;
			for (const v of res.incomplete) rule[key(v)].review = nodesOf(v).length;
			const failing = [];
			for (const v of res.violations) {
				const nodes = nodesOf(v);
				rule[key(v)].fail = nodes.length;
				for (const n of nodes) failing.push({ rule: key(v), target: n.target.join(' '), html: n.html.slice(0, 300) });
			}
			const imgs = [...document.querySelectorAll('img')].filter(i => i.getAttribute('aria-hidden') !== 'true');
			const alt = imgs.map(i => i.getAttribute('alt'));
			return {
				axe_version: window.axe.version,
				rules: rule,
				failing,
				images: { total: imgs.length, no_alt: alt.filter(a => a === null).length, empty_alt: alt.filter(a => a !== null && a.trim() === '').length, with_text: alt.filter(a => a && a.trim() !== '').length },
				final_url: location.href,
			};
		}, AXE_RULES);
		r.status = resp ? resp.status() : null;
		return r;
	} finally {
		await page.close();
	}
}

async function lighthouseOnPage(lighthouse, port, url, agent) {
	const result = await lighthouse(url, { port, output: 'json', logLevel: 'error', onlyCategories: ['accessibility'],
		emulatedUserAgent: agent });
	const lhr = result.lhr;
	const cat = lhr.categories.accessibility;
	const audits = {};
	for (const id of LH_IMAGE_AUDITS) {
		const a = lhr.audits[id];
		if (!a) continue;
		const ref = cat.auditRefs.find(x => x.id === id);
		audits[id] = { score: a.score, mode: a.scoreDisplayMode, weight: ref ? ref.weight : 0, items: a.details && a.details.items ? a.details.items.length : 0 };
	}
	const otherFailing = cat.auditRefs
		.filter(ref => ref.weight > 0 && !LH_IMAGE_AUDITS.includes(ref.id))
		.filter(ref => lhr.audits[ref.id] && lhr.audits[ref.id].score === 0)
		.map(ref => {
			const items = (lhr.audits[ref.id].details && lhr.audits[ref.id].details.items) || [];
			const snippets = items.map(i => (i.node && i.node.snippet) || '').filter(Boolean);
			// Lighthouse's snippets are opening tags only, so an image inside a link does not show here;
			// axe's image-link-name count for the same page says how many of a link-name failure are image links.
			return { id: ref.id, weight: ref.weight, title: lhr.audits[ref.id].title, elements: snippets.length, examples: snippets.slice(0, 3).map(x => x.slice(0, 200)) };
		});
	return {
		lighthouse_version: lhr.lighthouseVersion,
		form_factor: lhr.configSettings.formFactor,
		score: cat.score === null ? null : Math.round(cat.score * 100),
		image_audits: audits,
		other_failing: otherFailing,
		runtime_error: lhr.runtimeError ? lhr.runtimeError.message : null,
		warnings: lhr.runWarnings || [],
	};
}

async function main() {
	const o = args(process.argv.slice(2));
	const [major, minor] = process.versions.node.split('.').map(Number);
	if (major < 22 || (major === 22 && minor < 19)) die(`Node 22.19 or later is needed (this is ${process.versions.node}).`);

	let urls = [...o.urls, ...(o.from ? urlsFrom(o.from) : [])];
	urls = [...new Set(urls)];
	if (!urls.length) die('no pages to score');
	if (urls.length > o.max) {
		console.error(`${urls.length} pages; scoring the first ${o.max} (raise --max to score more).`);
		urls = urls.slice(0, o.max);
	}

	const { launch } = await load('chrome-launcher');
	const puppeteer = (await load('puppeteer-core')).default;
	const lighthouse = o.lighthouse ? (await load('lighthouse')).default : null;
	const axeSource = fs.readFileSync(createRequire(path.join(DEPS, 'package.json')).resolve('axe-core/axe.min.js'), 'utf8');

	const flags = ['--headless=new', '--disable-gpu', '--no-first-run', ...o.flags];
	if (o.insecure) flags.push('--ignore-certificate-errors');
	const chrome = await launch({ chromeFlags: flags });
	const browser = await puppeteer.connect({ browserURL: `http://127.0.0.1:${chrome.port}`, defaultViewport: { width: 1350, height: 940 } });
	const chromeVersion = await browser.version();
	const stamp = String(Date.now());
	const out = { tool: 'alt-text scores 1', generated_gmt: new Date().toISOString().replace(/\.\d+Z$/, 'Z'), nocache: o.nocache, pages: [] };

	try {
		for (const [n, url] of urls.entries()) {
			const requested = o.nocache ? withNocache(url, stamp) : url;
			const rec = { url, requested };
			try {
				rec.axe = await axeOnPage(browser, requested, axeSource);
			} catch (e) {
				rec.axe_error = String(e && e.message || e).slice(0, 300);
			}
			if (lighthouse) {
				try {
					// Lighthouse warns about, and can misjudge, a redirected URL: give it where axe landed.
					rec.lighthouse = await lighthouseOnPage(lighthouse, chrome.port, rec.axe ? rec.axe.final_url : requested, userAgentOf(await browser.userAgent()));
				} catch (e) {
					rec.lighthouse_error = String(e && e.message || e).slice(0, 300);
				}
			}
			out.pages.push(rec);
			const lh = rec.lighthouse ? ` lighthouse ${rec.lighthouse.score}` : '';
			const ax = rec.axe ? ` axe image-alt fail ${rec.axe.rules['image-alt'] ? rec.axe.rules['image-alt'].fail : '?'}` : ` axe error`;
			console.error(`[${n + 1}/${urls.length}] ${url}${ax}${lh}`);
			if (n + 1 < urls.length) await sleep(o.delay);
		}
	} finally {
		await browser.disconnect();
		await chrome.kill();
	}
	const first = out.pages.find(p => p.axe) || {};
	const firstLh = out.pages.find(p => p.lighthouse) || {};
	out.versions = { axe_core: first.axe ? first.axe.axe_version : null, lighthouse: firstLh.lighthouse ? firstLh.lighthouse.lighthouse_version : null, chrome: chromeVersion };
	fs.writeFileSync(o.out + '.tmp', JSON.stringify(out, null, 1));
	fs.renameSync(o.out + '.tmp', o.out);
	const failed = out.pages.filter(p => p.axe_error || p.lighthouse_error).length;
	console.error(`scores: ${o.out} (${out.pages.length} pages${failed ? `, ${failed} with errors` : ''})`);
}

main().catch(e => die(String(e && e.stack || e)));
