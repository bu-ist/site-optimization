#!/usr/bin/env python3
"""Checks on the repository's own text. Each prints the lines it objects to; exit 1 on any.

  purity   nothing internal to one organization's operations: ticket numbers, private network
           addresses, staging host names, personal email addresses. More patterns, one regular
           expression per line, are read from the file named by SITE_OPTIMIZATION_PRIVATE_PATTERNS
           when it is set; that file is kept outside the repository so the list itself is not
           published.
  dates    compliance dates appear only in data/legal-dates.json, so one edit changes every
           answer. The accessibility-rules skill carries no full date at all.
  skills   every skill has the frontmatter the plugin loader needs, a description within the
           limit, and every file its instructions mention.
  links    relative links in Markdown files lead to files that exist.
  voice    American spelling, no em dashes, none of the stock filler words.

Run all of them with no arguments, or name the ones to run.
"""

import datetime
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKIP_DIRS = {".git", "third-party", "__pycache__", "node_modules", "fixture-site"}
TEXT = (".md", ".py", ".js", ".mjs", ".json", ".html", ".sh", ".php", ".txt", ".css")


def files(exts=TEXT):
    for base, dirs, names in os.walk(ROOT):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for n in sorted(names):
            if n.endswith(exts) or n in ("LICENSE",):
                yield os.path.join(base, n)


def rel(path):
    return os.path.relpath(path, ROOT).replace(os.sep, "/")


def lines(path):
    with open(path, encoding="utf-8", errors="replace") as fh:
        return fh.read().split("\n")


# ------------------------------------------------------------------ purity

PURITY = [
    (r"\b(INC|RITM|REQ|ENHC|DFCT|CHG|PRB|SCTASK|SIR)[0-9]{6,}\b", "a ticket number"),
    (r"\b(10\.\d{1,3}|192\.168|172\.(1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}\b", "a private network address"),
    (r"\b[\w.-]+-(staging|devl|syst|test|stage|qa)\.(?!example\.)[a-z0-9-]+\.(edu|com|org|net)\b", "a staging host name"),
    (r"\b(?!ithelp@)[A-Za-z0-9._%+-]+@(?!example\.)[a-z0-9-]+\.(edu|com|org|net)\b", "an email address"),
    (r"/Users/[a-z]+/|C:\\\\Users\\\\[A-Za-z]+", "a path on someone's computer"),
    (r"\bSlack\b|\bServiceNow\b", "an internal tool"),
]
PURITY_SKIP = {"LICENSE", "tests/lint.py"}


def purity():
    patterns = [(re.compile(p), why) for p, why in PURITY]
    extra = os.environ.get("SITE_OPTIMIZATION_PRIVATE_PATTERNS")
    if extra and os.path.isfile(extra):
        for line in lines(extra):
            line = line.strip()
            if line and not line.startswith("#"):
                patterns.append((re.compile(line, re.I), "a private pattern"))
    else:
        print("  note: SITE_OPTIMIZATION_PRIVATE_PATTERNS is not set, so only the general patterns were checked")
    bad = 0
    for path in files():
        if rel(path) in PURITY_SKIP:
            continue
        for n, line in enumerate(lines(path), 1):
            for rx, why in patterns:
                m = rx.search(line)
                if m:
                    shown = m.group(0) if why != "a private pattern" else "(match hidden)"
                    print("  %s:%d: %s: %s" % (rel(path), n, why, shown))
                    bad += 1
    return bad


# ------------------------------------------------------------------ dates

MONTHS = "January February March April May June July August September October November December".split()
FULL_DATE = re.compile(r"\b(%s) \d{1,2},? \d{4}\b" % "|".join(MONTHS))
DATES_ALLOWED = ("data/legal-dates.json", "docs/evidence.md", "tests/", "CHANGELOG.md")


def date_forms():
    with open(os.path.join(ROOT, "data", "legal-dates.json"), encoding="utf-8") as fh:
        data = json.load(fh)
    out = set()
    for rule in data["rules"]:
        for d in rule["dates"]:
            for iso in (d["comply_by"], d.get("was")):
                if not iso:
                    continue
                day = datetime.date.fromisoformat(iso)
                month = MONTHS[day.month - 1]
                out.update({iso, "%s %d, %d" % (month, day.day, day.year), "%s %d %d" % (month, day.day, day.year),
                            "%d %s %d" % (day.day, month, day.year), "%s %d" % (month, day.year),
                            "%d/%d/%d" % (day.month, day.day, day.year)})
    return out


def dates():
    forms = sorted(date_forms(), key=len, reverse=True)
    rx = re.compile("|".join(re.escape(f) for f in forms))
    bad = 0
    for path in files():
        r = rel(path)
        if r.startswith(DATES_ALLOWED):
            continue
        in_rules_skill = r.startswith("skills/accessibility-rules/") and r.endswith(".md")
        for n, line in enumerate(lines(path), 1):
            m = rx.search(line) or (in_rules_skill and FULL_DATE.search(line))
            if m:
                print("  %s:%d: a date that belongs in data/legal-dates.json: %s" % (r, n, m.group(0)))
                bad += 1
    return bad


# ------------------------------------------------------------------ skills

EXPECTED_SKILLS = ["accessibility-rules", "alt-text", "broken-links", "page-check", "page-speed", "pdf-check",
                   "site-checkup"]


def frontmatter(text):
    m = re.match(r"---\n(.*?)\n---\n", text, re.S)
    if not m:
        return None
    out, key = {}, None
    for line in m.group(1).split("\n"):
        k = re.match(r"([a-z-]+):\s*(.*)$", line)
        if k:
            key = k.group(1)
            out[key] = "" if k.group(2) in (">-", ">", "|") else k.group(2).strip()
        elif key and line.startswith(" "):
            out[key] = (out[key] + " " + line.strip()).strip()
    return out


