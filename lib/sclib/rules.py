"""What the rules say: compliance dates from data/legal-dates.json, and an organization's own
standard from its profile.

Dates are printed from the data file and nowhere else, each with the document it was read
from, so an answer about a deadline can always be traced to its source.
"""

import argparse
import datetime
import json
import os
import sys

from . import DATA, VERSION
from . import profiles

DATES_FILE = os.path.join(DATA, "legal-dates.json")
STALE_DAYS = 183


def load_dates(path=DATES_FILE):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def long_date(iso):
    d = datetime.date.fromisoformat(iso)
    return "%s %d, %d" % (d.strftime("%B"), d.day, d.year)


def age_days(data, today=None):
    today = today or datetime.date.today()
    return (today - datetime.date.fromisoformat(data["checked"])).days


def dates_text(data, today=None):
    """The rules and their dates as plain text, sources included."""
    today = today or datetime.date.today()
    out = []
    for rule in data["rules"]:
        out.append(rule["name"])
        out.append("  Regulation: %s" % rule["regulation"])
        out.append("  Applies to: %s" % rule["applies_to"])
        out.append("  Standard to meet: %s" % rule["standard"])
        for d in rule["dates"]:
            when = datetime.date.fromisoformat(d["comply_by"])
            state = "already in effect" if when <= today else "%d days from today" % (when - today).days
            line = "  %s: %s (%s)" % (d["who"], long_date(d["comply_by"]), state)
            if d.get("was"):
                line += ". Before the extension it was %s." % long_date(d["was"])
            out.append(line)
        src = rule["source"]
        out.append("  Source: %s" % src["citation"])
        out.append("          %s" % src["url"])
        out.append("  The source says: \"%s\"" % src["quote"])
        if rule.get("note"):
            out.append("  Note: %s" % rule["note"])
        out.append("")
    out.append("These dates were read from the sources on %s. %s" % (long_date(data["checked"]), data["checked_how"]))
    days = age_days(data, today)
    if days > STALE_DAYS:
        out.append("")
        out.append("That was %d days ago. Rules like these have changed before. Open each source link and "
                   "confirm the date before repeating it to someone who will act on it." % days)
    out.append("")
    out.append("This is information about published rules, not legal advice. Whether a rule applies to a "
               "particular organization is a question for its counsel or compliance office.")
    return "\n".join(out)


def organization_rules(profile):
    """Rules the organization states in its own words, one entry per distinct sentence."""
    seen, out = set(), []
    for check in (profile.get("checks") or {}).values():
        text = (check.get("requirement") or "").strip()
        if not text or text in seen:
            continue
        seen.add(text)
        cp = check.get("checkpoint")
        if check.get("requirement_from"):
            where = check["requirement_from"]
        elif cp:
            where = "%s %s%s" % ((profile.get("standard") or {}).get("short") or "Checkpoint", cp,
                                 ", " + profile["checkpoints"][str(cp)] if str(cp) in (profile.get("checkpoints") or {}) else "")
        else:
            where = (profile.get("standard") or {}).get("short") or "The organization's standard"
        out.append({"from": where, "text": text, "required": bool(check.get("required"))})
    return out


def standard_text(profile):
    if not profile:
        return ("No organization profile applies, so the checks report against WCAG 2.1 Level AA, the standard "
                "the United States rules name.\nIf the organization has its own web standard, a profile can add "
                "it; see profiles/README.md in the plugin.")
    std = profile.get("standard") or {}
    out = [std.get("name") or "Organization standard"]
    if std.get("url"):
        out.append("  Published at: %s" % std["url"])
    if std.get("basis"):
        out.append("  Built on: %s" % std["basis"])
    if std.get("read"):
        out.append("  The profile's wording was read from the organization's pages on %s." % long_date(std["read"]))
    cps = profile.get("checkpoints") or {}
    if cps:
        out.append("")
        out.append("Checkpoints:")
        for num in sorted(cps, key=lambda n: (len(n), n)):
            out.append("  %s. %s" % (num, cps[num]))
    rules = organization_rules(profile)
    if rules:
        out.append("")
        out.append("What the organization says, in its own words:")
        for r in rules:
            out.append("  %s: \"%s\"" % (r["from"], r["text"]))
    if profile.get("links"):
        out.append("")
        out.append("The organization's own guidance:")
        for link in profile["links"]:
            out.append("  %s: %s" % (link["label"], link["url"]))
    if profile.get("team_name"):
        out.append("")
        out.append("Theme and plugin problems go to: %s" % profile["team_name"])
    return "\n".join(out)


def cmd_dates(args):
    data = load_dates()
    if args.json:
        data = dict(data, age_days=age_days(data))
        json.dump(data, sys.stdout, indent=2)
        sys.stdout.write("\n")
    else:
        sys.stdout.write(dates_text(data) + "\n")
    return 0


def cmd_standard(args):
    profile = profiles.load(args.profile, site_url=args.url)
    if args.json:
        std = dict(profile.get("standard") or {})
        json.dump({"profiles": profile.get("_names") or [], "standard": std,
                   "checkpoints": profile.get("checkpoints") or {}, "rules": organization_rules(profile),
                   "links": profile.get("links") or [], "team_name": profile.get("team_name")},
                  sys.stdout, indent=2)
        sys.stdout.write("\n")
    else:
        sys.stdout.write(standard_text(profile) + "\n")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="rules.py", description="Print what the accessibility rules say, with sources.")
    ap.add_argument("--version", action="version", version="site-optimization " + VERSION)
    sub = ap.add_subparsers(dest="cmd")
    d = sub.add_parser("dates", help="United States compliance dates, each with its source.")
    d.add_argument("--json", action="store_true", help="Print the data file as JSON.")
    d.set_defaults(func=cmd_dates)
    s = sub.add_parser("standard", help="An organization's own web standard, from its profile.")
    s.add_argument("url", nargs="?", help="The site's address, to find the profile that applies to it.")
    s.add_argument("--profile", action="append", help="A profile name or the path of a profile.json.")
    s.add_argument("--json", action="store_true")
    s.set_defaults(func=cmd_standard)
    args = ap.parse_args(argv)
    if not args.cmd:
        ap.print_help()
        return 1
    return args.func(args)
