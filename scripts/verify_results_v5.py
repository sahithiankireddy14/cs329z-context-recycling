from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ART = Path("artifacts/v5")


def main() -> None:
    checksums = json.loads((ART / "checksums.json").read_text())
    for name, digest in checksums.items():
        actual = hashlib.sha256((ART / name).read_bytes()).hexdigest()
        if actual != digest:
            sys.exit(f"Checksum mismatch: {name}")
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run([
            sys.executable, "scripts/analyze_replay.py", "--offline",
            "--runs", str(ART / "replay_runs.jsonl.gz"), str(ART / "runs_gpt4omini_t1.jsonl.gz"),
            "--cases", str(ART / "cases.json"), "--index", str(ART / "fileview_index.json"),
            "--output-dir", tmp,
        ], check=True, stdout=subprocess.DEVNULL)
        recomputed = json.loads((Path(tmp) / "replay_summary.json").read_text())
    saved = json.loads((ART / "replay_summary_offline.json").read_text())
    if recomputed != saved:
        sys.exit("Recomputed replay summary differs from the archive")
    print(f"v5 archive verified: {len(checksums)} files, summary reproduced for {len(saved['configs'])} model configs")


if __name__ == "__main__":
    main()
