#!/usr/bin/env bash
# What the alt-text helper will request, and keep, when it reads a site:
#
#   - no host on a link-local, reserved or private address unless the site itself is on that
#     kind of address (the cloud metadata address 169.254.169.254 never is), checked before the
#     request and again on each redirect;
#   - no response body over a byte limit, for pages and REST answers as for images;
#   - no saved "image" that is really a web page, whatever its Content-Type says;
#   - no page whose redirect leaves the site, when reading pages for the inventory.
#
# A small site is served on 127.0.0.1. Every refused address is refused before connecting, so
# no request leaves this computer.
set -uo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$DIR/.." && pwd)"
PYTHON="${PYTHON:-python3}"

"$PYTHON" -I - "$ROOT" <<'PY'
import importlib.util, json, os, shutil, subprocess, sys, tempfile

ROOT = sys.argv[1]
sys.path.insert(0, os.path.join(ROOT, "tests"))
import alt_fixture

ALT = os.path.join(ROOT, "skills", "alt-text", "scripts", "alt.py")
bad = 0


def check(cond, msg):
    global bad
    if not cond:
        print("  FAIL " + msg)
        bad += 1


def run(*args):
    r = subprocess.run([sys.executable, "-I", ALT] + list(args), capture_output=True, text=True, timeout=240)
    return r.returncode, r.stdout + r.stderr


spec = importlib.util.spec_from_file_location("alt_cli", ALT)
cli = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cli)

# ---------------------------------------------------------------- which addresses (no network)
try:
    cli.guard_site("http://127.0.0.1:8080/dept/")
    check(cli.refusal("http://127.0.0.1:8080/dept/a.png") is None, "the site's own address is allowed")
    check(cli.refusal("http://localhost:9/a.png") is None, "another loopback host is allowed for a site on loopback")
    check("link-local" in (cli.refusal("http://169.254.169.254/latest/meta-data/") or ""), "the cloud metadata address is refused")
    check("private" in (cli.refusal("http://[fd12:3456::1]/a.png") or ""), "a private address is refused for a site on loopback")
    check(cli.refusal("ftp://127.0.0.1/a.png"), "a scheme other than http(s) is refused")
    cli.guard_site("http://93.184.215.14/")
    check("loopback" in (cli.refusal("http://127.0.0.1/a.png") or ""), "a loopback address is refused for a site on a public address")
    check("private" in (cli.refusal("http://[fd00::2]/a.png") or ""), "a private address is refused for a site on a public address")
    check(cli.refusal("http://[::ffff:169.254.169.254]/") is not None, "an IPv4-mapped IPv6 metadata address is refused")
    check(cli.refusal("http://0.0.0.0:9/") is not None, "the unspecified address is refused")
except AttributeError as e:
    check(False, "alt.py checks addresses before requesting them: %s" % e)

tmp = tempfile.mkdtemp(prefix="alt-guard-")
try:
    with alt_fixture.serve() as (base, log):
        # ------------------------------------------------------------ byte limit on pages
        getattr(cli, "guard_site", lambda url: None)(base + "/")
        cli.PACER.gap = 0
        cli.MAX_PAGE_BYTES = 500
        try:
            body, _ = cli.http_get(base + "/")
            check(False, "a page over the byte limit is refused, got %d bytes" % len(body))
        except ValueError as e:
            check("limit" in str(e) or "large" in str(e), "a page over the byte limit is refused: %s" % e)

        # ------------------------------------------------------------ fetch-images
        site = base + "/"
        recs = [{"key": "k-meta", "kind": "content", "permalink": site, "src": "http://169.254.169.254/latest/meta-data/iam.png"},
                {"key": "k-redirect", "kind": "content", "permalink": site, "src": base + "/go/meta.png"},
                {"key": "k-fake", "kind": "content", "permalink": site, "src": base + "/fake.png"},
                {"key": "k-fake-html", "kind": "content", "permalink": site, "src": base + "/fake-html.png"},
                {"key": "k-real", "kind": "content", "permalink": site, "src": base + alt_fixture.UP + "boat.png"}]
        inv = os.path.join(tmp, "inventory.json")
        json.dump({"site": site, "records": recs}, open(inv, "w", encoding="utf-8"))
        code, out = run("fetch-images", inv, "--delay", "0", "--tries", "1", "--as-placed")
        man = json.load(open(os.path.join(tmp, "images", "manifest.json"), encoding="utf-8"))
        entry = lambda k: man.get(k) or {}
        check("link-local" in entry("k-meta").get("error", ""), "the metadata address is not requested: %r" % entry("k-meta"))
        check("redirect not followed" in entry("k-redirect").get("error", ""), "a redirect to the metadata address is not followed: %r" % entry("k-redirect"))
        check("/go/meta.png" in log, "the redirecting address itself was requested (it is on the site)")
        for k in ("k-fake", "k-fake-html"):
            check("not an image" in entry(k).get("error", "") and not entry(k).get("file"), "a web page served as %s is not saved: %r" % (k, entry(k)))
        check(entry("k-real").get("file"), "a real image on the site is saved: %r / %s" % (entry("k-real"), out))
        saved = os.listdir(os.path.join(tmp, "images"))
        check(sorted(saved) == sorted(["manifest.json", entry("k-real").get("file", "?")]), "only the real image is on disk: %r" % saved)

        # ------------------------------------------------------------ read pages: a redirect off the site
        out_dir = os.path.join(tmp, "pages")
        code, out = run("inventory", base, "--source", "pages", "--urls", base + "/go/away/," + base + "/outreach/",
                        "--out", out_dir, "--delay", "0")
        doc = json.load(open(os.path.join(out_dir, "inventory.json"), encoding="utf-8"))
        pages = {r["permalink"] for r in doc["records"]}
        check(not any("localhost" in p or "/people/" in p or "/go/away/" in p for p in pages),
              "a page that redirects to another host is not read: %r" % sorted(pages))
        check(any(p.endswith("/outreach/") for p in pages), "a page on the site is read: %r" % sorted(pages))
        check(any("redirects off the site" in u for u in doc.get("unresolved_urls") or []),
              "the redirect off the site is listed: %r" % doc.get("unresolved_urls"))
finally:
    shutil.rmtree(tmp, ignore_errors=True)

if bad:
    sys.exit(1)
print("  PASS alt-text fetch guard")
PY
