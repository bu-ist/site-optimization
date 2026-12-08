#!/usr/bin/env python3
"""Run the eval cases with and without this plugin, outside the eval sandbox, and grade them.

`claude plugin eval` runs cases in a sandbox where a shell command cannot open a connection to
127.0.0.1 and Chrome does not start, so it can run only the cases that need neither (the
accessibility-rules cases). This script runs every case the same way a person's session would:
the local test sites from tests/eval_sites.py are served on their fixed ports, and each case runs
in a headless Claude Code session that loads no user settings, once with this plugin loaded and
once without it.

It reads both case layouts in this repository:
  - evals/<skill>/<case>/: case.yaml, prompt.md and graders/*.md, as `claude plugin eval` reads
    them; files in the case's files/ folder are copied into the working folder first
  - skills/<skill>/evals/evals.json: prompt, expected_output and files; each sentence of
    expected_output is graded as one criterion, and a case whose files are not in the
    repository is skipped

Graders: `tool_used` matches a regular expression against each call's input; `regex` matches the
final answer; `llm` criteria are judged together for each run by a model that sees the final
answer and a summary of the run's tool calls. A grader marked `arm: with-only` is reported but
left out of the score, so the two arms are compared on the same criteria.

Reports the scripts write to Documents/site-optimization during the run are moved into the
output folder afterwards. This uses your Claude account; a full run costs about as much as an
hour of ordinary work.

    python3 tools/run-evals.py [--skill NAME] [--case GLOB] [--runs 1] [--jobs 3]
                               [--model sonnet] [--judge-model sonnet] [--arms with,without] [--out DIR]
"""
import argparse
import concurrent.futures
import contextlib
import fnmatch
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tests"))
sys.dont_write_bytecode = True

import eval_sites  # noqa: E402
import fixture_site  # noqa: E402

SHELL = ["Bash(python3:*)", "Bash(python:*)", "Bash(/usr/bin/python3:*)", "Bash(ls:*)"]
DOCS = os.path.join(os.path.expanduser("~"), "Documents", "site-optimization")


# --- reading cases --------------------------------------------------------------------------

