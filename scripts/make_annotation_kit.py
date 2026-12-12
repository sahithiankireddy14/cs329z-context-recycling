from __future__ import annotations

import argparse
import csv
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from context_recycling.replay import context_before, last_n_observations, load_trajectory, visible_steps

TRAJ_DIR = Path("data/raw/sweagent_gpt4_20240402/trajs")
RUBRIC = """\
Label each repeated retrieval (the CURRENT step) as one of:
- legitimate: it supplies useful new or changed information, or the trace supports a new purpose
  that makes the earlier observation insufficient.
- verification: the information is unchanged, but the agent immediately uses this retrieval to
  prepare an edit of the same target.
- redundant: it repeats already available unchanged information and the trace supports no useful
  new purpose or need to retrieve it again.

Judge only what the agent could know at the time; FOLLOWING steps are retrospective evidence.
"Earlier output collapsed" means SWE-agent had replaced the earlier output with
"Old output omitted (N lines)" before this decision, so the agent could not see it in context.
Record that judgement separately in `still_redundant_given_collapse` (yes/no) if relevant.
"""


def clip(text: str | None, lines: int) -> str:
    text = (text or "").rstrip()
    parts = text.splitlines()
    return "\n".join(parts[:lines]) + (f"\n... [{len(parts) - lines} more lines]" if len(parts) > lines else "")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--candidates", type=Path, default=Path("results/sweagent_full_candidates_v4.jsonl"))
    parser.add_argument("--output-dir", type=Path, default=Path("results/annotation"))
    parser.add_argument("--seed", type=int, default=2026)
    args = parser.parse_args()

    consensus = {
        json.loads(l)["candidate_id"] for l in Path("artifacts/v4/consensus_file_read_audit_v4.jsonl").open()
    }
    ids = []
    with args.candidates.open() as stream:
        for line in stream:
            ids.append(json.loads(line)["candidate_id"])
    rng = random.Random(args.seed)
    part_a = rng.sample(ids, 70)
    part_b = rng.sample(sorted(consensus - set(part_a)), 30)
    order = [(cid, "A_random") for cid in part_a] + [(cid, "B_consensus_file_view") for cid in part_b]
    rng.shuffle(order)
    wanted = dict(order)

    candidates = {}
    with args.candidates.open() as stream:
        for line in stream:
            data = json.loads(line)
            if data["candidate_id"] in wanted:
                candidates[data["candidate_id"]] = data

    args.output_dir.mkdir(parents=True, exist_ok=True)
    packet = ["# Re-read annotation packet", "", RUBRIC, ""]
    with (args.output_dir / "annotation_sheet.csv").open("w", newline="") as sheet:
        writer = csv.writer(sheet)
        writer.writerow(["item", "candidate_id", "part", "match_type", "human_label", "still_redundant_given_collapse", "notes"])
        for item, (cid, part) in enumerate(order, start=1):
            data = candidates[cid]
            traj = load_trajectory(TRAJ_DIR / f"{data['trajectory_id']}.traj")
            prev, cur = data["previous"], data["current"]
            collapsed = prev["step"] not in visible_steps(last_n_observations(context_before(traj, cur["step"])))
            writer.writerow([item, cid, part, data["match_type"], "", "", ""])
            packet += [f"## Item {item}: `{cid}` ({data['match_type']})", "",
                       f"Earlier output collapsed at decision time: **{'yes' if collapsed else 'no'}**; "
                       f"steps apart: {data['distance_steps']}", ""]
            packet += [f"**EARLIER step {prev['step']}** — `{prev['metadata']['raw_action'].splitlines()[0]}`", "",
                       f"Thought: {clip(prev['metadata'].get('thought'), 6)}", "", "```", clip(prev["content"], 60), "```", ""]
            packet.append("**INTERVENING steps**")
            packet.append("")
            for ev in data["intervening"]:
                status = ev["metadata"].get("mutation_status")
                packet.append(f"- step {ev['step']}: `{ev['metadata']['raw_action'].splitlines()[0][:120]}`" + (f" (edit {status})" if status else ""))
            packet += ["", f"**CURRENT step {cur['step']}** — `{cur['metadata']['raw_action'].splitlines()[0]}`", "",
                       f"Thought: {clip(cur['metadata'].get('thought'), 8)}", "", "```", clip(cur["content"], 60), "```", "",
                       "**FOLLOWING steps (retrospective)**", ""]
            for ev in data.get("following", [])[:3]:
                packet.append(f"- step {ev['step']}: `{ev['metadata']['raw_action'].splitlines()[0][:120]}`")
            packet += ["", "---", ""]
    (args.output_dir / "annotation_packet.md").write_text("\n".join(packet))
    print(f"Wrote {len(order)} items to {args.output_dir}")


if __name__ == "__main__":
    main()
