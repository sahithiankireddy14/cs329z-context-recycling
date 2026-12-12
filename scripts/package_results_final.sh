#!/usr/bin/env bash
set -euo pipefail

dst=artifacts/final
rm -rf "$dst"
mkdir -p "$dst/current_harnesses" "$dst/crossmodel" "$dst/current_meta"

for file in summary.json tables.md examples.json by_problem_type.json by_problem_type.md probe_cases.json \
            probe_summary.json probe_anchor_summary.json probe_runs.jsonl probe_anchor_runs.jsonl zoomin_cause_runs.jsonl; do
  cp "results/current_harnesses/$file" "$dst/current_harnesses/$file"
done
cp data/raw/current/meta/*.json "$dst/current_meta/"
cp results/crossmodel/cross_model_summary.json results/crossmodel/cross_model_tables.md results/crossmodel/history_processor_*.json "$dst/crossmodel/"

export COPYFILE_DISABLE=1
tar --exclude '*.log' --exclude 'smoke' -czf "$dst/e2e_runs.tar.gz" e2e/runs
tar --exclude '*.log' --exclude '_failed_402_credits' -czf "$dst/compaction_runs.tar.gz" e2e/compaction/runs
tar --exclude '*.log' -czf "$dst/eval_reports.tar.gz" e2e/eval e2e/compaction/eval

python - <<'EOF'
import hashlib, json
from pathlib import Path

dst = Path("artifacts/final")
files = sorted(p for p in dst.rglob("*") if p.is_file() and p.name != "checksums.json")
checksums = {str(p.relative_to(dst)): hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
(dst / "checksums.json").write_text(json.dumps(checksums, indent=1) + "\n")
print(f"{len(checksums)} files archived")
EOF
du -sh "$dst"
