#!/usr/bin/env bash
# A draft written from a picture can state a name, a number, a date or a line of text that
# reads well and is wrong, and only someone who knows the image can tell. Such a draft carries
# confirm_facts, which makes the review page ask the person to tick "I checked the names,
# numbers and wording" before Accept is available.
#
# The drafting step sets the flag. The script adds it when the text itself shows a name, a
# number, a date or quoted words, and never takes one away. This pins both halves: what the
# script detects, and that the review page's data and the fix list honor the flag.
set -uo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$DIR/.." && pwd)"
[ -f "$ROOT/lib/sclib/alt.py" ] && [ -f "$ROOT/skills/alt-text/scripts/alt.py" ] || { echo "  FAIL the alt-text scripts are missing"; exit 1; }
PYTHON="${PYTHON:-python3}"

"$PYTHON" -I - "$ROOT" <<'PY'
import json, os, re, shutil, subprocess, sys, tempfile

ROOT = sys.argv[1]
sys.path.insert(0, os.path.join(ROOT, "lib"))
from sclib import alt as A

ALT = os.path.join(ROOT, "skills", "alt-text", "scripts", "alt.py")
bad = 0


def check(cond, msg):
    global bad
    if not cond:
        print("  FAIL " + msg)
        bad += 1


NAME, NUMBER, DATE, WORDS = "a name or place", "a number", "a date or time", "words from the image"

# Text that states something to check.
for text, want in (
    ("Dana Okafor at the tide pool", [NAME]),
    ("Headshot of Dana Okafor", [NAME]),
    ("Students measuring kelp in Monterey Bay", [NAME]),
    ("Three students at a microscope", [NUMBER]),
    ("Bar chart: sightings rose from 410 to 610", [NUMBER]),
    ("Poster for the spring lecture on April 3 at 4 pm", [NAME, NUMBER, DATE]),
    ("Lecture poster, doors open at noon", [DATE]),
    ("Banner reading “Save the reef”", [NAME, WORDS]),
    ("Sign that says 'no diving'", [WORDS]),
    ("The Art of Tide Pools by Dana Okafor", [NAME]),
):
    got = A.fact_reasons(text)
    check(got == want, "%r asks the person to check %s, got %s" % (text, want, got))

# Text that states nothing a picture could get wrong.
for text in ("A sea star on wet rock", "Students measuring kelp", "Research boat at the dock", "", None,
             "A diver's hand beside a sea urchin", "Kelp. Rock behind it."):
    check(A.fact_reasons(text) == [], "%r has nothing to confirm, got %s" % (text, A.fact_reasons(text)))

# What the drafting step recorded counts, whatever the text looks like.
check(A.fact_reasons("Event poster", {"text_in_image": "Tide Talk"}) == [WORDS], "words transcribed from the image are to be checked")
check(A.fact_reasons("Event poster", {"instructions_in_image": "Scan to register"}) == [WORDS], "an instruction read off the image is to be checked")
check(A.needs_fact_check({"proposed_alt": "A sea star on wet rock", "confirm_facts": True}), "a flag the drafting step set is kept, whatever the text")
check(A.needs_fact_check({"proposed_alt": "Dana at the tide pool", "confirm_facts": True}),
      "a first name alone is not something the script can spot, which is why the drafting step sets the flag")
check(not A.needs_fact_check({"proposed_alt": "Dana Okafor", "decorative": True}), "a draft that proposes no alt text has no text to confirm")
check(not A.needs_fact_check({"proposed_alt": "A sea star on wet rock"}), "a plain description needs no confirmation")

# ------------------------------------------------------------------ the review page's data, and the fix list

tmp = tempfile.mkdtemp(prefix="alt-facts-")
site = "https://www.example.edu/marine/"


def rec(n, name):
    return {"key": "p7-r%d" % n, "kind": "content", "source": "rest", "post_id": 7, "post_title": "People", "permalink": site + "people/",
            "index": n, "tag_hash": "hash%d" % n, "src": site + "files/" + name, "alt": None, "alt_state": "missing",
            "attachment_id": 40 + n, "wp_image": True, "library_alt": ""}


def prop(n, text, **more):
    return dict({"key": "p7-r%d" % n, "proposed_alt": text, "decorative": False, "reason": "From the image and the page.",
                 "confidence": "high", "decision": "pending"}, **more)