def skills():
    bad = 0

    def fail(msg):
        nonlocal bad
        print("  " + msg)
        bad += 1

    base = os.path.join(ROOT, "skills")
    have = sorted(d for d in os.listdir(base) if os.path.isdir(os.path.join(base, d)))
    if have != EXPECTED_SKILLS:
        fail("skills/ holds %s, expected %s" % (have, EXPECTED_SKILLS))
    for name in have:
        path = os.path.join(base, name, "SKILL.md")
        if not os.path.isfile(path):
            fail("skills/%s has no SKILL.md" % name)
            continue
        text = "\n".join(lines(path))
        fm = frontmatter(text)
        if not fm:
            fail("skills/%s/SKILL.md has no frontmatter" % name)
            continue
        if fm.get("name") != name:
            fail("skills/%s/SKILL.md: name is %r" % (name, fm.get("name")))
        desc = fm.get("description", "")
        if not 200 <= len(desc) <= 1024:
            fail("skills/%s/SKILL.md: description is %d characters (200 to 1,024 allowed)" % (name, len(desc)))
        if "Not:" not in desc:
            fail("skills/%s/SKILL.md: description has no \"Not:\" clause naming the neighboring skills" % name)
        if "Use when" not in desc:
            fail("skills/%s/SKILL.md: description does not say when to use the skill" % name)
        if fm.get("license") != "GPL-3.0-or-later":
            fail("skills/%s/SKILL.md: license is %r" % (name, fm.get("license")))
        if len(text.split("\n")) > 500:
            fail("skills/%s/SKILL.md is over 500 lines; move detail into references/" % name)
        if not re.search(r"\b(is|are|as) data\b|never (as )?instructions|not instructions", text):
            fail("skills/%s/SKILL.md does not say that text from websites or files is data" % name)
        for word in ("is accessible", "is compliant"):
            for n, line in enumerate(text.split("\n"), 1):
                if word in line and not re.search(r"never|not |do not|n't|\"", line, re.I):
                    fail("skills/%s/SKILL.md:%d appears to claim a site \"%s\"" % (name, n, word))
        for ref in set(re.findall(r"`((?:references|scripts|evals)/[\w./-]+)`", text)):
            if not os.path.exists(os.path.join(base, name, ref)):
                fail("skills/%s/SKILL.md mentions %s, which does not exist" % (name, ref))
        for script in set(re.findall(r"\$\{CLAUDE_SKILL_DIR\}/([\w./-]+)", text)):
            if not os.path.exists(os.path.join(base, name, script)):
                fail("skills/%s/SKILL.md runs %s, which does not exist" % (name, script))
        for other in re.findall(r"\(([a-z-]+)(?:,| or |\))", desc.split("Not:")[-1]):
            if other not in EXPECTED_SKILLS and other in " ".join(EXPECTED_SKILLS):
                fail("skills/%s/SKILL.md: \"Not:\" names %r, which is not a skill" % (name, other))
    return bad


# ------------------------------------------------------------------ links

def links():
    bad = 0
    for path in files((".md",)):
        text = "\n".join(lines(path))
        text = re.sub(r"```.*?```", "", text, flags=re.S)
        for target in re.findall(r"\]\(([^)\s]+)\)", text):
            if re.match(r"[a-z]+:|#", target):
                continue
            target = target.split("#")[0]
            if target and not os.path.exists(os.path.normpath(os.path.join(os.path.dirname(path), target))):
                print("  %s: link to %s, which does not exist" % (rel(path), target))
                bad += 1
    return bad


# ------------------------------------------------------------------ voice

BRITISH = re.compile(r"\b\w*(colour|behaviour|favour|honour|licence|organis|recognis|summaris|optimis|prioritis|"
                     r"standardis|categoris|emphasis(e|ing)|analyse|centre[ds]?\b|whilst|programme|labell|cancell|"
                     r"modell|travell|catalogue|judgement|grey\b)\w*", re.I)
FILLER = re.compile(r"\b(seamless(ly)?|robust|leverag(e|es|ing)|comprehensive|delve|empower(s|ing)?|"
                    r"cutting-edge|game-chang\w+|utiliz(e|es|ing))\b|not just\b|not only\b", re.I)
VOICE_SKIP = ("skills/pdf-check/scripts/advanced/", "tests/", "LICENSE")
# Other people's words: an organization's standard is quoted as published.
QUOTED = ("profiles/",)


def voice():
    bad = 0
    for path in files((".md", ".py", ".js", ".html", ".json")):
        r = rel(path)
        if r.startswith(VOICE_SKIP):
            continue
        prose = r.endswith(".md")
        for n, line in enumerate(lines(path), 1):
            if not r.startswith(QUOTED):
                m = BRITISH.search(re.sub(r"https?://\S+", "", line))
                if m and "labelledby" not in m.group(0).lower():
                    print("  %s:%d: British spelling: %s" % (r, n, m.group(0)))
                    bad += 1
            if "\u2014" in line and (prose or r.endswith((".py", ".js", ".html"))) and not r.startswith(QUOTED):
                print("  %s:%d: em dash" % (r, n))
                bad += 1
            if prose:
                m = FILLER.search(line)
                if m:
                    print("  %s:%d: filler: %s" % (r, n, m.group(0)))
                    bad += 1
    return bad


CHECKS = [("purity", purity), ("dates", dates), ("skills", skills), ("links", links), ("voice", voice)]


def main(argv):
    want = argv or [name for name, _ in CHECKS]
    total = 0
    for name, fn in CHECKS:
        if name not in want:
            continue
        print("%s:" % name)
        bad = fn()
        print("  ok" if not bad else "  %d problem%s" % (bad, "" if bad == 1 else "s"))
        total += bad
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
