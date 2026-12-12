from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from context_recycling.evaluation import evaluate
from context_recycling.models import ClassificationResult, Label


def load(path: Path) -> dict[str, ClassificationResult]:
    return {r.candidate_id: r for r in (ClassificationResult.from_dict(json.loads(l)) for l in path.open())}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sheet", type=Path, default=Path("results/annotation/annotation_sheet.csv"))
    parser.add_argument("--output", type=Path, default=Path("results/annotation/human_agreement.json"))
    args = parser.parse_args()

    rows = [r for r in csv.DictReader(args.sheet.open()) if r["human_label"].strip()]
    if not rows:
        raise SystemExit("No human labels filled in yet.")
    human = {r["candidate_id"]: Label(r["human_label"].strip().lower()) for r in rows}
    part_a = {r["candidate_id"] for r in rows if r["part"] == "A_random"}
    jev = load(Path("artifacts/v4/sweagent_full_jev_predictions_v4.jsonl"))
    mistral = load(Path("artifacts/v4/sweagent_full_llm_predictions_v4.jsonl"))

    report = {"n_labeled": len(human), "n_part_a": len(part_a)}
    for name, preds in [("jev", jev), ("mistral", mistral)]:
        selected = [preds[c] for c in part_a if c in preds]
        if selected:
            result = evaluate(selected, {c: human[c] for c in part_a})
            report[name] = {k: result[k] for k in ("n", "accuracy", "cohen_kappa", "macro_f1", "per_class", "confusion_matrix")}
    consensus_ids = [c for c in human if jev[c].label == mistral[c].label == Label.REDUNDANT]
    agree = sum(human[c] == Label.REDUNDANT for c in consensus_ids)
    report["consensus_redundant_precision"] = {
        "n": len(consensus_ids), "human_redundant": agree,
        "precision": agree / len(consensus_ids) if consensus_ids else None,
    }
    collapse = [r for r in rows if r["still_redundant_given_collapse"].strip()]
    report["collapse_judgements"] = {
        "n": len(collapse),
        "still_redundant_yes": sum(r["still_redundant_given_collapse"].strip().lower().startswith("y") for r in collapse),
    }
    report["meets_kappa_0.7"] = {k: report[k]["cohen_kappa"] >= 0.7 for k in ("jev", "mistral") if k in report}
    args.output.write_text(json.dumps(report, indent=1))
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
