from __future__ import annotations

import argparse
import json
import random
import statistics
import sys
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "external/SWE-agent"))
from context_recycling.current_harnesses import Edit, View, load_sweagent
from context_recycling.replay import probe_prompt, score_recall
from run_replay_experiments import api_key, chat
from sweagent.agent.history_processors import BudgetTruncate, BudgetValidViews, head_indices

RUN = ROOT / "e2e/compaction/runs/gpt41"
OUT = ROOT / "e2e/compaction"
MODEL = "openai/gpt-4.1"


def text_of(e) -> str:
    c = e["content"]
    return c if isinstance(c, str) else "".join(x.get("text", "") for x in c if isinstance(x, dict))


def processed(arm, iid, history, n):
    prefix = history[:n]
    if arm == "full":
        return prefix
    if arm in ("truncate", "valid_views"):
        return {"truncate": BudgetTruncate(max_chars=32000), "valid_views": BudgetValidViews(max_chars=32000)}[arm](prefix)
    log_path = RUN / arm / f"{iid}.compaction.jsonl"
    if not log_path.exists():
        return prefix
    logs = [json.loads(l) for l in log_path.read_text().splitlines()]
    summaries = [l["summary"] for l in logs if l["event"] == "summary"]
    cuts = [l for l in logs if l["event"] == "cut"]
    active = [(i, c) for i, c in enumerate(cuts) if c["history_len"] <= n]
    if not active:
        return prefix
    i, c = active[-1]
    head = [prefix[j] for j in sorted(head_indices(prefix))]
    return head + [{"role": "user", "content": "Summary of your earlier steps (older messages were removed to save context):\n" + summaries[i]}] + prefix[c["upto"]:]


def flatten(msgs) -> list[dict]:
    out = []
    for m in msgs:
        role = m["role"]
        if role == "assistant":
            content = (text_of(m) + f"\n\n[tool call] {m.get('action', '')}").strip()
            out.append({"role": "assistant", "content": content})
        elif role == "system":
            out.append({"role": "system", "content": text_of(m)})
        else:
            if out and out[-1]["role"] == "user":
                out[-1]["content"] += "\n\n" + text_of(m)
            else:
                out.append({"role": "user", "content": text_of(m)})
    return out


def is_hidden(msgs_processed, obs_text: str) -> bool:
    return not any(text_of(m) == obs_text for m in msgs_processed)


def points(arm, iid, rng, per_task=3):
    traj_path = RUN / arm / iid / f"{iid}.traj"
    payload = json.loads(traj_path.read_text())
    history = payload["history"]
    a_idx = [i for i, m in enumerate(history) if m["role"] == "assistant" and not m.get("is_demo")]
    traj = load_sweagent(traj_path)
    views = [r for r in traj.records if isinstance(r, View) and r.source == "editor" and len(r.lines) >= 20]
    edits = [r for r in traj.records if isinstance(r, Edit)]
    steps = list(range(6, min(len(a_idx), traj.steps) + 1))
    rng.shuffle(steps)
    out = []
    for s in steps:
        n = a_idx[s - 1]
        proc = processed(arm, iid, history, n)
        valid = [v for v in views if v.step < s and not any(e.path in (v.path, "*") and v.step < e.step < s for e in edits)]
        hid, vis = [], []
        for v in valid:
            obs = text_of(history[a_idx[v.step - 1] + 1])
            (hid if is_hidden(proc, obs) else vis).append(v)
        if hid and vis:
            out.append((s, n, rng.choice(hid), rng.choice(vis)))
        if len(out) >= per_task:
            break
    return history, out


def normalize(text: str) -> str:
    import re
    return re.sub(r"^(\s*\d+)\t", r"\1:", text or "", flags=re.M)


def span(v):
    nums = sorted(v.lines)
    start = nums[(len(nums) - 20) // 2]
    return start, start + 19


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--budget", type=float, default=6.0)
    ap.add_argument("--per-task", type=int, default=3)
    args = ap.parse_args()
    rng = random.Random(329)
    summary = json.loads((OUT / "summary_gpt41.json").read_text())
    jobs = []
    for iid in summary["per_task"]:
        for arm in ("truncate", "valid_views", "summarize"):
            history, pts = points(arm, iid, rng, args.per_task)
            for s, n, hid, vis in pts:
                prompt = flatten(processed(arm, iid, history, n))
                for cond, v in (("hidden", hid), ("visible", vis)):
                    sp = span(v)
                    jobs.append({"iid": iid, "arm": arm, "step": s, "cond": cond, "path": v.path, "span": sp,
                                 "truth": {k: v.lines[k] for k in range(sp[0], sp[1] + 1) if k in v.lines},
                                 "messages": prompt + [{"role": "user", "content": probe_prompt(v.path, sp)}]})
    print(f"{len(jobs)} probes; median prompt chars {statistics.median(sum(len(m['content']) for m in j['messages']) for j in jobs):,.0f}")
    out_path = OUT / "probe_runs_gpt41.jsonl"
    done = {(r["iid"], r["arm"], r["step"], r["cond"]) for r in map(json.loads, out_path.read_text().splitlines())} if out_path.exists() else set()
    key, lock, spent = api_key(), threading.Lock(), [0.0]

    def run(j):
        if spent[0] > args.budget or (j["iid"], j["arm"], j["step"], j["cond"]) in done:
            return
        r = chat(j["messages"], MODEL, temperature=0, max_tokens=900, key=key)
        sc = score_recall(normalize(r["text"]), j["truth"], tuple(j["span"]))
        row = {k: j[k] for k in ("iid", "arm", "step", "cond", "path", "span")} | {"score": sc, "cost_usd": r["cost_usd"], "text": r["text"]}
        with lock:
            spent[0] += r["cost_usd"] or 0
            with out_path.open("a") as f:
                f.write(json.dumps(row) + "\n")

    with ThreadPoolExecutor(4) as pool:
        for fut in as_completed([pool.submit(run, j) for j in jobs]):
            fut.result()
    rows = [json.loads(l) for l in out_path.read_text().splitlines()]
    by_key = {(j["iid"], j["arm"], j["step"], j["cond"]): j for j in jobs}
    for r in rows:
        j = by_key.get((r["iid"], r["arm"], r["step"], r["cond"]))
        if j:
            r["score"] = score_recall(normalize(r["text"]), j["truth"], tuple(j["span"]))
    out_path.write_text("".join(json.dumps(r) + "\n" for r in rows))
    res = {}
    for arm in ("truncate", "valid_views", "summarize"):
        for cond in ("hidden", "visible"):
            rs = [r["score"] for r in rows if r["arm"] == arm and r["cond"] == cond]
            rec = [x["exact_nonblank_rate"] for x in rs if x["exact_nonblank_rate"] is not None]
            conf = [x["confidence"] for x in rs if isinstance(x["confidence"], (int, float))]
            again = [x["would_view_again"] for x in rs if isinstance(x["would_view_again"], bool)]
            over = [1 for x in rs if isinstance(x["confidence"], (int, float)) and x["exact_nonblank_rate"] is not None
                    and x["confidence"] >= 70 and x["exact_nonblank_rate"] < 0.5]
            res[f"{arm}/{cond}"] = {"n": len(rs), "recall": statistics.mean(rec) if rec else None,
                                    "confidence": statistics.mean(conf) if conf else None,
                                    "would_view_again": sum(again) / len(again) if again else None,
                                    "overconfident_share": len(over) / len(rs) if rs else None}
    res["cost_usd"] = sum(r["cost_usd"] or 0 for r in rows)
    (OUT / "probe_summary_gpt41.json").write_text(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
