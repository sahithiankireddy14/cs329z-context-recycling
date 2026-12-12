from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

ART = Path("artifacts/v4")


def labels(path: Path) -> dict[str, str]:
    return {json.loads(l)["candidate_id"]: json.loads(l)["label"] for l in path.open()}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--candidates", type=Path, default=Path("results/sweagent_full_candidates_v4.jsonl"))
    parser.add_argument("--output", type=Path, default=Path("results/replay/cases.json"))
    parser.add_argument("--controls", type=int, default=60)
    parser.add_argument("--seed", type=int, default=329)
    args = parser.parse_args()

    jev = labels(ART / "sweagent_full_jev_predictions_v4.jsonl")
    mistral = labels(ART / "sweagent_full_llm_predictions_v4.jsonl")
    groups = {
        json.loads(l)["candidate_id"]: json.loads(l)["group"]
        for l in (ART / "consensus_file_read_audit_v4.jsonl").open()
    }
    redundant, legitimate, index = [], [], []
    with args.candidates.open() as stream:
        for line in stream:
            data = json.loads(line)
            if data["match_type"] != "file_view":
                continue
            cid = data["candidate_id"]
            case = {
                "candidate_id": cid,
                "trajectory_id": data["trajectory_id"],
                "prev_step": data["previous"]["step"],
                "cur_step": data["current"]["step"],
                "target": data["current"]["target"],
                "distance": data["distance_steps"],
                "content_unchanged": data["content_unchanged"],
                "target_modified": data["target_modified"],
                "resolved": data["current"]["metadata"].get("resolved"),
                "jev": jev[cid],
                "mistral": mistral[cid],
            }
            index.append({k: case[k] for k in ("candidate_id", "trajectory_id", "prev_step", "cur_step", "jev", "mistral")})
            if jev[cid] == mistral[cid] == "redundant":
                redundant.append({**case, "set": "redundant", "group": groups[cid]})
            elif jev[cid] == mistral[cid] == "legitimate":
                legitimate.append({**case, "set": "legitimate", "group": None})
    if len(redundant) != 122:
        raise SystemExit(f"Expected 122 consensus file views, found {len(redundant)}")
    rng = random.Random(args.seed)
    controls = sorted(rng.sample(legitimate, args.controls), key=lambda c: c["candidate_id"])
    cases = sorted(redundant, key=lambda c: c["candidate_id"]) + controls
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(cases, indent=1))
    (args.output.parent / "fileview_index.json").write_text(json.dumps(index))
    print(f"{len(redundant)} redundant + {len(controls)} legitimate controls -> {args.output}")


if __name__ == "__main__":
    main()
