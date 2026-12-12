from __future__ import annotations

import argparse
import glob
import gzip
import json
import math
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from context_recycling.replay import (
    build_condition,
    context_before,
    file_memory_harness,
    last_n_observations,
    load_trajectory,
    visible_steps,
)

TRAJ_DIR = Path("data/raw/sweagent_gpt4_20240402/trajs")
CAUSE_CONDITIONS = [
    ("restore_prev", "Retention: earlier view kept in place"),
    ("full_history", "Retention: no observation collapsing at all"),
    ("move_closer", "Distance: earlier view repeated at end of context"),
    ("remove_detour", "Task switching: intervening steps removed"),
    ("status_note", "Uncertainty: truthful 'unchanged/modified since step p' note"),
    ("restore_status_note", "Retention + uncertainty note"),
    ("view_size", "View size: earlier view 3x larger (restored)"),
]
HARNESS_CONDITIONS = [
    ("harness_file_memory", "Fix A1: retain latest still-valid view of each file"),
    ("harness_valid_views", "Fix A2: retain every still-valid, uncovered file view"),
    ("harness_annotated_stub", "Fix B: collapsed outputs say what they showed + file status"),
    ("harness_file_memory_annotated", "Fix A1 + B"),
    ("harness_valid_views_annotated", "Fix A2 + B"),
    ("full_history", "Reference: full history (no collapsing)"),
]


def binom_two_sided(k: int, n: int) -> float:
    if n == 0:
        return 1.0
    tail = sum(math.comb(n, i) for i in range(0, min(k, n - k) + 1)) / 2 ** n
    return min(1.0, 2 * tail)


