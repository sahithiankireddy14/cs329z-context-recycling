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
from analyze_compaction import arm_config
from probe_compaction import MODEL, ROOT, View, head_indices, api_key, chat, flatten, load_sweagent, text_of
from probe_current_harness import anchor_prompt, anchor_setup, score_anchor, span_of, states
from sweagent.agent.history_processors import BudgetSummarizeKeepViews, BudgetTruncate, BudgetValidViews, _get_content_text

OUT = ROOT / "e2e/compaction"
ROOTS = ("gpt41", "gpt41_64k")


def prompt_at(root, arm, iid, history, n):
    prefix = history[:n]
    cfg = arm_config(arm)
    if not cfg:
        return prefix
    if cfg["type"] in ("budget_truncate", "budget_valid_views"):
        cls = BudgetTruncate if cfg["type"] == "budget_truncate" else BudgetValidViews
        return cls(max_chars=cfg["max_chars"])(prefix)
    log = ROOT / "e2e/compaction/runs" / root / arm / f"{iid}.compaction.jsonl"
    if not log.exists():
        return prefix
    recs = [json.loads(l) for l in log.read_text().splitlines()]
    summaries = [r["summary"] for r in recs if r["event"] == "summary"]
    cuts = [r for r in recs if r["event"] == "cut"]
    active = [(i, c) for i, c in enumerate(cuts) if c["history_len"] <= n]
    if not active:
        return prefix
    i, c = active[-1]
    head = [prefix[j] for j in sorted(head_indices(prefix))]
    out = head + [{"role": "user", "content": "Summary of your earlier steps (older messages were removed to save context):\n" + summaries[i]}]
    if cfg["type"] == "budget_summarize_views":
        keeper = BudgetSummarizeKeepViews(**{k: v for k, v in cfg.items() if k != "type"})
        kept = keeper.kept_views(prefix, c["upto"])
        if kept:
            block = "Current contents of files you viewed earlier (unchanged since; shown again because the original outputs were summarized):\n\n"
            block += "\n\n".join((_get_content_text(prefix[k]) or "").replace("\r\n", "\n") for k in kept)
            out.append({"role": "user", "content": block})
    return out + prefix[c["upto"]:]


