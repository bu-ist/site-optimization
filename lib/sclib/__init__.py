"""Shared code for the site-optimization skills.

Python 3.9+ standard library only. The one outside requirement is a Chromium browser the
person already has (Google Chrome, Microsoft Edge or Chromium), used headless by chrome.py.
"""

import os

VERSION = "0.1.0"
PROJECT_URL = "https://github.com/bu-ist/site-optimization"

LIB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(LIB)
AXE_JS = os.path.join(LIB, "third-party", "axe.min.js")
AXE_RUN_JS = os.path.join(LIB, "axe-run.js")
PAGE_CHECKS_JS = os.path.join(LIB, "page-checks.js")
PROFILES = os.path.join(ROOT, "profiles")
DATA = os.path.join(ROOT, "data")

# What every request and page load says about itself. A site owner who sees this in their
# logs can find out what it is.
AGENT_TOKEN = "site-optimization/%s (+%s)" % (VERSION, PROJECT_URL)


def default_out(kind):
    """~/Documents/site-optimization/<kind>, the one place reports are written unless told otherwise."""
    return os.path.join(os.path.expanduser("~"), "Documents", "site-optimization", kind)


def run_folder(kind, name):
    """A folder under default_out(kind) for one run: <name>, or <name>-2, -3 and so on when a run
    the same day already wrote there, so a second run never overwrites the first one's report."""
    base = os.path.join(default_out(kind), name)
    path, n = base, 1
    while os.path.isdir(path) and os.listdir(path):
        n += 1
        path = "%s-%d" % (base, n)
    return path
