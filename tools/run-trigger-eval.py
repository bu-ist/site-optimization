#!/usr/bin/env python3
"""Which skill does Claude pick for each request in tests/triggering/queries.json?

Each request runs in its own headless Claude Code session that loads this plugin and no user
settings, with tools that could act on anything turned off, and stops after Claude's first
turn. The skill named in that turn's first Skill call is the answer. This uses your Claude
account and costs a little for every request.

The same request does not always get the same answer, so each one is asked several times
(--tries, 3 unless you say otherwise) and counts as right when more than half of its tries
reach the expected skill. A request that missed on any try is listed with its count.

    python3 tools/run-trigger-eval.py [--model sonnet] [--jobs 4] [--tries 3] [--only SKILL] [--json FILE]

Exits 1 when any request is wrong or could not be run.
"""
import argparse
import collections
import concurrent.futures
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OFF = ["Bash", "Write", "Edit", "WebFetch", "WebSearch", "Agent", "NotebookEdit"]


def ask(query, model, cwd):
    cmd = ["claude", "-p", query, "--max-turns", "1", "--setting-sources", "project", "--plugin-dir", ROOT,
           "--output-format", "stream-json", "--verbose", "--disallowedTools"] + OFF
    if model:
        cmd += ["--model", model]
    try:
        run = subprocess.run(cmd, capture_output=True, text=True, timeout=180, cwd=cwd)
    except subprocess.TimeoutExpired:
        return {"skill": None, "first_tool": "", "error": "timed out", "cost": 0}
    skill, first, cost, error = None, "", 0, ""
    for line in run.stdout.splitlines():
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if e.get("type") == "assistant" and skill is None:
            for part in (e.get("message") or {}).get("content") or []:
                if part.get("type") == "tool_use":
                    first = first or part.get("name") or ""
                    if part.get("name") == "Skill":
                        skill = str((part.get("input") or {}).get("skill", "")).split(":")[-1]
                        break
        elif e.get("type") == "result":
            cost = e.get("total_cost_usd") or 0
            if e.get("is_error") and e.get("subtype") != "error_max_turns":
                error = str(e.get("result") or e.get("subtype"))[:200]
    if not run.stdout.strip():
        error = (run.stderr or "no output")[:200]
    return {"skill": skill, "first_tool": first, "error": error, "cost": cost}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="sonnet")
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--tries", type=int, default=3, help="how many times to ask each request (default 3)")
    ap.add_argument("--only", help="run only the requests expected to reach this skill (or 'none')")
    ap.add_argument("--json", help="write every result here")
    args = ap.parse_args()
    with open(os.path.join(ROOT, "tests", "triggering", "queries.json"), encoding="utf-8") as fh:
        queries = json.load(fh)["queries"]
    if args.only:
        want = None if args.only == "none" else args.only
        queries = [q for q in queries if q["expect"] == want]
    tries = max(1, args.tries)
    with tempfile.TemporaryDirectory() as cwd:
        with concurrent.futures.ThreadPoolExecutor(args.jobs) as pool:
            flat = list(pool.map(lambda q: ask(q["q"], args.model, cwd), [q for q in queries for _ in range(tries)]))
    results = [flat[i * tries:(i + 1) * tries] for i in range(len(queries))]
    wrong, unsteady, errors, cost = [], [], [], 0.0
    tally = collections.defaultdict(lambda: [0, 0])
    for q, runs in zip(queries, results):
        cost += sum(r["cost"] for r in runs)
        failed = [r for r in runs if r["error"]]
        if failed:
            errors.append((q, failed[0]))
            tally[q["expect"] or "(none)"][1] += 1
            continue
        accept = q.get("accept") or [q["expect"]]
        misses = [r for r in runs if r["skill"] not in accept]
        ok = len(misses) * 2 < tries
        tally[q["expect"] or "(none)"][0 if ok else 1] += 1
        if misses:
            (unsteady if ok else wrong).append((q, misses))
    for name in sorted(tally):
        print("%-22s %2d right  %2d wrong" % (name, tally[name][0], tally[name][1]))

    def went(r):
        return r["skill"] or ("no skill (first tool: %s)" % r["first_tool"] if r["first_tool"] else "no skill")

    for label, group in (("wrong", wrong), ("right, with a miss", unsteady)):
        for q, misses in group:
            places = ", ".join(sorted({went(r) for r in misses}))
            print("\n%s: %d of %d tries reached %s; the rest went to %s:\n  %s" % (
                label, tries - len(misses), tries, q["expect"] or "no skill", places, q["q"][:160]))
    for q, r in errors:
        print("\ndid not run (%s):\n  %s" % (r["error"], q["q"][:160]))
    print("\n%d requests, %d tries each, model %s, about $%.2f" % (len(queries), tries, args.model, cost))
    if args.json:
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump([dict(q, got=[r["skill"] for r in runs], errors=[r["error"] for r in runs if r["error"]])
                       for q, runs in zip(queries, results)], fh, indent=1)
    return 1 if wrong or errors else 0


if __name__ == "__main__":
    sys.exit(main())
