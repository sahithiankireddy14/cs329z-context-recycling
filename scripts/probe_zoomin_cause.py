from __future__ import annotations

import argparse
import copy
import json
import re
import statistics
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
from context_recycling.current_harnesses import bash_edits, normalize
from probe_current_harness import BASH_TOOL, MODEL, OUT, history_before
from run_replay_experiments import ENDPOINT, api_key

CONDITIONS = ("original", "line_edit", "reminder")
LINE_EDIT_DOC = """

## Additional helper (installed in this environment)

`edit_lines FILE START END` replaces lines START through END (1-based, inclusive) of FILE with the text read from stdin. You do not need to reproduce the old text; use line numbers from file views you have already seen. Example:

```bash
edit_lines src/module.py 40 42 <<'EOF'
    if value is None:
        return default
EOF
```
"""
READ_RE = re.compile(r"\b(sed\s+-n|cat|nl|head|tail|less|more|awk)\b")
SEARCH_RE = re.compile(r"\b(grep|rg)\b")


def condition_messages(case: dict, cond: str) -> list[dict]:
    msgs = copy.deepcopy(history_before(case["file"], case["step"]))
    if cond == "line_edit":
        msgs[0]["content"] += LINE_EDIT_DOC
    elif cond == "reminder":
        lo, hi = min(case["case"]["truth"], key=int), max(case["case"]["truth"], key=int)
        msgs[-1]["content"] += (f"\n\n[Harness note: the current contents of {case['case']['path']} lines {lo}-{hi} are already "
                                "shown earlier in this conversation, and the file has not been modified since.]")
    return msgs


def call(messages, key, retries=5):
    body = json.dumps({"model": MODEL, "messages": messages, "tools": BASH_TOOL, "tool_choice": "auto",
                       "temperature": 0, "max_tokens": 1500, "usage": {"include": True}}).encode()
    for attempt in range(retries):
        req = urllib.request.Request(ENDPOINT, data=body, method="POST",
                                     headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=300) as r:
                payload = json.load(r)
            if "choices" not in payload:
                raise RuntimeError(str(payload)[:300])
            msg = payload["choices"][0]["message"]
            cmds = []
            for tc in msg.get("tool_calls") or []:
                try:
                    cmds.append(json.loads(tc["function"]["arguments"]).get("command", ""))
                except (json.JSONDecodeError, KeyError):
                    cmds.append(tc.get("function", {}).get("arguments", ""))
            return {"text": msg.get("content") or "", "commands": cmds, "cost_usd": payload.get("usage", {}).get("cost")}
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, RuntimeError) as e:
            detail = e.read().decode(errors="replace")[:300] if isinstance(e, urllib.error.HTTPError) else str(e)
            if attempt == retries - 1:
                raise RuntimeError(detail) from e
            time.sleep(2 ** attempt + 1)


def classify(command: str, path: str) -> str:
    if not command:
        return "no_command"
    base = path.rsplit("/", 1)[-1]
    if "edit_lines" in command and base in command:
        return "edit_target"
    edited = [normalize(p) for p in bash_edits(command)]
    if any(p == path or p.endswith("/" + base) or p == "*" for p in edited) or ("sed -i" in command and base in command):
        return "edit_target"
    if base in command and READ_RE.search(command):
        return "view_target"
    if base in command and SEARCH_RE.search(command):
        return "search_target"
    if READ_RE.search(command) and not edited and "python" not in command:
        return "view_other"
    return "other"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--budget", type=float, default=15.0)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--offline", action="store_true")
    args = ap.parse_args()
    if args.offline:
        archive = ROOT / "artifacts/final/current_harnesses"
        OUT.mkdir(parents=True, exist_ok=True)
        cases = json.loads((archive / "probe_cases.json").read_text())
        rows = [json.loads(line) for line in (archive / "zoomin_cause_runs.jsonl").read_text().splitlines()]
        summarize(rows, len(cases))
        return
    cases = json.loads((OUT / "probe_cases.json").read_text())
    runs = OUT / "zoomin_cause_runs.jsonl"
    rows = [json.loads(l) for l in runs.read_text().splitlines()] if runs.exists() else []
    done = {(r["case_index"], r["cond"]) for r in rows}
    key, lock, spent = api_key(), threading.Lock(), [sum(r.get("cost_usd") or 0 for r in rows)]
    jobs = [(i, c) for c in CONDITIONS for i in range(len(cases)) if (i, c) not in done]

    def run(job):
        i, cond = job
        if spent[0] > args.budget:
            return None
        case = cases[i]
        res = call(condition_messages(case, cond), key)
        first = res["commands"][0] if res["commands"] else ""
        row = {"case_index": i, "cond": cond, "instance_id": case["instance_id"], "step": case["step"], "path": case["case"]["path"],
               "original_command": case["case"]["command"], "command": first, "action": classify(first, case["case"]["path"]),
               "text": res["text"][:2000], "cost_usd": res["cost_usd"]}
        with lock:
            spent[0] += res["cost_usd"] or 0
            with runs.open("a") as f:
                f.write(json.dumps(row) + "\n")
        return row

    with ThreadPoolExecutor(args.workers) as pool:
        for fut in as_completed([pool.submit(run, j) for j in jobs]):
            try:
                r = fut.result()
                if r:
                    rows.append(r)
                    print(f"  {len(rows)} {r['cond']:9s} {r['action']:12s} ${spent[0]:.2f}  {r['command'][:90]!r}", flush=True)
            except Exception as e:
                print("  error:", str(e)[:200], flush=True)
    summarize(rows, len(cases))


def summarize(rows, n_cases):
    by = {}
    for r in rows:
        by.setdefault(r["case_index"], {})[r["cond"]] = r
    full = [v for v in by.values() if all(c in v for c in CONDITIONS)]
    out = {"cases_all_conditions": len(full), "cost_usd": sum(r.get("cost_usd") or 0 for r in rows), "by_condition": {}, "runs_by_condition": {}}
    for c in CONDITIONS:
        acts = [r["action"] for r in rows if r["cond"] == c]
        out["runs_by_condition"][c] = {"runs": len(acts), "reread_target": acts.count("view_target")}
    for c in CONDITIONS:
        acts = [v[c]["action"] for v in full]
        out["by_condition"][c] = {a: acts.count(a) for a in sorted(set(acts))} | {"reread_share": acts.count("view_target") / len(acts) if acts else None}
    import math

    def sign(a, b):
        n = a + b
        return 1.0 if n == 0 else min(1.0, 2 * sum(math.comb(n, i) for i in range(min(a, b) + 1)) / 2 ** n)
    for c in CONDITIONS[1:]:
        stop = sum(v["original"]["action"] == "view_target" and v[c]["action"] != "view_target" for v in full)
        start = sum(v["original"]["action"] != "view_target" and v[c]["action"] == "view_target" for v in full)
        out[f"{c}_vs_original"] = {"stopped_rereading": stop, "started_rereading": start, "sign_test_p": sign(stop, start),
                                   "used_edit_lines": sum("edit_lines" in v[c]["command"] for v in full) if c == "line_edit" else None}
    (OUT / "zoomin_cause_summary.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
