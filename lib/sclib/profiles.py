"""Organization profiles: an organization's own standard, wording and markup, as data.

A profile is a folder under profiles/ with a profile.json (see profiles/README.md). It can be
named (`--profile bu`), given as a path to a JSON file, or picked automatically when the site's
host name ends with one of the profile's `match` entries. Several profiles layer in order, so
a team can keep private additions in its own file and pass it after the public one.
"""

import json
import os
import urllib.parse

from . import PROFILES

LIST_KEYS = ("known_issues", "links", "match", "required_link_text", "theme_rules", "host_aliases")
PAGE_LIST_KEYS = ("locate", "content_selectors", "scope_selectors")


def available():
    out = {}
    if os.path.isdir(PROFILES):
        for name in sorted(os.listdir(PROFILES)):
            path = os.path.join(PROFILES, name, "profile.json")
            if os.path.isfile(path):
                out[name] = path
    return out


def _read(path):
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    data["_dir"] = os.path.dirname(os.path.abspath(path))
    return data


def _layer(base, top):
    out = dict(base)
    for k, v in top.items():
        if k in LIST_KEYS:
            out[k] = list(out.get(k) or []) + list(v or [])
        elif k == "checks":
            checks = {c: dict(e) for c, e in (out.get("checks") or {}).items()}
            for c, e in (v or {}).items():
                checks.setdefault(c, {}).update(e)
            out["checks"] = checks
        elif k == "page":
            page = dict(out.get("page") or {})
            for pk, pv in (v or {}).items():
                page[pk] = (list(page.get(pk) or []) + list(pv or [])) if pk in PAGE_LIST_KEYS else pv
            out["page"] = page
        elif k == "_dir":
            out.setdefault("_dirs", []).append(v)
        else:
            out[k] = v
    return out


def matching(site_url):
    """Names of bundled profiles whose `match` covers the site's host."""
    host = (urllib.parse.urlsplit(site_url).hostname or "").lower()
    out = []
    for name, path in available().items():
        for suffix in _read(path).get("match") or []:
            suffix = suffix.lower().lstrip(".")
            if host == suffix or host.endswith("." + suffix):
                out.append(name)
                break
    return out


def load(names=None, site_url=None):
    """One merged profile. `names`: a list of profile names or JSON paths; None picks by host;
    ["none"] turns profiles off. Returns {} when nothing applies."""
    if names is None:
        names = matching(site_url) if site_url else []
    names = [n for n in names if n and n != "none"]
    bundled = available()
    out = {}
    for n in names:
        path = bundled.get(n) or (n if os.path.isfile(n) else None)
        if not path:
            raise SystemExit("Profile \"%s\" was not found. Bundled profiles: %s. A path to a profile.json also works."
                             % (n, ", ".join(bundled) or "none"))
        out = _layer(out, _read(path))
    if out:
        out["_names"] = names
    return out


def page_config(profile):
    """What page-checks.js reads as SC_PROFILE."""
    return (profile or {}).get("page") or {}


def extra_js(profile):
    """A profile's own in-page script (it may define scExtra()), or ""."""
    rel = (profile or {}).get("page_script")
    if not rel:
        return ""
    for d in reversed((profile or {}).get("_dirs") or []):
        path = os.path.join(d, rel)
        if os.path.isfile(path):
            with open(path, encoding="utf-8") as fh:
                return fh.read()
    return ""
