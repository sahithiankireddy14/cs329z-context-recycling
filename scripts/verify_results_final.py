from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ART = Path("artifacts/final")

EXPECTED = (
    "e2e/e2e_summary_gpt41.json",
    "e2e/remaining_rereads_gpt41.json",
    "e2e/compaction/summary_gpt41.json",
    "e2e/compaction/summary_gpt41_64k.json",
    "e2e/compaction/probe_summary_gpt41.json",
    "e2e/compaction/probe_sweep_summary_gpt41.json",
)


def check_checksums() -> int:
    checksums = json.loads((ART / "checksums.json").read_text())
    for name, digest in checksums.items():
        path = ART / name
        if not path.exists():
            sys.exit(f"Missing archived file: {path}")
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            sys.exit(f"Checksum mismatch: {path}")
    return len(checksums)


def check_headlines() -> list[str]:
    lines = []
    anchor = json.loads((ART / "current_harnesses/probe_anchor_summary.json").read_text())
    case, control = anchor["all"]["case"], anchor["all"]["control"]
    if anchor["pairs"] != 53 or round(case["mean_exact_recall"], 2) != 0.94 or round(control["mean_exact_recall"], 2) != 0.98:
        sys.exit("Anchor probe summary does not match the report (53 pairs, recall 0.94 vs 0.98)")
    lines.append(f"anchor probe: {anchor['pairs']} pairs, recall {case['mean_exact_recall']:.2f} vs control {control['mean_exact_recall']:.2f}")
    for name in EXPECTED:
        if not Path(name).exists():
            sys.exit(f"Missing analysis output: {name}")
        json.loads(Path(name).read_text())
    lines.append(f"{len(EXPECTED)} end-to-end and compaction summaries present")
    return lines


def main() -> None:
    count = check_checksums()
    print(f"final archive verified: {count} files")
    for line in check_headlines():
        print(line)


if __name__ == "__main__":
    main()