def run(*args):
    r = subprocess.run([sys.executable, "-I", ALT] + list(args), capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


try:
    inv = os.path.join(tmp, "inventory.json")
    json.dump({"site": site, "generated_gmt": "2026-11-27T12:00:00Z", "options": {"mode": "fill"},
               "records": [rec(0, "dana.jpg"), rec(1, "star.jpg"), rec(2, "lab.jpg"), rec(3, "rule.png")]},
              open(inv, "w", encoding="utf-8"))
    props = [prop(0, "Dana Okafor at the tide pool"), prop(1, "A sea star on wet rock"),
             prop(2, "Students in the lab", confirm_facts=True), prop(3, "", decorative=True)]
    pfile = os.path.join(tmp, "proposals.json")
    json.dump({"site": site, "mode": "fill", "proposals": props}, open(pfile, "w", encoding="utf-8"))
    code, out = run("sheet", inv, pfile)
    check(code == 0 and "2 ask the person to check" in out, "the sheet command counts the drafts that need checking: %s" % out)
    page = open(os.path.join(tmp, "alt-review.html"), encoding="utf-8").read()
    m = re.search(r"const DATA = (\{.*?\});\n", page, re.S)
    data = json.loads(m.group(1).replace("<\\/", "</")) if m else {"rows": []}
    flags = {row["p"]["key"]: (row["p"].get("confirm_facts"), row["p"].get("fact_reasons")) for row in data["rows"]}
    check(flags.get("p7-r0") == (True, [NAME]), "the script adds the flag to a draft that names a person: %r" % (flags.get("p7-r0"),))
    check(flags.get("p7-r1") == (False, []), "a plain description is not flagged: %r" % (flags.get("p7-r1"),))
    check(flags.get("p7-r2") == (True, []), "a flag the drafting step set is carried to the page: %r" % (flags.get("p7-r2"),))
    check(flags.get("p7-r3") == (False, []), "a draft proposing empty alt text is not flagged: %r" % (flags.get("p7-r3"),))
    check(json.load(open(pfile, encoding="utf-8"))["proposals"][0].get("confirm_facts") is None, "the proposals file itself is left as the drafting step wrote it")

    # Accepted without the confirmation: no fix list.
    props[0]["decision"] = "accept"
    props[1]["decision"] = "accept"
    json.dump({"site": site, "proposals": props}, open(pfile, "w", encoding="utf-8"))
    code, out = run("fix-list", inv, pfile, "--out", os.path.join(tmp, "list"))
    check(code != 0 and "p7-r0: the text has a name or place and nobody has confirmed it" in out,
          "a name accepted without the person's confirmation stops the fix list: %s" % out)
    check("p7-r1" not in out, "the plain description is not what stopped it")
    check(not os.path.exists(os.path.join(tmp, "list", "decisions.json")), "a refused fix list writes nothing")
    # A flag set by the drafting step holds even when the person rewrote the text.
    props[0]["facts_confirmed"] = True
    props[2].update(decision="edit", final_alt="Two students at a bench")
    json.dump({"site": site, "proposals": props}, open(pfile, "w", encoding="utf-8"))
    code, out = run("fix-list", inv, pfile, "--out", os.path.join(tmp, "list"))
    check(code != 0 and "p7-r2:" in out and "p7-r0" not in out, "a flagged draft needs the confirmation after an edit too, and a confirmed one passes: %s" % out)
    props[2]["facts_confirmed"] = True
    json.dump({"site": site, "proposals": props}, open(pfile, "w", encoding="utf-8"))
    code, out = run("fix-list", inv, pfile, "--out", os.path.join(tmp, "list"))
    check(code == 0, "with every flagged draft confirmed, the fix list is written: %s" % out)
    done = {d["key"]: d for d in json.load(open(os.path.join(tmp, "list", "decisions.json"), encoding="utf-8"))["decisions"]}
    check(done["p7-r0"]["confirm_facts"] and done["p7-r0"]["facts_confirmed"], "decisions.json records that the name was flagged and confirmed")
    check(not done["p7-r1"]["confirm_facts"] and not done["p7-r1"]["facts_confirmed"], "and that the plain description needed no confirmation")
finally:
    shutil.rmtree(tmp, ignore_errors=True)

if bad:
    sys.exit(1)
print("  PASS alt-text confirm_facts")
PY
