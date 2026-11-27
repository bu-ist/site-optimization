"""Run axe-core on a local HTML file in the installed browser and return its violations.

Used by the tests to hold the tool's own reports and review pages to the standard it checks
other people's pages against.
"""
import os
import pathlib
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "lib"))

from sclib import AXE_JS, chrome  # noqa: E402


def violations(path, width=1280):
    """[(rule id, impact, first target), ...] for the file at `path`; None when no browser is installed."""
    exe = chrome.find_chrome()
    if not exe:
        return None
    url = pathlib.Path(path).resolve().as_uri()
    with open(AXE_JS, encoding="utf-8") as fh:
        axe = fh.read()
    c = chrome.Chrome(exe, width=width)
    try:
        err = c.navigate(url, settle=0.3)
        if err:
            raise RuntimeError(err)
        c.evaluate(axe)
        found = c.evaluate("axe.run(document, {resultTypes: ['violations']}).then(r => r.violations.map("
                           "v => [v.id, v.impact, (v.nodes[0] && v.nodes[0].target.join(' ')) || '']))")
    finally:
        c.close()
    return [tuple(v) for v in found]


if __name__ == "__main__":
    bad = 0
    for f in sys.argv[1:]:
        v = violations(f)
        print("%s: %s" % (f, "no browser" if v is None else ("no violations" if not v else v)))
        bad += bool(v)
    sys.exit(1 if bad else 0)
