#!/usr/bin/env bash
# The accessibility-rules skill gives dates and an organization's standard from data, with
# sources. This pins that every date printed is one the data file holds, that each comes with
# its source, and that an old check is flagged.
set -uo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$DIR/.." && pwd)"
PYTHON="${PYTHON:-python3}"

"$PYTHON" - "$ROOT" "$PYTHON" <<'PY'
import datetime, json, os, re, subprocess, sys
ROOT, PYTHON = sys.argv[1], sys.argv[2]
sys.path.insert(0, os.path.join(ROOT, "lib"))
sys.dont_write_bytecode = True
from sclib import rules

bad = 0
def check(cond, msg):
    global bad
    if not cond:
        print("  FAIL " + msg)
        bad += 1

data = rules.load_dates()
check(len(data["rules"]) >= 2, "the data file holds fewer than two rules")
for r in data["rules"]:
    for key in ("id", "name", "regulation", "applies_to", "standard", "dates", "source"):
        check(r.get(key), "%s has no %s" % (r.get("id"), key))
    src = r["source"]
    check(src["url"].startswith("https://www.federalregister.gov/"), "%s: the source is not the Federal Register" % r["id"])
    for d in r["dates"]:
        long = rules.long_date(d["comply_by"])
        check(long in src["quote"], "%s: %s is not in the quoted source sentence" % (r["id"], long))
        if d.get("was"):
            check(rules.long_date(d["was"]) in src["quote"], "%s: the earlier date %s is not in the quote" % (r["id"], d["was"]))
            check(d["was"] < d["comply_by"], "%s: the earlier date is not earlier" % r["id"])
checked = datetime.date.fromisoformat(data["checked"])
check(checked <= datetime.date.today(), "the data file was checked in the future")

text = rules.dates_text(data, today=checked)
allowed = {rules.long_date(d[k]) for r in data["rules"] for d in r["dates"] for k in ("comply_by", "was") if d.get(k)}
allowed.add(rules.long_date(data["checked"]))
for r in data["rules"]:
    allowed.update(re.findall(r"[A-Z][a-z]+ \d{1,2}, \d{4}", r["source"]["citation"]))
for found in re.findall(r"(?:January|February|March|April|May|June|July|August|September|October|November|December) \d{1,2}, \d{4}", text):
    check(found in allowed, "the output prints %s, which the data file does not hold" % found)
for r in data["rules"]:
    check(r["source"]["url"] in text and r["regulation"] in text, "%s is printed without its source" % r["id"])
check("not legal advice" in text, "the output does not say it is not legal advice")
check("days ago" not in text, "a fresh check is reported as old")
old = rules.dates_text(data, today=checked + datetime.timedelta(days=rules.STALE_DAYS + 1))
check("days ago" in old and "confirm" in old, "a check older than six months is not flagged")
past = rules.dates_text(data, today=datetime.date(2030, 1, 1))
check("already in effect" in past, "a date that has passed is not described as in effect")

bu = rules.standard_text(rules.profiles.load(["bu"]))
check("MWAS" in bu and "https://www.bu.edu/mwas/" in bu, "the bundled profile's standard is not printed")
check("in its own words" in bu, "the organization's sentences are not quoted")
none = rules.standard_text(rules.profiles.load(site_url="https://www.example.org/"))
check("WCAG 2.1 Level AA" in none, "with no profile the answer does not name WCAG 2.1 AA")

script = os.path.join(ROOT, "skills", "accessibility-rules", "scripts", "rules.py")
run = subprocess.run([PYTHON, script, "dates", "--json"], capture_output=True, text=True)
check(run.returncode == 0, "rules.py dates --json exited %d: %s" % (run.returncode, run.stderr[:200]))
try:
    j = json.loads(run.stdout)
    check(j["rules"] == data["rules"] and "age_days" in j, "rules.py dates --json does not carry the data file")
except ValueError:
    check(False, "rules.py dates --json did not print JSON")
run = subprocess.run([PYTHON, script, "standard", "https://www.bu.edu/example/"], capture_output=True, text=True)
check(run.returncode == 0 and "MWAS" in run.stdout, "a bu.edu address does not select the bundled profile")
run = subprocess.run([PYTHON, script, "standard", "--profile", "nosuch"], capture_output=True, text=True)
check(run.returncode != 0 and "was not found" in (run.stderr + run.stdout), "an unknown profile is not reported plainly")

print("  PASS accessibility-rules: dates and standards from data" if not bad else "  %d failure(s)" % bad)
sys.exit(1 if bad else 0)
PY
