"""Check that this computer has what the skills need, one plain line per requirement.

Each line starts with "ok", "missing" or "note" and, when something is wrong, says exactly what
to do about it. Nothing is installed or changed.
"""

import os
import sys
import tempfile
import time

from . import AXE_JS, PAGE_CHECKS_JS, VERSION, default_out
from . import chrome as browser
from . import crawl as web

MIN_PYTHON = (3, 9)


def _python():
    v = sys.version_info
    have = "%d.%d.%d" % (v[0], v[1], v[2])
    if v >= MIN_PYTHON:
        return True, "Python %s" % have
    return False, ("Python %s is too old. Install Python %d.%d or newer from https://www.python.org/downloads/ "
                   "and run this again." % (have, MIN_PYTHON[0], MIN_PYTHON[1]))


def _files():
    lost = [p for p in (AXE_JS, PAGE_CHECKS_JS) if not os.path.isfile(p)]
    if lost:
        return False, ("Part of the plugin is missing (%s). Remove the site-optimization plugin and install it again."
                       % ", ".join(os.path.basename(p) for p in lost))
    return True, "The plugin's own files are all here"


def _browser(explicit=None):
    path = browser.find_chrome(explicit)
    if not path:
        return False, None, ("No Chrome, Edge or Chromium browser was found. Install Google Chrome from "
                             "https://www.google.com/chrome/ (Microsoft Edge also works). Page checks need a "
                             "browser; the link check and the PDF check work without one.")
    return True, path, "%s found" % browser.browser_name(path)


def _browser_runs(path):
    """Start the browser with no window, load an empty page and run one line of script in it."""
    started = time.time()
    try:
        c = browser.Chrome(path)
        try:
            c.navigate("about:blank", timeout=20, settle=0)
            got = c.evaluate("1 + 1")
        finally:
            c.close()
    except Exception as e:  # any failure here is the answer; the message says what to try
        return False, ("%s is installed but did not start for the check (%s). Close every browser window and "
                       "try again. On a work computer, a security setting may stop programs from starting the "
                       "browser; your IT help desk can confirm." % (browser.browser_name(path), str(e)[:160]))
    if got != 2:
        return False, "%s started but did not answer as expected. Update the browser and try again." % (
            browser.browser_name(path))
    return True, "%s starts and runs a check (%.1f seconds)" % (browser.browser_name(path), time.time() - started)


def _folder():
    base = os.path.dirname(default_out("checkups"))
    try:
        os.makedirs(base, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=base, prefix=".write-test-", delete=True):
            pass
    except OSError as e:
        return False, ("Reports cannot be saved in %s (%s). Pass --out with a folder you can write to."
                       % (base, e.strerror or e))
    return True, "Reports will be saved in %s" % base


def _network(url):
    """Does the start page load for a visitor who is not signed in?"""
    from . import profiles
    ok, why = web.probe(url, profiles.load(site_url=url))
    if not ok and "could not be loaded" in why:
        why += (" If other websites open in your browser, this program may be blocked from the internet by a "
                "firewall or by the app it runs in.")
    return ok, why


def _robots(url):
    """robots.txt's say over the checkup: whether the start page may be read, and how long a
    requested wait makes it. These are notes, not failures: the site owner's wishes decide."""
    robots = web.Robots(url)
    lines = []
    if not robots.allowed(url) and not robots.closed:      # robots_pace explains a closed site
        lines.append((False, "robots.txt asks automated visitors to stay out. If the site is yours, add "
                             "--ignore-robots to the checkup."))
    lines.append(web.robots_pace(robots, per_page=4.0, faster=2))
    return lines


def run(url=None, chrome=None, out=sys.stdout):
    """Print one line per requirement. Returns 0 when everything needed is in place."""
    lines, need = [], True
    ok, msg = _python()
    lines.append((ok, msg))
    need = need and ok
    ok, msg = _files()
    lines.append((ok, msg))
    need = need and ok
    ok, path, msg = _browser(chrome)
    lines.append((ok, msg))
    browser_ok = ok
    if ok:
        ok, msg = _browser_runs(path)
        lines.append((ok, msg))
        browser_ok = ok
    ok, msg = _folder()
    lines.append((ok, msg))
    need = need and ok
    notes = []
    if url:
        site = web.normalize_url(url)
        ok, msg = _network(site)
        lines.append((ok, msg))
        need = need and ok
        if ok:
            notes = _robots(site)
    for ok, msg in lines:
        out.write("%-8s%s\n" % ("ok" if ok else "missing", msg))
    for ok, msg in notes:
        out.write("%-8s%s\n" % ("ok" if ok else "note", msg))
    if need and browser_ok:
        out.write("\nEverything is in place (site-optimization %s).\n" % VERSION)
        return 0
    if need:
        out.write("\nThe link check and the PDF check will work. Page checks need the browser fixed first.\n")
        return 2
    out.write("\nFix the lines marked \"missing\" and run this again.\n")
    return 1
