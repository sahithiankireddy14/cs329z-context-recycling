from __future__ import annotations

import argparse
import json
import math
from collections import Counter, defaultdict
from pathlib import Path

RUNS = {
    "GPT-4 (gpt-4-1106-preview)": ("data/processed/sweagent_gpt4_full_v4.jsonl", "results/sweagent_full_candidates_v4.jsonl", "data/raw/sweagent_gpt4_20240402/results.json"),
    "Claude 3 Opus": ("data/processed/20240402_sweagent_claude3opus.jsonl", "results/crossmodel/20240402_sweagent_claude3opus_candidates.jsonl", "data/raw/20240402_sweagent_claude3opus/results.json"),
    "Claude 3.5 Sonnet": ("data/processed/20240620_sweagent_claude3.5sonnet.jsonl", "results/crossmodel/20240620_sweagent_claude3.5sonnet_candidates.jsonl", "data/raw/20240620_sweagent_claude3.5sonnet/results.json"),
    "GPT-4o": ("data/processed/20240728_sweagent_gpt4o.jsonl", "results/crossmodel/20240728_sweagent_gpt4o_candidates.jsonl", "data/raw/20240728_sweagent_gpt4o/results.json"),
}
MAX_D = 15


def two_prop_z(k1: int, n1: int, k2: int, n2: int) -> float:
    p = (k1 + k2) / (n1 + n2)
    se = math.sqrt(p * (1 - p) * (1 / n1 + 1 / n2))
    z = (k2 / n2 - k1 / n1) / se if se else 0.0
    return math.erfc(abs(z) / math.sqrt(2))


def analyse(events_path: str, candidates_path: str, results_path: str) -> dict:
    lengths: dict[str, int] = defaultdict(int)
    views: list[tuple[str, int]] = []
    file_views = 0
    for line in open(events_path):
        e = json.loads(line)
        lengths[e["trajectory_id"]] = max(lengths[e["trajectory_id"]], e["step"])
        if e["tool"] == "view_file":
            file_views += 1
            views.append((e["trajectory_id"], e["step"]))
    opportunities = Counter()
    for tid, step in views:
        for d in range(1, MAX_D + 1):
            if step + d <= lengths[tid]:
                opportunities[d] += 1

    rereads = unchanged = unchanged_hidden = hidden = 0
    by_distance = Counter()
    unchanged_by_distance = Counter()
    per_traj = Counter()
    for line in open(candidates_path):
        c = json.loads(line)
        if c["match_type"] != "file_view":
            continue
        rereads += 1
        d = c["distance_steps"]
        is_hidden = d > 5
        hidden += is_hidden
        per_traj[c["trajectory_id"]] += 1
        if d <= MAX_D:
            by_distance[d] += 1
        if c["content_unchanged"] and not c["target_modified"]:
            unchanged += 1
            unchanged_hidden += is_hidden
            if d <= MAX_D:
                unchanged_by_distance[d] += 1
    hazard = {d: by_distance[d] / opportunities[d] for d in range(1, MAX_D + 1) if opportunities[d]}
    u_hazard = {d: unchanged_by_distance[d] / opportunities[d] for d in range(1, MAX_D + 1) if opportunities[d]}
    resolved = set(json.load(open(results_path)).get("resolved", []))
    traj = sorted(lengths)
    with_rr = [t for t in traj if per_traj[t]]
    without = [t for t in traj if not per_traj[t]]
    return {
        "trajectories": len(traj),
        "resolved_share": sum(t in resolved for t in traj) / len(traj),
        "steps": sum(lengths.values()),
        "file_views": file_views,
        "file_view_rereads": rereads,
        "rereads_per_100_file_views": 100 * rereads / file_views,
        "rereads_hidden_share": hidden / rereads,
        "unchanged_no_edit_rereads": unchanged,
        "unchanged_no_edit_hidden_share": unchanged_hidden / unchanged if unchanged else None,
        "hazard_by_distance": hazard,
        "unchanged_hazard_by_distance": u_hazard,
        "hazard_d5": hazard.get(5), "hazard_d6": hazard.get(6),
        "jump_d5_to_d6": hazard[6] / hazard[5] if hazard.get(5) else None,
        "jump_p": two_prop_z(by_distance[5], opportunities[5], by_distance[6], opportunities[6]),
        "unchanged_jump_d5_to_d6": u_hazard[6] / u_hazard[5] if u_hazard.get(5) else None,
        "unchanged_jump_p": two_prop_z(unchanged_by_distance[5], opportunities[5], unchanged_by_distance[6], opportunities[6]),
        "resolved_with_rereads": sum(t in resolved for t in with_rr) / len(with_rr) if with_rr else None,
        "resolved_without_rereads": sum(t in resolved for t in without) / len(without) if without else None,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, default=Path("results/crossmodel"))
    args = parser.parse_args()
    summary = {name: analyse(*paths) for name, paths in RUNS.items()}
    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir / "cross_model_summary.json").write_text(json.dumps(summary, indent=1))
    lines = ["| Run | Trajectories | Resolved | File views | Rereads / 100 views | Rereads after view hidden | Unchanged, no-edit rereads | …of which hidden | Hazard d=5 → d=6 | Jump | p |",
             "|---|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|"]
    for name, s in summary.items():
        lines.append(
            f"| {name} | {s['trajectories']} | {s['resolved_share']:.1%} | {s['file_views']:,} | {s['rereads_per_100_file_views']:.1f} | "
            f"{s['rereads_hidden_share']:.1%} | {s['unchanged_no_edit_rereads']} | {s['unchanged_no_edit_hidden_share']:.1%} | "
            f"{s['hazard_d5']:.4f} → {s['hazard_d6']:.4f} | {s['jump_d5_to_d6']:.2f}× | {s['jump_p']:.2g} |")
    lines += ["", "Reread hazard by distance (rereads at distance d / file-view opportunities at d):", "",
              "| d | " + " | ".join(summary) + " |", "|---:|" + "---:|" * len(summary)]
    for d in range(1, MAX_D + 1):
        lines.append(f"| {d}{' (first hidden)' if d == 6 else ''} | " + " | ".join(f"{summary[n]['hazard_by_distance'].get(d, 0):.4f}" for n in summary) + " |")
    text = "\n".join(lines)
    (args.output_dir / "cross_model_tables.md").write_text(text + "\n")
    print(text)


if __name__ == "__main__":
    main()
