from __future__ import annotations

import argparse
import json
import statistics
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from context_recycling.current_harnesses import (
    Edit, Trajectory, View, bash_edits, load_mini, load_openhands, load_sweagent, parse_bash_view, rereads,
)

CURRENT = ROOT / "data/raw/current"
RUNS = {
    "SWE-agent 1.0 + Claude 4 Sonnet (2025-05)": ("sweagent", "20250522_sweagent_claude-4-sonnet-20250514", "trajs/*/*.traj"),
    "mini-SWE-agent 2.0 + Claude Opus 4.6 (2026-02)": ("mini", "20260217_mini-v2.0.0_claude-4-6-opus", "trajs/*/*.traj.json"),
    "mini-SWE-agent 2.0 + GPT-5.2 high (2026-02)": ("mini", "20260217_mini-v2.0.0_gpt-5-2-high", "trajs/*/*.traj.json"),
    "OpenHands + Claude Opus 4.5 (2025-11)": ("openhands", "20251127_openhands_claude-opus-4-5", "trajs/*.json"),
}
LOADERS = {"sweagent": load_sweagent, "mini": load_mini, "openhands": load_openhands}


def load_2024(path: Path) -> list[Trajectory]:
    trajs: dict[str, Trajectory] = {}
    for line in path.open():
        e = json.loads(line)
        t = trajs.setdefault(e["trajectory_id"], Trajectory(e["trajectory_id"]))
        t.steps = max(t.steps, e["step"])
        md = e.get("metadata", {})
        if e["tool"] == "view_file" and md.get("line_contents"):
            t.records.append(View(e["step"], e["target"], {int(k): v for k, v in md["line_contents"].items()}, "editor"))
        elif e["tool"] in ("edit_file", "create_file") and md.get("mutation_status") != "failed":
            t.records.append(Edit(e["step"], e["target"] or "*"))
        elif e["tool"] == "run_command" and e.get("command"):
            for p in bash_edits(e["command"]):
                t.records.append(Edit(e["step"], p))
            view = parse_bash_view(e["command"], e.get("content") or "")
            if isinstance(view, tuple):
                t.records.append(View(e["step"], view[0], view[1], "bash"))
    return list(trajs.values())


def summarize(trajs: list[Trajectory], **kw) -> dict:
    rows, per_traj = [], Counter()
    for t in trajs:
        for r in rereads(t, **kw):
            r["traj"] = t.instance_id
            rows.append(r)
            per_traj[t.instance_id] += r["nothing_new"]
    views = len(rows)
    nn = [r for r in rows if r["nothing_new"]]
    ov = [r for r in rows if r["overlap_reread"]]
    dists = [r["distance"] for r in nn]
    by_source = Counter(r["source"] for r in rows)
    nn_source = Counter(r["source"] for r in nn)
    return {
        "trajectories": len(trajs),
        "steps": sum(t.steps for t in trajs),
        "file_views": views,
        "file_views_per_traj": views / len(trajs),
        "unparsed_bash_reads": sum(t.unparsed_reads for t in trajs),
        "nothing_new_rereads": len(nn),
        "nothing_new_per_100_views": 100 * len(nn) / views if views else 0,
        "nothing_new_per_traj": len(nn) / len(trajs),
        "trajs_with_nothing_new": sum(1 for t in trajs if per_traj[t.instance_id]) / len(trajs),
        "overlap_rereads": len(ov),
        "overlap_per_100_views": 100 * len(ov) / views if views else 0,
        "repeated_line_share": sum(r["repeated_lines"] for r in rows) / max(1, sum(r["lines"] for r in rows)),
        "nothing_new_distance_median": statistics.median(dists) if dists else None,
        "nothing_new_distance_le2": sum(d <= 2 for d in dists) / len(dists) if dists else None,
        "nothing_new_distance_gt5": sum(d > 5 for d in dists) / len(dists) if dists else None,
        "nothing_new_distance_gt20": sum(d > 20 for d in dists) / len(dists) if dists else None,
        "views_by_source": dict(by_source),
        "nothing_new_by_source": dict(nn_source),
        "nothing_new_exact_repeat_share": sum(r["same_range_as_before"] for r in nn) / len(nn) if nn else None,
        "nothing_new_lines_median": statistics.median(r["lines"] for r in nn) if nn else None,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, default=ROOT / "results/current_harnesses")
    args = parser.parse_args()
    summary = {}
    examples = {}
    baseline = load_2024(ROOT / "data/processed/sweagent_gpt4_full_v4.jsonl")
    summary["SWE-agent 0.x + GPT-4 Turbo, Last-5 history (2024-04)"] = summarize(baseline)
    for name, (kind, run, pattern) in RUNS.items():
        trajs = [LOADERS[kind](p) for p in sorted((CURRENT / run).glob(pattern))]
        summary[name] = summarize(trajs)
        if kind == "openhands":
            summary[name + " [strict: any shell step may edit]"] = summarize(trajs, terminal_edits_global=True)
        ex = []
        for t in trajs:
            for r in rereads(t):
                if r["nothing_new"] and r["lines"] >= 20 and len(ex) < 40:
                    rec = next(x for x in t.records if isinstance(x, View) and x.step == r["step"] and x.path == r["path"])
                    ex.append({"instance_id": t.instance_id, **r, "command": rec.command})
        examples[name] = ex
    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir / "summary.json").write_text(json.dumps(summary, indent=1))
    (args.output_dir / "examples.json").write_text(json.dumps(examples, indent=1))
    lines = ["| Run | Trajs | File views / traj | Nothing-new rereads / 100 views | …per traj | Trajs with ≥1 | ≥5-line repeat / 100 views | Repeated share of viewed lines | Exact same range (vs. zoom-in) | Median distance | d ≤ 2 | d > 5 |",
             "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for name, s in summary.items():
        f = lambda v, p=False: "–" if v is None else (f"{v:.0%}" if p else f"{v:.1f}")
        lines.append(f"| {name} | {s['trajectories']} | {s['file_views_per_traj']:.1f} | {s['nothing_new_per_100_views']:.1f} | {s['nothing_new_per_traj']:.2f} | "
                     f"{s['trajs_with_nothing_new']:.0%} | {s['overlap_per_100_views']:.1f} | {s['repeated_line_share']:.0%} | "
                     f"{f(s['nothing_new_exact_repeat_share'], True)} | {f(s['nothing_new_distance_median'])} | {f(s['nothing_new_distance_le2'], True)} | {f(s['nothing_new_distance_gt5'], True)} |")
    text = "\n".join(lines)
    (args.output_dir / "tables.md").write_text(text + "\n")
    print(text)
    print("\nunparsed bash reads:", {n: s["unparsed_bash_reads"] for n, s in summary.items()})
    print("views by source:", {n: s["views_by_source"] for n, s in summary.items()})


if __name__ == "__main__":
    main()
