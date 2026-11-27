#!/usr/bin/env bash
# The review page is where a person who knows the images accepts or corrects each draft. A
# draft nobody checked is worth nothing to a screen reader user, so the page's rules are the
# skill's safeguard, and this pins them in a real browser:
#
#   - there is no way to accept several images at once;
#   - an image cannot be accepted until its card has been opened;
#   - a draft that states a name, a number, a date or words from the image cannot be accepted
#     until the person ticks "I checked the names, numbers and wording";
#   - the page works from the keyboard, shows each image with its drafted alt text as its alt,
#     announces each decision politely, and has no axe-core violations in light or dark colors,
#     with its cards closed or open.
#
# The saved decisions are then given to the fix list, which is also checked with axe-core.
# The page is a local file and its one remote image points at a closed local port, so no
# request leaves this computer. Skips when no Chrome, Edge or Chromium is installed.
set -uo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$DIR/.." && pwd)"
[ -f "$ROOT/skills/alt-text/scripts/review-sheet.html" ] || { echo "  FAIL skills/alt-text/scripts/review-sheet.html missing"; exit 1; }
PYTHON="${PYTHON:-python3}"

"$PYTHON" -I - "$ROOT" <<'PY'
import glob, json, os, pathlib, re, shutil, subprocess, sys, tempfile

ROOT = sys.argv[1]
sys.path.insert(0, os.path.join(ROOT, "lib"))
sys.path.insert(0, os.path.join(ROOT, "tests"))
import sclib
from sclib import chrome as browser
import alt_fixture

ALT = os.path.join(ROOT, "skills", "alt-text", "scripts", "alt.py")
bad = 0


def check(cond, msg):
    global bad
    if not cond:
        print("  FAIL " + msg)
        bad += 1


