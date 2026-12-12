#!/usr/bin/env bash
set -euo pipefail

src=results/replay
dst=artifacts/v5
mkdir -p "$dst"

python scripts/analyze_replay.py >/dev/null
for file in cases.json fileview_index.json view_size_expansions.json swebench_verified_base_commits.json \
            history_processor_check.json replay_summary.json replay_tables.md; do
  cp "$src/$file" "$dst/$file"
done
gzip -9 -n -c "$src/replay_runs.jsonl" > "$dst/replay_runs.jsonl.gz"
gzip -9 -n -c "$src/runs_gpt4omini_t1.jsonl" > "$dst/runs_gpt4omini_t1.jsonl.gz"
cp results/annotation/annotation_sheet.csv results/annotation/annotation_packet.md "$dst/"

python scripts/analyze_replay.py --offline --runs "$dst/replay_runs.jsonl.gz" "$dst/runs_gpt4omini_t1.jsonl.gz" \
  --cases "$dst/cases.json" --index "$dst/fileview_index.json" --output-dir "$dst/offline" >/dev/null
mv "$dst/offline/replay_summary.json" "$dst/replay_summary_offline.json"
rm -rf "$dst/offline"

python - <<'EOF'
import gzip, hashlib, json
from collections import defaultdict
from pathlib import Path

dst = Path("artifacts/v5")
cost = defaultdict(float); calls = defaultdict(int)
for name in ["replay_runs.jsonl.gz", "runs_gpt4omini_t1.jsonl.gz"]:
    for line in gzip.decompress((dst / name).read_bytes()).decode().splitlines():
        row = json.loads(line)
        if row.get("identical_to_baseline"):
            continue
        key = f"{row['model']}@T{row['temperature']}"
        cost[key] += row.get("cost_usd") or 0; calls[key] += 1
manifest = {
    "version": 5,
    "source_trajectories": "SWE-bench Verified 20240402_sweagent_gpt4 (gpt-4-1106-preview), 496 trajectories",
    "replayed_history_processor": "SWE-agent Last5Observations (inferred; see history_processor_check.json)",
    "replay_models_note": "gpt-4-1106-preview is not available on OpenRouter; replays use openai/gpt-4.1 (T=0, 1 sample) "
                          "and openai/gpt-4o-mini (T=1.0, 5 samples). Baseline-only runs: gpt-4o-2024-05-13 (partial), "
                          "gpt-4o-mini T=0, gpt-4.1-mini T=0.",
    "cases": "122 consensus-redundant file views + 60 seeded (329) consensus-legitimate file-view controls",
    "api_calls_including_duplicates": calls,
    "api_cost_usd_including_duplicates": {k: round(v, 2) for k, v in cost.items()},
    "duplicate_note": "The gpt-4o-mini T=1 sweep ran twice concurrently by mistake; analysis keeps the first row per "
                      "(case, condition, model, sample, temperature).",
    "conditions_identical_to_baseline": "Rows with identical_to_baseline=true reuse the baseline answer because the "
                                         "prompt was byte-identical (e.g. restoring an already-visible view).",
}
(dst / "replay_run_v5_manifest.json").write_text(json.dumps(manifest, indent=1))
checksums = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(dst.iterdir()) if p.name != "checksums.json"}
(dst / "checksums.json").write_text(json.dumps(checksums, indent=1))
print(json.dumps(manifest["api_cost_usd_including_duplicates"], indent=1))
EOF
du -sh "$dst"