def wilson(k: float, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (float("nan"), float("nan"))
    p = k / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return (max(0.0, centre - half), min(1.0, centre + half))


def load_rows(paths: list[str]) -> list[dict]:
    rows = []
    seen = set()
    for path in paths:
        text = gzip.decompress(Path(path).read_bytes()).decode() if str(path).endswith(".gz") else Path(path).read_text()
        for line in text.splitlines():
            row = json.loads(line)
            key = (row["candidate_id"], row["condition"], row["model"], row["sample"], row["temperature"])
            if not row.get("error") and key not in seen:
                seen.add(key)
                rows.append(row)
    return rows


def per_case(rows, model, temperature, condition):
    values = defaultdict(list)
    for row in rows:
        if row["model"] == model and row["temperature"] == temperature and row["condition"] == condition:
            values[row["candidate_id"]].append(1.0 if row["reread"] else 0.0)
    return {cid: statistics.mean(v) for cid, v in values.items()}


def paired(base: dict, other: dict, ids: list[str]) -> dict:
    ids = [i for i in ids if i in base and i in other]
    down = sum(1 for i in ids if other[i] < base[i])
    up = sum(1 for i in ids if other[i] > base[i])
    b = statistics.mean(base[i] for i in ids) if ids else float("nan")
    o = statistics.mean(other[i] for i in ids) if ids else float("nan")
    return {
        "n": len(ids), "baseline_rate": b, "condition_rate": o, "difference": o - b,
        "cases_down": down, "cases_up": up, "sign_test_p": binom_two_sided(min(down, up), down + up),
    }


def collapse_prevalence(index_rows: list[dict]) -> dict:
    cache = {}
    counts = defaultdict(Counter)
    for row in index_rows:
        tid = row["trajectory_id"]
        if tid not in cache:
            cache[tid] = load_trajectory(TRAJ_DIR / f"{tid}.traj")
        messages = last_n_observations(context_before(cache[tid], row["cur_step"]))
        visible = row["prev_step"] in visible_steps(messages)
        key = (
            "consensus_redundant" if row["jev"] == row["mistral"] == "redundant" else
            "consensus_legitimate" if row["jev"] == row["mistral"] == "legitimate" else
            "other_or_disagreement"
        )
        counts[key]["collapsed" if not visible else "visible"] += 1
        counts["all_file_views"]["collapsed" if not visible else "visible"] += 1
    return {k: {**v, "collapsed_share": v["collapsed"] / (v["collapsed"] + v["visible"])} for k, v in counts.items()}


def harness_token_cost(trajectory_ids: list[str]) -> dict:
    totals = Counter()
    for tid in trajectory_ids:
        traj = load_trajectory(TRAJ_DIR / f"{tid}.traj")
        for step in range(1, len(traj.steps) + 1):
            full = context_before(traj, step)
            totals["baseline_last5"] += sum(len(m.content) for m in last_n_observations(full))
            totals["harness_file_memory_A1"] += sum(len(m.content) for m in file_memory_harness(traj, step))
            totals["harness_valid_views_A2"] += sum(len(m.content) for m in file_memory_harness(traj, step, all_regions=True))
            totals["full_history"] += sum(len(m.content) for m in full)
    base = totals["baseline_last5"]
    return {k: {"chars": v, "relative_to_baseline": v / base} for k, v in totals.items()}


def reread_call_cost(index_rows: list[dict], trajectory_ids: list[str]) -> dict:
    redundant_steps = {(r["trajectory_id"], r["cur_step"]) for r in index_rows if r["jev"] == r["mistral"] == "redundant"}
    all_steps = {(r["trajectory_id"], r["cur_step"]) for r in index_rows}
    total = spent = spent_all = 0
    for tid in trajectory_ids:
        traj = load_trajectory(TRAJ_DIR / f"{tid}.traj")
        for step in range(1, len(traj.steps) + 1):
            chars = sum(len(m.content) for m in last_n_observations(context_before(traj, step)))
            total += chars
            if (tid, step) in redundant_steps:
                spent += chars + len(traj.step(step).observation)
            if (tid, step) in all_steps:
                spent_all += chars + len(traj.step(step).observation)
    return {"redundant_reread_chars": spent, "all_prompt_chars": total, "share": spent / total,
            "all_file_view_reread_chars": spent_all, "all_file_view_reread_share": spent_all / total}


def fmt(x, digits=3):
    return "–" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{x:.{digits}f}"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cases", type=Path, default=Path("results/replay/cases.json"))
    parser.add_argument("--runs", nargs="+", default=sorted(glob.glob("results/replay/r*.jsonl")))
    parser.add_argument("--index", type=Path, default=Path("results/replay/fileview_index.json"))
    parser.add_argument("--output-dir", type=Path, default=Path("results/replay"))
    parser.add_argument("--skip-token-cost", action="store_true")
    parser.add_argument("--offline", action="store_true", help="Skip analyses that need raw trajectories")
    args = parser.parse_args()

    cases = {c["candidate_id"]: c for c in json.loads(args.cases.read_text())}
    rows = load_rows(args.runs)
    configs = sorted({(r["model"], r["temperature"]) for r in rows if r["condition"] == "baseline"})
    summary: dict = {"configs": {}, "cases": {"redundant": 0, "legitimate": 0}}
    for c in cases.values():
        summary["cases"][c["set"]] += 1

    base_visible = {}
    for row in rows:
        if row["condition"] == "baseline":
            base_visible[row["candidate_id"]] = row["prev_visible"]

    strata = {
        "redundant_all": [i for i, c in cases.items() if c["set"] == "redundant"],
        "redundant_collapsed": [i for i, c in cases.items() if c["set"] == "redundant" and not base_visible.get(i, True)],
        "redundant_visible": [i for i, c in cases.items() if c["set"] == "redundant" and base_visible.get(i, False)],
        "redundant_strict": [i for i, c in cases.items() if c.get("group") == "exact_action_thought_response_observation"],
        "legitimate_all": [i for i, c in cases.items() if c["set"] == "legitimate"],
        "legitimate_collapsed": [i for i, c in cases.items() if c["set"] == "legitimate" and not base_visible.get(i, True)],
        "legitimate_visible": [i for i, c in cases.items() if c["set"] == "legitimate" and base_visible.get(i, False)],
    }
    summary["strata_sizes"] = {k: len(v) for k, v in strata.items()}

    for model, temperature in configs:
        key = f"{model}@T{temperature}"
        out = {"baseline": {}, "conditions": {}, "replacement_verbs": {}, "probe": {}}
        base = per_case(rows, model, temperature, "baseline")
        samples = Counter(r["candidate_id"] for r in rows if r["model"] == model and r["temperature"] == temperature and r["condition"] == "baseline")
        out["samples_per_case"] = max(samples.values()) if samples else 0
        for stratum, ids in strata.items():
            ids = [i for i in ids if i in base]
            k = sum(base[i] for i in ids)
            out["baseline"][stratum] = {"n": len(ids), "rate": k / len(ids) if ids else None,
                                        "wilson95": wilson(k, len(ids)) if ids else None}
        red, leg = strata["redundant_all"], strata["legitimate_all"]
        rk = sum(base.get(i, 0) for i in red); lk = sum(base.get(i, 0) for i in leg)
        out["baseline"]["legitimate_minus_redundant"] = (lk / len(leg)) - (rk / len(red))
        for condition, _ in CAUSE_CONDITIONS + HARNESS_CONDITIONS:
            other = per_case(rows, model, temperature, condition)
            if not other:
                continue
            out["conditions"][condition] = {stratum: paired(base, other, ids) for stratum, ids in strata.items()}
        for condition in ["restore_prev", "harness_valid_views", "status_note"]:
            verbs = Counter(
                r["verb"] or "(none)" for r in rows
                if r["model"] == model and r["temperature"] == temperature and r["condition"] == condition and not r["reread"]
                and cases[r["candidate_id"]]["set"] == "redundant"
            )
            out["replacement_verbs"][condition] = dict(verbs.most_common(8))
        probe = [r for r in rows if r["model"] == model and r["temperature"] == temperature and r["condition"] == "probe"]
        if probe:
            for vis_name, vis in [("visible", True), ("collapsed", False)]:
                sel = [r for r in probe if r["prev_visible"] == vis and r["recall"]["exact_rate"] is not None]
                if not sel:
                    continue
                exact = [r["recall"]["exact_rate"] for r in sel]
                conf = [r["recall"]["confidence"] for r in sel if isinstance(r["recall"]["confidence"], (int, float))]
                out["probe"][vis_name] = {
                    "n": len(sel),
                    "mean_exact_recall": statistics.mean(exact),
                    "share_recall_ge_0.8": sum(e >= 0.8 for e in exact) / len(exact),
                    "share_recall_le_0.2": sum(e <= 0.2 for e in exact) / len(exact),
                    "mean_stated_confidence": statistics.mean(conf) / 100 if conf else None,
                    "overconfident_share": (
                        sum(1 for r in sel if isinstance(r["recall"]["confidence"], (int, float)) and r["recall"]["confidence"] >= 80 and r["recall"]["exact_rate"] <= 0.2) / len(sel)
                    ),
                    "reasons": dict(Counter(r["recall"]["reason"] for r in sel).most_common()),
                }
            probe_samples = defaultdict(list)
            for r in probe:
                if r["recall"]["exact_rate"] is not None:
                    probe_samples[r["candidate_id"]].append(r["recall"]["exact_rate"])
            probe_by = {cid: statistics.mean(v) for cid, v in probe_samples.items()}
            buckets = Counter()
            for cid, p in base.items():
                if cid in probe_by and p > 0:
                    kind = "remembered(>=0.8)" if probe_by[cid] >= 0.8 else "forgot(<=0.2)" if probe_by[cid] <= 0.2 else "partial"
                    buckets[(cases[cid]["set"], "visible" if base_visible[cid] else "collapsed", kind)] += 1
            out["probe"]["rereads_by_recall"] = {" / ".join(k): v for k, v in sorted(buckets.items())}
        summary["configs"][key] = out

    if args.index.exists() and not args.offline:
        index_rows = json.loads(args.index.read_text())
        summary["collapse_prevalence"] = collapse_prevalence(index_rows)
        if not args.skip_token_cost:
            tids = sorted(p.stem for p in TRAJ_DIR.glob("*.traj"))
            summary["harness_token_cost"] = harness_token_cost(tids)
            summary["redundant_reread_cost"] = reread_call_cost(index_rows, tids)

    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir / "replay_summary.json").write_text(json.dumps(summary, indent=1))
    (args.output_dir / "replay_tables.md").write_text(render_tables(summary))
    print(render_tables(summary))