def run(*args):
    r = subprocess.run([sys.executable, "-I", ALT] + list(args), capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


# ------------------------------------------------------------------ the template, read as text

template = open(os.path.join(ROOT, "skills", "alt-text", "scripts", "review-sheet.html"), encoding="utf-8").read()
check(not re.search(r"bulk|accept (?:all|the rest|every)|select all", template, re.I), "the page has no control that accepts more than one image")
check(not re.search(r"\b(?:confirm|alert|prompt)\s*\(", template), "the page asks nothing through a browser dialog")
check(not re.search(r"keydown|keypress|keyup|accesskey", template, re.I), "the page sets no single-key shortcuts, which collide with screen reader keys")
check(not re.search(r"https?://(?!www\.w3\.org)", template), "the page loads nothing from the network")
check('role="status"' in template and 'aria-live="polite"' in template, "the page has one polite status region")

# ------------------------------------------------------------------ a review page for four images

tmp = tempfile.mkdtemp(prefix="alt-review-")
site = "http://127.0.0.1:9/marine/"  # a closed local port: nothing answers, nothing leaves


def rec(n, name, **more):
    return dict({"key": "p7-r%d" % n, "kind": "content", "source": "rest", "post_id": 7, "post_title": "Field work",
                 "permalink": site + "field-work/", "index": n, "tag_hash": "%032x" % (n + 1), "src": site + "files/" + name,
                 "alt": None, "alt_state": "missing", "attachment_id": 40 + n, "wp_image": True, "library_alt": "",
                 "heading": "Spring season", "caption": "", "link_href": None, "link_text": "",
                 "text_before": "We surveyed the shore each week.", "text_after": "The season ran from March to May."}, **more)


def prop(n, text, **more):
    return dict({"key": "p7-r%d" % n, "proposed_alt": text, "decorative": False, "reason": "From the image and the page.",
                 "confidence": "high", "decision": "pending"}, **more)


chrome = None
try:
    inv = os.path.join(tmp, "inventory.json")
    json.dump({"site": site, "generated_gmt": "2026-11-27T12:00:00Z", "options": {"mode": "fill"}, "records": [
        rec(0, "star.png"), rec(1, "dana.png", link_href="/marine/people/dana/", alt=""), rec(2, "rule.png", attachment_id=0),
        rec(3, "poster.png")]}, open(inv, "w", encoding="utf-8"))
    os.makedirs(os.path.join(tmp, "images"))
    manifest = {}
    for n, size in ((0, (640, 480)), (1, (300, 300)), (2, (600, 8))):
        with open(os.path.join(tmp, "images", "img%d.png" % n), "wb") as fh:
            fh.write(alt_fixture.png(*size))
        manifest["p7-r%d" % n] = {"file": "img%d.png" % n, "width": size[0], "height": size[1]}
    manifest["p7-r3"] = {"skipped": "a copy of 9.2 MB is over the 4.0 MB limit", "source": site + "files/poster.png"}
    json.dump(manifest, open(os.path.join(tmp, "images", "manifest.json"), "w", encoding="utf-8"))
    pfile = os.path.join(tmp, "proposals.json")
    json.dump({"site": site, "mode": "fill", "proposals": [
        prop(0, "A sea star on wet rock", update_library=True),
        prop(1, "Dana Okafor at the tide pool"),
        prop(2, "", decorative=True, reason="A thin rule between two sections."),
        prop(3, "Poster for a lecture", confirm_facts=True, confidence="low", question="What is the lecture called, and when is it?",
             text_in_image="Tide Talk"),
    ]}, open(pfile, "w", encoding="utf-8"))
    code, out = run("sheet", inv, pfile)
    review = os.path.join(tmp, "alt-review.html")
    check(code == 0 and os.path.isfile(review), "the review page was written: %s" % out)
    check("3 shown from saved copies" in out, "the page shows the copies that were saved: %s" % out)

    if not browser.find_chrome():
        print("  skip: no Chrome, Edge or Chromium browser found, so the review page was not opened")
        sys.exit(1 if bad else 0)

    chrome = browser.open_browser()
    url = pathlib.Path(review).resolve().as_uri()
    why = chrome.navigate(url)
    check(why == "", "the review page loads: %s" % why)
    ev = chrome.evaluate

    def key(name, code, vk, text=None):
        down = {"type": "keyDown", "key": name, "code": code, "windowsVirtualKeyCode": vk, "nativeVirtualKeyCode": vk}
        if text:
            down["text"] = text
        chrome.send("Input.dispatchKeyEvent", down, session=True)
        chrome.send("Input.dispatchKeyEvent", {"type": "keyUp", "key": name, "code": code, "windowsVirtualKeyCode": vk, "nativeVirtualKeyCode": vk}, session=True)

    JS = """
    window.T = {
      cards: () => [...document.querySelectorAll('.card')],
      card: i => document.querySelectorAll('.card')[i],
      accept: i => T.card(i).querySelector('button.primary'),
      toggle: i => T.card(i).querySelector('.toggle'),
      button: (i, start) => [...T.card(i).querySelectorAll('button')].find(b => b.textContent.startsWith(start)),
      type: (i, text) => { const a = T.card(i).querySelector('textarea'); a.value = text; a.dispatchEvent(new Event('input', {bubbles: true})); },
      status: () => new Promise(r => setTimeout(() => r(document.getElementById('status').textContent), 150)),
      hint: i => document.getElementById(T.accept(i).getAttribute('aria-describedby')).textContent
    }; true"""
    ev(JS)

    # Closed and locked at the start.
    check(ev("T.cards().length") == 4, "one card for each image")
    check(ev("T.cards().every(c => c.querySelector('.toggle').getAttribute('aria-expanded') === 'false' && c.querySelector('.panel').hidden)"), "every card starts closed")
    check(ev("T.cards().every((c, i) => T.accept(i).disabled)"), "no image can be accepted before its card is opened")
    check(ev("[...document.querySelectorAll('button')].filter(b => /accept/i.test(b.textContent)).length") == 4
          and ev("[...document.querySelectorAll('button')].filter(b => /accept/i.test(b.textContent)).every(b => b.closest('.card'))"),
          "the only Accept buttons are one in each card")
    check(ev("T.cards().every(c => c.querySelector('h2 > button.toggle'))"), "each card opens from a real button inside a heading")
    check(ev("document.getElementById('progress').textContent") == "0 of 4 decided", "the page counts decisions")

    # Opened from the keyboard: Enter on the heading button, then Tab into the card.
    ev("T.toggle(0).focus()")
    key("Enter", "Enter", 13, "\r")
    check(ev("T.toggle(0).getAttribute('aria-expanded')") == "true" and ev("!T.card(0).querySelector('.panel').hidden"), "Enter on a card's heading opens it")
    check(ev("!T.accept(0).disabled"), "an opened card with a plain description can be accepted")
    check(ev("T.card(0).querySelector('img').getAttribute('alt')") == "A sea star on wet rock", "the image is shown with the drafted alt text as its alt")
    check(ev("!T.card(0).querySelector('img').closest('a')"), "the image is not wrapped in a link")
    key("Tab", "Tab", 9)
    check(ev("T.card(0).querySelector('.panel').contains(document.activeElement)"), "Tab moves from the heading into the open card")
    check(ev("getComputedStyle(document.activeElement).outlineStyle") != "none", "the focused control has a visible outline")
    check(ev("T.cards().slice(1).every((c, i) => T.accept(i + 1).disabled)"), "opening one card unlocks only that card")
    check(ev("!!T.card(0).querySelector('input[type=checkbox]') && T.card(0).querySelectorAll('input[type=checkbox]').length === 1"),
          "a plain description has no facts box, only the Media Library choice")
    check(ev("[...document.querySelectorAll('textarea, input')].every(f => f.labels && f.labels.length === 1)"), "every field has its own label")

    # A draft that names a person: locked until the box is ticked.
    ev("T.toggle(1).click()")
    check(ev("T.accept(1).disabled"), "a draft with a name stays locked after its card is opened")
    check("Tick the box" in ev("T.hint(1)"), "the page says why Accept is not available: %s" % ev("T.hint(1)"))
    check("I checked the names, numbers and wording" in ev("T.card(1).querySelector('.tick.must label').textContent"), "the box is labeled in plain words")
    check("a name or place" in ev("T.card(1).querySelector('.tick.must label').textContent"), "and says what in the draft needs checking")
    ev("T.accept(1).click()")
    check(ev("T.card(1).getAttribute('data-state')") == "pending", "a click on the locked button decides nothing")
    ev("T.card(1).querySelector('.tick.must input').click()")
    check(ev("!T.accept(1).disabled") and ev("T.hint(1)") == "", "ticking the box makes Accept available")
    ev("T.card(1).querySelector('.tick.must input').focus()")
    key(" ", "Space", 32, " ")
    check(ev("T.accept(1).disabled"), "unticking it from the keyboard locks Accept again")
    key(" ", "Space", 32, " ")
    ev("T.accept(1).focus()")
    key("Enter", "Enter", 13, "\r")
    check(ev("T.card(1).getAttribute('data-state')") == "accept", "Enter on Accept records the decision")
    check(ev("T.toggle(1).querySelector('.state').textContent") == "Accepted", "the card's heading shows the decision in words")
    said = ev("T.status()")
    check("Image 2: accepted" in said and "3 images are not decided yet" in said, "the decision is announced in the status region: %r" % said)
    check(ev("document.activeElement === T.accept(1)"), "focus stays where the person left it")
    check("is a link" in ev("T.card(1).querySelector('dl').textContent"), "a linked image says that its alt text names the link")

    # A corrected draft is the person's text.
    ev("T.type(0, 'An orange sea star on wet rock')")
    check(ev("T.card(0).querySelector('img').getAttribute('alt')") == "An orange sea star on wet rock", "the image's alt follows the text as it is corrected")
    ev("T.accept(0).click()")
    check(ev("T.card(0).getAttribute('data-state')") == "edit", "accepting corrected text is recorded as the person's edit")

    # A draft that proposes no alt text.
    ev("T.toggle(2).click()")
    check(ev("T.accept(2).textContent") == "Accept: leave the alt text empty" and ev("!T.accept(2).disabled"), "a draft proposing empty alt text says so on its button")
    check(ev("T.card(2).querySelectorAll('input[type=checkbox]').length") == 0, "an image with no Media Library item offers no library choice")
    ev("T.accept(2).click()")

    # A flagged draft for an image nobody could look at.
    ev("T.toggle(3).click()")
    panel = ev("T.card(3).querySelector('.panel').textContent")
    check("Nobody could look at this image" in panel and "A question for you: What is the lecture called" in panel and "Not sure" in panel,
          "an image that was not seen, the drafter's question and its doubt are all shown")
    ev("T.type(3, '')")
    check(ev("T.accept(3).disabled") and "Type alt text" in ev("T.hint(3)"), "empty text cannot be accepted as a description")
    ev("T.type(3, 'Poster <b>Tide Talk</b>')")
    check(ev("T.accept(3).disabled") and "< or >" in ev("T.hint(3)"), "text with < or > cannot be accepted, and the page says why")
    ev("T.type(3, 'Poster for the Tide Talk lecture')")
    check(ev("T.accept(3).disabled"), "a flagged draft stays locked after an edit until the box is ticked")
    ev("T.button(3, 'Skip').click()")
    check(ev("T.card(3).getAttribute('data-state')") == "skip", "Skip leaves the image as it is")
    check(ev("document.getElementById('progress').textContent") == "4 of 4 decided", "the count follows the decisions")
    ev("T.button(3, 'Clear').click()")
    check(ev("T.card(3).getAttribute('data-state')") == "pending" and ev("T.card(3).contains(document.activeElement)"), "a decision can be cleared, and focus stays in the card")
    ev("T.button(3, 'Mark as decoration').click()")
    check(ev("T.card(3).getAttribute('data-state')") == "decorative" and ev("T.card(3).querySelector('img').getAttribute('alt')") == "", "Mark as decoration records an empty alt")
    check("rarely decoration" in ev("document.getElementById(T.button(3, 'Mark as decoration').getAttribute('aria-describedby')).textContent"),
          "the decoration button carries the warning that a photograph is rarely decoration")

    # What is saved.
    saved = ev("JSON.stringify(window.altReview.decisions())")
    doc = json.loads(saved)
    by = {p["key"]: p for p in doc["proposals"]}
    check([by["p7-r%d" % n]["decision"] for n in range(4)] == ["edit", "accept", "accept", "decorative"], "each decision is saved: %r" % [p["decision"] for p in doc["proposals"]])
    check(by["p7-r0"]["final_alt"] == by["p7-r0"]["new_alt"] == "An orange sea star on wet rock" and by["p7-r0"]["update_library"] is True, "an edit saves the person's text and the Media Library choice")
    check(by["p7-r1"]["facts_confirmed"] is True and by["p7-r1"]["viewed"] is True and by["p7-r1"]["new_alt"] == "Dana Okafor at the tide pool", "a confirmed draft records the confirmation")
    check(by["p7-r2"]["new_alt"] == "" and by["p7-r3"]["new_alt"] == "" and by["p7-r3"]["facts_confirmed"] is False, "empty alt is saved as empty")
    r1 = by["p7-r1"]["record"]
    check((r1["post_id"], r1["index"], r1["tag_hash"], r1["attachment_id"], r1["old_alt"]) == (7, 1, "%032x" % 2, 41, ""),
          "each saved decision carries post id, image index, tag hash, attachment id and old alt: %r" % (r1,))

    # A reload keeps the work, and the cards start closed again.
    chrome.navigate(url)
    ev(JS)
    check(ev("document.getElementById('progress').textContent") == "4 of 4 decided", "decisions survive a reload")
    check(ev("T.cards().every(c => c.querySelector('.panel').hidden)"), "after a reload the cards are closed")

    # ------------------------------------------------------------------ axe-core
    axe = open(sclib.AXE_JS, encoding="utf-8").read()
    AUDIT = """axe.run(document, {rules: {'target-size': {enabled: true}}}).then(r => JSON.stringify({
        violations: r.violations.map(v => v.id + ' x' + v.nodes.length + ' ' + (v.nodes[0].html || '').slice(0, 120)),
        contrast: r.incomplete.filter(v => v.id === 'color-contrast').map(v => v.nodes.length + ' ' + (v.nodes[0].html || '').slice(0, 120)),
        passes: r.passes.length}))"""

    def audit(label):
        ev(axe)
        res = json.loads(ev(AUDIT))
        check(res["violations"] == [], "%s: axe-core finds no violations, got %r" % (label, res["violations"]))
        check(res["contrast"] == [], "%s: every color pair could be measured, undecided %r" % (label, res["contrast"]))
        check(res["passes"] > 15, "%s: axe-core ran its rules (%d passed)" % (label, res["passes"]))

    def scheme(value):
        chrome.send("Emulation.setEmulatedMedia", {"features": [{"name": "prefers-color-scheme", "value": value}]}, session=True)

    for colors in ("light", "dark"):
        scheme(colors)
        chrome.navigate(url)
        ev(JS)
        check(ev("matchMedia('(prefers-color-scheme: %s)').matches" % colors), "the browser is showing %s colors" % colors)
        audit("review page, %s, cards closed" % colors)
        ev("T.cards().forEach((c, i) => T.toggle(i).click())")
        ev("T.button(3, 'Clear').click()")  # one locked Accept button with its reason showing
        check(ev("T.accept(3).disabled"), "one card is locked for the audit")
        audit("review page, %s, cards open" % colors)

    # ------------------------------------------------------------------ the fix list made from these decisions
    dfile = os.path.join(tmp, "alt-decisions.json")
    open(dfile, "w", encoding="utf-8").write(saved)
    code, out = run("fix-list", inv, dfile)
    check(code == 0 and "4 images on 1 page" in out, "the saved decisions make a fix list: %s" % out)
    made = json.load(open(os.path.join(tmp, "decisions.json"), encoding="utf-8"))["decisions"]
    check([d["new_alt"] for d in made] == ["An orange sea star on wet rock", "Dana Okafor at the tide pool", "", ""]
          and made[1]["facts_confirmed"] and made[1]["viewed"], "and decisions.json keeps what the person decided, viewed and confirmed")
    pages = glob.glob(os.path.join(tmp, "*-alt-text-fix-list-*.html"))
    if pages:
        for colors in ("light", "dark"):
            scheme(colors)
            check(chrome.navigate(pathlib.Path(pages[0]).resolve().as_uri()) == "", "the fix list loads")
            audit("fix list, %s" % colors)
finally:
    if chrome:
        chrome.close()
    shutil.rmtree(tmp, ignore_errors=True)

if bad:
    sys.exit(1)
print("  PASS alt-text review page")
PY