def front(text):
    """(frontmatter dict, body) for the simple key: value frontmatter the case files use."""
    meta, body = {}, text
    m = re.match(r"---\n(.*?)\n---\n?(.*)", text, re.S)
    if m:
        body = m.group(2)
        for line in m.group(1).splitlines():
            if ":" not in line:
                continue
            k, v = line.split(":", 1)
            v = v.strip()
            if v.startswith('"') and v.endswith('"'):
                v = v[1:-1].replace("\\\\", "\\")
            elif v.startswith("[") and v.endswith("]"):
                v = [x.strip() for x in v[1:-1].split(",") if x.strip()]
            meta[k.strip()] = v
    return meta, body.strip()


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def case_dirs():
    out = []
    for yaml in sorted(glob.glob(os.path.join(ROOT, "evals", "*", "*", "case.yaml"))):
        d = os.path.dirname(yaml)
        meta, prompt = front(read(os.path.join(d, "prompt.md")))
        graders = []
        for g in sorted(glob.glob(os.path.join(d, "graders", "*.md"))):
            gm, body = front(read(g))
            gm["name"], gm["text"] = os.path.basename(g)[:-3], body
            graders.append(gm)
        out.append({"skill": os.path.basename(os.path.dirname(d)), "name": os.path.basename(d), "prompt": prompt,
                    "max_turns": int(meta.get("max_turns", 40)), "timeout": int(meta.get("timeout_seconds", 1800)),
                    "tools": meta.get("allowed_tools", []), "graders": graders,
                    "files": os.path.join(d, "files")})
    for path in sorted(glob.glob(os.path.join(ROOT, "skills", "*", "evals", "evals.json"))):
        skill = path.split(os.sep)[-3]
        for e in json.load(open(path, encoding="utf-8"))["evals"]:
            if e["prompt"].startswith("(deterministic)"):
                continue
            files = [os.path.join(os.path.dirname(path), f) for f in e.get("files", [])]
            sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+(?=[A-Z'\"])", e["expected_output"]) if s.strip()]
            prompt = e["prompt"]
            if files:
                # The cases were written for a chat where the file is attached; here it is in the folder.
                prompt += "\n\n(Attached: %s, in the current folder.)" % ", ".join(os.path.basename(f) for f in files)
            out.append({"skill": skill, "name": "case-%d" % e["id"], "prompt": prompt, "max_turns": 40,
                        "timeout": 1800, "tools": ["Read", "Glob", "Grep", "Skill", "Write", "Bash"],
                        "graders": [{"name": "%02d" % i, "type": "llm", "target": "both", "text": s}
                                    for i, s in enumerate(sentences, 1)],
                        "copy": files, "missing": [f for f in files if not os.path.exists(f)]})
    return out


# --- running --------------------------------------------------------------------------------

def run_arm(case, arm, model, work):
    tools = []
    for t in case["tools"]:
        tools += SHELL if t == "Bash" else [t]
    if os.path.isdir(case.get("files") or ""):
        for name in os.listdir(case["files"]):
            shutil.copy(os.path.join(case["files"], name), work)
    for f in case.get("copy", []):
        shutil.copy(f, work)
    cmd = ["claude", "-p", case["prompt"], "--max-turns", str(case["max_turns"]), "--setting-sources", "project",
           "--output-format", "stream-json", "--verbose", "--model", model, "--allowedTools"] + tools
    if arm == "with":
        cmd[1:1] = ["--plugin-dir", ROOT]
    start = time.time()
    try:
        done = subprocess.run(cmd, capture_output=True, text=True, timeout=case["timeout"], cwd=work)
        stdout, err = done.stdout, "" if done.stdout.strip() else done.stderr[:300]
    except subprocess.TimeoutExpired as e:
        stdout, err = (e.stdout or b"").decode("utf-8", "replace") if isinstance(e.stdout, bytes) else (e.stdout or ""), "timed out"
    calls, final, cost = [], "", 0.0
    results = {}
    for line in stdout.splitlines():
        try:
            e = json.loads(line)
        except ValueError:
            continue
        content = ((e.get("message") or {}).get("content")) if isinstance(e.get("message"), dict) else None
        if e.get("type") == "assistant" and isinstance(content, list):
            for p in content:
                if p.get("type") == "tool_use":
                    calls.append({"id": p.get("id"), "tool": p.get("name"), "input": p.get("input") or {}})
        elif e.get("type") == "user" and isinstance(content, list):
            for p in content:
                if p.get("type") == "tool_result":
                    c = p.get("content")
                    if isinstance(c, list):
                        c = " ".join(str(x.get("text", "")) for x in c if isinstance(x, dict))
                    results[p.get("tool_use_id")] = str(c)
        elif e.get("type") == "result":
            final, cost = e.get("result") or "", float(e.get("total_cost_usd") or 0)
    for c in calls:
        c["result"] = results.get(c["id"], "")
    created = sorted(os.path.relpath(os.path.join(r, n), work) for r, _d, ns in os.walk(work) for n in ns)
    return {"arm": arm, "calls": calls, "final": final, "cost": cost, "error": err, "files": created,
            "seconds": round(time.time() - start), "stdout": stdout}


def summary(run, limit=60000):
    parts = []
    for i, c in enumerate(run["calls"], 1):
        inp = json.dumps(c["input"])[:500]
        parts.append("[%d] %s %s\n    -> %s" % (i, c["tool"], inp, c["result"][:2000].replace("\n", "\n       ")))
    text = "\n".join(parts)
    if len(text) > limit:
        text = text[:limit // 2] + "\n... (middle of the run left out) ...\n" + text[-limit // 2:]
    return text


def judge(case, run, criteria, model):
    if not criteria:
        return {}
    listing = "\n".join("%d. %s" % (i, g["text"]) for i, g in enumerate(criteria, 1))
    prompt = (
        "You grade one run of an AI assistant against criteria. Judge only from the evidence below. "
        "A criterion about the answer is judged from FINAL ANSWER; a criterion about what was run is judged from "
        "TOOL CALLS. When the evidence does not show a criterion is met, it is not met.\n\n"
        "USER REQUEST:\n%s\n\nTOOL CALLS (input, then the start of each result):\n%s\n\nFILES IN THE WORKING FOLDER:\n%s\n\n"
        "FINAL ANSWER:\n%s\n\nCRITERIA:\n%s\n\n"
        "Reply with only a JSON array, one object per criterion in order: "
        "[{\"n\": 1, \"passed\": true, \"why\": \"one short sentence quoting the evidence\"}, ...]"
        % (case["prompt"], summary(run) or "(none)", "\n".join(run["files"][:50]) or "(none)",
           run["final"] or "(no final answer)", listing))
    cmd = ["claude", "-p", "--max-turns", "1", "--setting-sources", "project", "--output-format", "json",
           "--model", model, "--disallowedTools", "Bash", "Write", "Edit", "Read", "Glob", "Grep", "WebFetch",
           "WebSearch", "Agent", "Skill", "NotebookEdit"]
    for _attempt in range(2):
        done = subprocess.run(cmd, input=prompt, capture_output=True, text=True, timeout=600,
                              cwd=tempfile.gettempdir())
        try:
            out = json.loads(done.stdout)
            run["judge_cost"] = run.get("judge_cost", 0) + float(out.get("total_cost_usd") or 0)
            text = out.get("result") or ""
            verdicts = json.loads(text[text.index("["):text.rindex("]") + 1])
            return {criteria[v["n"] - 1]["name"]: (bool(v["passed"]), v.get("why", "")) for v in verdicts}
        except (ValueError, KeyError, IndexError, TypeError):
            continue
    return {g["name"]: (False, "the judge's reply could not be read") for g in criteria}


def grade(case, run, model):
    verdicts = {}
    for g in case["graders"]:
        kind = g.get("type")
        if kind == "tool_used":
            pat = re.compile(g.get("input_match", ""), re.S)
            hits = [c for c in run["calls"] if c["tool"] == g.get("tool")
                    and pat.search(json.dumps(c["input"]) if g.get("tool") != "Bash" else c["input"].get("command", ""))]
            verdicts[g["name"]] = (len(hits) >= int(g.get("min", 1)), "%d matching calls" % len(hits))
        elif kind == "regex":
            found = bool(re.search(g.get("pattern", ""), run["final"], re.I if "i" in g.get("flags", "") else 0))
            want = g.get("match", "contains") != "not_contains"
            verdicts[g["name"]] = (found == want, "found" if found else "not found")
    verdicts.update(judge(case, run, [g for g in case["graders"] if g.get("type") == "llm"], model))
    scored = [g for g in case["graders"] if g.get("arm") != "with-only"]
    weight = sum(float(g.get("weight", 1)) for g in scored) or 1
    score = sum(float(g.get("weight", 1)) for g in scored if verdicts.get(g["name"], (False,))[0]) / weight
    return score, verdicts


def one(case, arm, args, out):
    work = tempfile.mkdtemp(prefix="site-opt-eval-")
    try:
        run = run_arm(case, arm, args.model, work)
        score, verdicts = grade(case, run, args.judge_model)
        tag = "%s--%s--%s" % (case["skill"], case["name"], arm)
        with open(os.path.join(out, tag + ".jsonl"), "w", encoding="utf-8") as fh:
            fh.write(run.pop("stdout"))
        return dict(skill=case["skill"], case=case["name"], arm=arm, score=round(score, 3), cost=run["cost"],
                    judge_cost=run.get("judge_cost", 0), seconds=run["seconds"], error=run["error"],
                    final=run["final"], verdicts={k: list(v) for k, v in verdicts.items()})
    finally:
        shutil.rmtree(work, ignore_errors=True)


def report_folders():
    """Each run's folder under Documents/site-optimization, as <kind>/<name>, plus loose PDF reports."""
    found = set()
    if os.path.isdir(DOCS):
        for kind in os.listdir(DOCS):
            if os.path.isdir(os.path.join(DOCS, kind)):
                found.update(os.path.join(kind, n) for n in os.listdir(os.path.join(DOCS, kind)))
    return found


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--skill", action="append")
    ap.add_argument("--case", default="*")
    ap.add_argument("--runs", type=int, default=1)
    ap.add_argument("--jobs", type=int, default=3)
    ap.add_argument("--model", default="sonnet")
    ap.add_argument("--judge-model", default="sonnet")
    ap.add_argument("--arms", default="with,without")
    ap.add_argument("--out", default=os.path.join(ROOT, "evals", "results", time.strftime("%Y-%m-%dT%H-%M-%S")))
    args = ap.parse_args()
    cases = [c for c in case_dirs() if (not args.skill or c["skill"] in args.skill) and fnmatch.fnmatch(c["name"], args.case)]
    for c in cases:
        if c.get("missing"):
            print("skip %s/%s: needs %s" % (c["skill"], c["name"], ", ".join(os.path.basename(f) for f in c["missing"])))
    cases = [c for c in cases if not c.get("missing")]
    os.makedirs(args.out, exist_ok=True)
    before = report_folders()
    flags = os.environ.get("SITE_OPTIMIZATION_CHROME_FLAGS", "")
    if fixture_site.OFFLINE_FLAG not in flags:
        os.environ["SITE_OPTIMIZATION_CHROME_FLAGS"] = (flags + " " + fixture_site.OFFLINE_FLAG).strip()
    jobs = [(c, arm) for c in cases for arm in args.arms.split(",") for _ in range(args.runs)]
    print("%d runs of %d cases; results in %s" % (len(jobs), len(cases), args.out), flush=True)
    rows = []
    needs_sites = any("127.0.0.1:180" in c["prompt"] for c in cases)
    with tempfile.TemporaryDirectory() as tmp, (eval_sites.serve_all(tmp) if needs_sites else contextlib.nullcontext()):
        with concurrent.futures.ThreadPoolExecutor(args.jobs) as pool:
            futs = [pool.submit(one, c, arm, args, args.out) for c, arm in jobs]
            for f in concurrent.futures.as_completed(futs):
                r = f.result()
                rows.append(r)
                print("%-20s %-28s %-8s %.2f  $%.2f  %ds %s" % (r["skill"], r["case"], r["arm"], r["score"], r["cost"],
                                                               r["seconds"], r["error"]), flush=True)
    for rel in sorted(report_folders() - before):
        os.makedirs(os.path.dirname(os.path.join(args.out, "documents", rel)), exist_ok=True)
        shutil.move(os.path.join(DOCS, rel), os.path.join(args.out, "documents", rel))
    rows.sort(key=lambda r: (r["skill"], r["case"], r["arm"]))
    with open(os.path.join(args.out, "results.json"), "w", encoding="utf-8") as fh:
        json.dump(rows, fh, indent=1)
    print("\n%-20s %-28s %6s %6s %6s" % ("skill", "case", "with", "w/out", "delta"))
    by = {}
    for r in rows:
        by.setdefault((r["skill"], r["case"]), {}).setdefault(r["arm"], []).append(r["score"])
    for (s, c), arms in sorted(by.items()):
        w = sum(arms.get("with", [0])) / max(1, len(arms.get("with", [])))
        o = sum(arms.get("without", [0])) / max(1, len(arms.get("without", [])))
        print("%-20s %-28s %6.2f %6.2f %+6.2f" % (s, c, w, o, w - o))
    total = sum(r["cost"] + r["judge_cost"] for r in rows)
    print("\nabout $%.2f in all; transcripts and results.json in %s" % (total, args.out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