def render_tables(summary: dict) -> str:
    lines = ["# Replay results", ""]
    if "collapse_prevalence" in summary:
        lines += ["## Was the earlier view still in context? (SWE-agent Last-5 history)", "",
                  "| File-view rereads | Collapsed | Visible | Collapsed share |", "|---|---:|---:|---:|"]
        for k, v in summary["collapse_prevalence"].items():
            lines.append(f"| {k} | {v.get('collapsed', 0)} | {v.get('visible', 0)} | {v['collapsed_share']:.1%} |")
        lines.append("")
    for key, out in summary["configs"].items():
        lines += [f"## {key} ({out['samples_per_case']} sample(s) per case)", "",
                  "| Stratum | n | Baseline reread rate | 95% CI |", "|---|---:|---:|---|"]
        for stratum, b in out["baseline"].items():
            if isinstance(b, dict):
                ci = b["wilson95"]
                lines.append(f"| {stratum} | {b['n']} | {fmt(b['rate'])} | {fmt(ci[0])}–{fmt(ci[1])} |" if ci else f"| {stratum} | 0 | – | – |")
        lines.append("")
        for title, conds, strata in [
            ("Causes (redundant rereads)", CAUSE_CONDITIONS, ["redundant_all", "redundant_collapsed", "redundant_visible"]),
            ("Harness fixes", HARNESS_CONDITIONS, ["redundant_all", "redundant_collapsed", "legitimate_all", "legitimate_collapsed"]),
        ]:
            lines += [f"### {title}", "", "| Condition | Stratum | n | Baseline | Condition | Δ | ↓ / ↑ cases | sign-test p |",
                      "|---|---|---:|---:|---:|---:|---|---:|"]
            for cond, label in conds:
                if cond not in out["conditions"]:
                    continue
                for stratum in strata:
                    p = out["conditions"][cond][stratum]
                    if p["n"] == 0:
                        continue
                    lines.append(f"| {label} | {stratum} | {p['n']} | {fmt(p['baseline_rate'])} | {fmt(p['condition_rate'])} | "
                                 f"{p['difference']:+.3f} | {p['cases_down']} / {p['cases_up']} | {fmt(p['sign_test_p'], 4)} |")
            lines.append("")
        if out["probe"]:
            lines += ["### Recall probe", "", "| Earlier view | n | Mean exact recall | Recall ≥0.8 | Recall ≤0.2 | Mean stated confidence | Overconfident (≥80 conf, ≤0.2 recall) |",
                      "|---|---:|---:|---:|---:|---:|---:|"]
            for vis in ["visible", "collapsed"]:
                p = out["probe"].get(vis)
                if p:
                    lines.append(f"| {vis} | {p['n']} | {fmt(p['mean_exact_recall'])} | {p['share_recall_ge_0.8']:.1%} | {p['share_recall_le_0.2']:.1%} | {fmt(p['mean_stated_confidence'])} | {p['overconfident_share']:.1%} |")
            lines += ["", "Baseline rereads by recall: " + json.dumps(out["probe"].get("rereads_by_recall", {})), ""]
    if "harness_token_cost" in summary:
        lines += ["## Prompt size across all 496 trajectories (every call)", "", "| History | Prompt chars | Relative to Last-5 |", "|---|---:|---:|"]
        for k, v in summary["harness_token_cost"].items():
            lines.append(f"| {k} | {v['chars']:,} | {v['relative_to_baseline']:.3f} |")
        r = summary["redundant_reread_cost"]
        lines += ["", f"Calls that issued consensus-redundant file-view rereads account for {r['share']:.2%} of all baseline prompt characters "
                  f"(all file-view rereads: {r['all_file_view_reread_share']:.2%}).", ""]
    return "\n".join(lines)


if __name__ == "__main__":
    main()
