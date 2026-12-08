#!/usr/bin/env python3
"""Run the checkup on the fixture site and compare what it reports with what was planted.

Prints, per check, how many planted defects were found (recall) and how many reported items
were planted (precision), then the pages that disagree. Exits 1 when a planted defect is
missed, when anything to fix is reported that was not planted, or when a page robots.txt
closes was requested.

    python3 tools/measure-accuracy.py [--profile NAME] [--keep DIR] [--json FILE]
"""
import argparse
import collections
import json
import os
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "lib"))
sys.path.insert(0, os.path.join(ROOT, "tests"))

import fixture_site  # noqa: E402
from sclib import checkup  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", action="append")
    ap.add_argument("--keep", help="write the reports here and leave them")
    ap.add_argument("--json", help="write the comparison here as JSON")
    args = ap.parse_args()

    with tempfile.TemporaryDirectory() as tmp:
        site_root = fixture_site.build(os.path.join(tmp, "site"))
        out = args.keep or os.path.join(tmp, "out")
        with fixture_site.serve(site_root) as (base, requests):
            started = time.time()
            argv = ["scan", base, "--out", out, "--delay", "0", "--quiet"]
            for p in args.profile or ["none"]:
                argv += ["--profile", p]
            code = checkup.main(argv)
            seconds = time.time() - started
            seen = list(requests)
            want = fixture_site.expected(base)
            # A profile that requires an accessibility contact adds one finding the fixture
            # plants by having no such contact anywhere.
            from sclib import profiles
            names = [p for p in (args.profile or []) if p != "none"]
            if names and (profiles.load(names).get("policy") or {}).get("accessibility_contact"):
                want[base].append(("a11y-contact", "fix"))
        with open(os.path.join(out, "findings.json"), encoding="utf-8") as fh:
            found = json.load(fh)
        with open(os.path.join(out, "items.jsonl"), encoding="utf-8") as fh:
            occurrences = [json.loads(line) for line in fh if line.strip()]

    got = collections.defaultdict(set)
    for i in occurrences:
        got[i["page"]].add((i["check"], i["bucket"]))
    tp, fn, fp = collections.Counter(), collections.Counter(), collections.Counter()
    missed, extra = [], []
    for page, exp in want.items():
        exp = set(exp)
        for check, bucket in exp:
            if (check, bucket) in got[page]:
                tp[check] += 1
            else:
                fn[check] += 1
                other = sorted(b for c, b in got[page] if c == check)
                missed.append((page, check, bucket, other))
        for check, bucket in got[page] - exp:
            # A question or a web-team note that was not planted is not a false alarm for the
            # editor; something to fix that was not planted is.
            if bucket == "fix" and not any(c == check for c, _b in exp):
                fp[check] += 1
                extra.append((page, check, bucket))
    for page in set(got) - set(want):
        for check, bucket in got[page]:
            if bucket == "fix":
                fp[check] += 1
                extra.append((page, check, bucket))

    closed = [p for p, _ua in seen if p.startswith(("/private/", "/docs/closed/"))]
    agents = sorted({ua for _p, ua in seen if ua})
    honest = all("site-optimization/" in ua for ua in agents)

    print("%-28s %6s %6s %6s %9s %7s" % ("check", "found", "missed", "extra", "precision", "recall"))
    for check in sorted(set(tp) | set(fn) | set(fp)):
        t, n, p = tp[check], fn[check], fp[check]
        print("%-28s %6d %6d %6d %8.0f%% %6.0f%%" % (check, t, n, p, 100.0 * t / (t + p) if t + p else 100,
                                                    100.0 * t / (t + n) if t + n else 100))
    T, N, P = sum(tp.values()), sum(fn.values()), sum(fp.values())
    print("%-28s %6d %6d %6d %8.0f%% %6.0f%%" % ("all", T, N, P, 100.0 * T / (T + P) if T + P else 100,
                                                100.0 * T / (T + N) if T + N else 100))
    print("\npages checked %d in %.0f s; counts %s" % (found["pages_checked"], seconds, json.dumps(found["counts"])))
    for page, check, bucket, other in missed:
        print("MISSED %s on %s (expected \"%s\"%s)" % (check, page, bucket,
                                                       ", reported as %s" % "/".join(other) if other else ""))
    for page, check, bucket in extra:
        print("EXTRA  %s on %s" % (check, page))
    if closed:
        print("ROBOTS a page robots.txt closes was requested: %s" % closed[:3])
    if not honest:
        print("AGENT  a request did not name site-optimization: %s" % agents)
    if args.json:
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump({"found": T, "missed": N, "extra": P, "seconds": round(seconds, 1), "by_check": {
                c: {"found": tp[c], "missed": fn[c], "extra": fp[c]} for c in sorted(set(tp) | set(fn) | set(fp))}},
                fh, indent=2)
    return 1 if (N or P or closed or not honest or code) else 0


if __name__ == "__main__":
    sys.exit(main())
