from __future__ import annotations

import argparse
import json
import random
import statistics
import sys
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from probe_compaction import MODEL, ROOT, RUN, View, Edit, normalize, api_key, chat, flatten, is_hidden, load_sweagent, probe_prompt, score_recall, span, text_of
from sweagent.agent.history_processors import BudgetTruncate, head_indices, entry_size

BUDGETS = (16000, 32000, 64000, 128000)
SOURCES = ("full", "truncate", "valid_views", "summarize")
OUT = ROOT / "e2e/compaction"


def body_chars(prefix) -> int:
    head = head_indices(prefix)
    return sum(entry_size(e) for i, e in enumerate(prefix) if i not in head)


def points(arm, iid, rng, per_task):
    traj_path = RUN / arm / iid / f"{iid}.traj"
    if not traj_path.exists():
        return None, []
    history = json.loads(traj_path.read_text())["history"]
    a_idx = [i for i, m in enumerate(history) if m["role"] == "assistant" and not m.get("is_demo")]
    traj = load_sweagent(traj_path)
    views = [r for r in traj.records if isinstance(r, View) and r.source == "editor" and len(r.lines) >= 20]
    edits = [r for r in traj.records if isinstance(r, Edit)]
    steps = list(range(6, min(len(a_idx), traj.steps) + 1))
    rng.shuffle(steps)
    out, used = [], set()
    for s in steps:
        n = a_idx[s - 1]
        prefix = history[:n]
        small = BudgetTruncate(max_chars=BUDGETS[0])(prefix)
        valid = [v for v in views if v.step < s and (v.path, v.step) not in used
                 and not any(e.path in (v.path, "*") and v.step < e.step < s for e in edits)]
        cands = [v for v in valid if is_hidden(small, text_of(history[a_idx[v.step - 1] + 1]))]
        if cands:
            v = rng.choice(cands)
            used.add((v.path, v.step))
            obs = text_of(history[a_idx[v.step - 1] + 1])
            age = sum(entry_size(e) for e in history[a_idx[v.step - 1] + 2:n])
            out.append((s, n, v, obs, age))
        if len(out) >= per_task:
            break
    return history, out


def collect(args, out_path) -> None:
    rng = random.Random(329)
    tasks = json.loads((OUT / "tasks_compaction.json").read_text())["tasks"][:10]
    jobs = []
    for iid in tasks:
        for arm in SOURCES:
            history, pts = points(arm, iid, rng, args.per_task)
            for s, n, v, obs, age in pts:
                prefix = history[:n]
                total = body_chars(prefix)
                sp = span(v)
                truth = {k: v.lines[k] for k in range(sp[0], sp[1] + 1) if k in v.lines}
                conds = [("full", prefix)] + [(f"trunc_{b // 1000}k", BudgetTruncate(max_chars=b)(prefix)) for b in BUDGETS if b < total]
                for cond, msgs in conds:
                    jobs.append({"iid": iid, "src": arm, "step": s, "cond": cond, "path": v.path, "span": sp, "truth": truth,
                                 "hidden": is_hidden(msgs, obs), "age_chars": age, "history_chars": total,
                                 "messages": flatten(msgs) + [{"role": "user", "content": probe_prompt(v.path, sp)}]})
    n_points = len({(j["iid"], j["src"], j["step"]) for j in jobs})
    print(f"{n_points} points, {len(jobs)} probes; median prompt chars "
          f"{statistics.median(sum(len(m['content']) for m in j['messages']) for j in jobs):,.0f}", flush=True)
    if args.dry:
        from collections import Counter
        print(Counter((j["cond"], j["hidden"]) for j in jobs), sum(sum(len(m["content"]) for m in j["messages"]) for j in jobs) / 4 / 1e6, "M tokens")
        raise SystemExit
    keyf = lambda j: (j["iid"], j["src"], j["step"], j["cond"])
    done = {keyf(r) for r in map(json.loads, out_path.read_text().splitlines())} if out_path.exists() else set()
    key, lock, spent = api_key(), threading.Lock(), [0.0]

    def run(j):
        if spent[0] > args.budget or keyf(j) in done:
            return
        r = chat(j["messages"], MODEL, temperature=0, max_tokens=900, key=key)
        row = {k: j[k] for k in ("iid", "src", "step", "cond", "path", "span", "hidden", "age_chars", "history_chars")}
        row |= {"score": score_recall(normalize(r["text"]), j["truth"], tuple(j["span"])), "cost_usd": r["cost_usd"], "text": r["text"]}
        with lock:
            spent[0] += r["cost_usd"] or 0
            with out_path.open("a") as f:
                f.write(json.dumps(row) + "\n")

    with ThreadPoolExecutor(4) as pool:
        for fut in as_completed([pool.submit(run, j) for j in jobs]):
            fut.result()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--budget", type=float, default=6.0)
    ap.add_argument("--per-task", type=int, default=2)
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--offline", action="store_true")
    args = ap.parse_args()
    out_path = OUT / "probe_sweep_runs_gpt41.jsonl"
    if not args.offline:
        collect(args, out_path)
    rows = [json.loads(l) for l in out_path.read_text().splitlines()]

    def agg(rs):
        rec = [x["score"]["exact_nonblank_rate"] for x in rs if x["score"]["exact_nonblank_rate"] is not None]
        conf = [x["score"]["confidence"] for x in rs if isinstance(x["score"]["confidence"], (int, float))]
        again = [x["score"]["would_view_again"] for x in rs if isinstance(x["score"]["would_view_again"], bool)]
        over = [x for x in rs if isinstance(x["score"]["confidence"], (int, float)) and x["score"]["exact_nonblank_rate"] is not None
                and x["score"]["confidence"] >= 70 and x["score"]["exact_nonblank_rate"] < 0.5]
        return {"n": len(rs), "recall": statistics.mean(rec) if rec else None, "confidence": statistics.mean(conf) if conf else None,
                "would_view_again": sum(again) / len(again) if again else None, "overconfident_share": len(over) / len(rs) if rs else None}

    res = {"by_condition": {}, "by_condition_hidden": {}, "visible_by_age": {}}
    for cond in ["full"] + [f"trunc_{b // 1000}k" for b in BUDGETS]:
        rs = [r for r in rows if r["cond"] == cond]
        res["by_condition"][cond] = agg(rs) | {"hidden_share": sum(r["hidden"] for r in rs) / len(rs) if rs else None}
        for h in (True, False):
            res["by_condition_hidden"][f"{cond}/{'hidden' if h else 'visible'}"] = agg([r for r in rs if r["hidden"] == h])
    vis = [r for r in rows if not r["hidden"]]
    for lo, hi in ((0, 16000), (16000, 32000), (32000, 64000), (64000, 10 ** 9)):
        res["visible_by_age"][f"{lo // 1000}-{hi // 1000 if hi < 10 ** 9 else 'inf'}k"] = agg([r for r in vis if lo <= r["age_chars"] < hi])
    res["hidden_all"], res["visible_all"] = agg([r for r in rows if r["hidden"]]), agg(vis)
    res["points"], res["cost_usd"] = len({(r["iid"], r["src"], r["step"]) for r in rows}), sum(r["cost_usd"] or 0 for r in rows)
    (OUT / "probe_sweep_summary_gpt41.json").write_text(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