def cases_for(root, arm, iid, rng, per_traj):
    path = ROOT / "e2e/compaction/runs" / root / arm / iid / f"{iid}.traj"
    if not path.exists():
        return []
    history = json.loads(path.read_text())["history"]
    a_idx = [i for i, m in enumerate(history) if m["role"] == "assistant" and not m.get("is_demo")]
    traj = load_sweagent(path)
    views = [r for r in traj.records if isinstance(r, View)]
    found = []
    for rec, seen, ranges in states(traj):
        prior = seen.get(rec.path, {})
        if len(rec.lines) < 10 or not all(k in prior and prior[k][0] == t for k, t in rec.lines.items()):
            continue
        if (min(rec.lines), max(rec.lines)) in ranges.get(rec.path, []) or rec.step > len(a_idx):
            continue
        n = a_idx[rec.step - 1]
        prompt = prompt_at(root, arm, iid, history, n)
        texts = {text_of(m) for m in prompt}
        visible = lambda s: s <= len(a_idx) and text_of(history[a_idx[s - 1] + 1]) in texts
        src_steps = {prior[k][1] for k in rec.lines}
        if not all(visible(s) for s in src_steps):
            continue
        distance = rec.step - max(src_steps)
        span = span_of(rec.lines)
        truth = {k: rec.lines[k] for k in range(span[0], span[1] + 1) if k in rec.lines}
        later = [v for v in views if v.step >= rec.step]
        options = []
        for p, lines in seen.items():
            by_step = {}
            for k, (t, s) in lines.items():
                by_step.setdefault(s, {})[k] = t
            for s, block in by_step.items():
                if len(block) < 10 or s >= rec.step or not visible(s):
                    continue
                cspan = span_of(block)
                if p == rec.path and not (cspan[1] < span[0] or cspan[0] > span[1]):
                    continue
                if any(v.path == p and any(cspan[0] <= k <= cspan[1] for k in v.lines) for v in later):
                    continue
                options.append((abs((rec.step - s) - distance), p, s, cspan, block))
        if not options:
            continue
        options.sort(key=lambda o: o[0])
        _, cpath, cstep, cspan, block = options[0]
        found.append({"root": root, "arm": arm, "instance_id": iid, "step": rec.step, "n": n,
                      "case": {"path": rec.path, "span": span, "truth": truth, "distance": distance, "command": rec.command},
                      "control": {"path": cpath, "span": cspan, "distance": rec.step - cstep,
                                  "truth": {k: block[k] for k in range(cspan[0], cspan[1] + 1) if k in block}},
                      "history": history})
    rng.shuffle(found)
    return found[:per_traj]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--budget", type=float, default=5.0)
    ap.add_argument("--per-traj", type=int, default=2)
    ap.add_argument("--dry", action="store_true")
    args = ap.parse_args()
    rng = random.Random(329)
    cases = []
    for root in ROOTS:
        for arm_dir in sorted((ROOT / "e2e/compaction/runs" / root).iterdir()):
            if not arm_dir.is_dir() or arm_dir.name.startswith("_"):
                continue
            for traj_dir in sorted(p for p in arm_dir.iterdir() if p.is_dir()):
                cases += cases_for(root, arm_dir.name, traj_dir.name, rng, args.per_traj)
    usable = [c for c in cases if anchor_setup(c["case"]["truth"]) and anchor_setup(c["control"]["truth"])]
    print(f"{len(cases)} zoom-in cases with a visible source and a control; {len(usable)} usable for the anchor probe; "
          f"from {len({(c['root'], c['arm'], c['instance_id']) for c in usable})} trajectories", flush=True)
    if args.dry:
        from collections import Counter
        print(Counter(f"{c['root']}/{c['arm']}" for c in usable), Counter(c["case"]["distance"] <= 5 for c in usable))
        return
    runs = OUT / "probe_zoomins_runs_gpt41.jsonl"
    keyf = lambda c, which: f"{c['root']}/{c['arm']}/{c['instance_id']}/{c['step']}/{which}"
    rows = [json.loads(l) for l in runs.read_text().splitlines()] if runs.exists() else []
    done = {r["key"] for r in rows}
    key, lock, spent = api_key(), threading.Lock(), [sum(r.get("cost_usd") or 0 for r in rows)]
    jobs = [(c, w) for c in usable for w in ("case", "control") if keyf(c, w) not in done]

    def run(job):
        c, which = job
        if spent[0] > args.budget:
            return None
        probe = c[which]
        anchor, expected = anchor_setup(probe["truth"])
        msgs = flatten(prompt_at(c["root"], c["arm"], c["instance_id"], c["history"], c["n"]))
        msgs.append({"role": "user", "content": anchor_prompt(probe["path"], anchor, len(expected))})
        r = chat(msgs, MODEL, temperature=0, max_tokens=1200, key=key)
        row = {"key": keyf(c, which), "pair": keyf(c, ""), "which": which, "root": c["root"], "arm": c["arm"], "instance_id": c["instance_id"],
               "step": c["step"], "path": probe["path"], "distance": probe["distance"], "score": score_anchor(r["text"], expected),
               "cost_usd": r["cost_usd"], "text": r["text"]}
        with lock:
            spent[0] += r["cost_usd"] or 0
            with runs.open("a") as f:
                f.write(json.dumps(row) + "\n")
        return row

    with ThreadPoolExecutor(4) as pool:
        for fut in as_completed([pool.submit(run, j) for j in jobs]):
            try:
                r = fut.result()
                if r:
                    rows.append(r)
            except Exception as e:
                print("  error:", str(e)[:200], flush=True)

    def agg(rs):
        rec = [r["score"]["exact_nonblank_rate"] for r in rs if r["score"]["exact_nonblank_rate"] is not None]
        conf = [r["score"]["confidence"] for r in rs if isinstance(r["score"]["confidence"], (int, float))]
        again = [r["score"]["would_view_again"] for r in rs if isinstance(r["score"]["would_view_again"], bool)]
        reasons = {}
        for r in rs:
            reasons[str(r["score"]["reason"])] = reasons.get(str(r["score"]["reason"]), 0) + 1
        return {"n": len(rs), "recall": statistics.mean(rec) if rec else None, "share_perfect": sum(x == 1 for x in rec) / len(rec) if rec else None,
                "confidence": statistics.mean(conf) if conf else None, "would_view_again": sum(again) / len(again) if again else None, "reasons": reasons}

    pairs = {}
    for r in rows:
        pairs.setdefault(r["pair"], {})[r["which"]] = r
    full = [p for p in pairs.values() if "case" in p and "control" in p]
    res = {"pairs": len(full), "case": agg([p["case"] for p in full]), "control": agg([p["control"] for p in full]),
           "full_history_arm_only": {w: agg([p[w] for p in full if p["case"]["arm"] == "full"]) for w in ("case", "control")},
           "cost_usd": sum(r.get("cost_usd") or 0 for r in rows)}
    (OUT / "probe_zoomins_summary_gpt41.json").write_text(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
