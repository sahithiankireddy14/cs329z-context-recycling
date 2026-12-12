#!/usr/bin/env bash
set -euo pipefail
arm=$1; model=$2; per=$3; iid=$4; out=$5
root=$(cd "$(dirname "$0")/../.." && pwd)
key=$(grep '^OPENROUTER_API_KEY=' "$root/.env" | cut -d= -f2- | tr -d '"'"'"' \r\n')
export OPENROUTER_API_KEY="$key"
mkdir -p "$out"
export COMPACTION_LOG="$out/$iid.compaction.jsonl"
cd "$root/external/SWE-agent"
exec .venv/bin/sweagent run-batch --config config/default.yaml --config "$root/e2e/compaction/$arm.yaml" \
  --instances.type swe_bench --instances.subset verified --instances.split test \
  --instances.filter "^${iid}\$" --instances.deployment.platform linux/amd64 \
  --agent.model.name "openrouter/$model" --agent.model.temperature 0 \
  --agent.model.per_instance_cost_limit "$per" --agent.model.total_cost_limit "$per" \
  --num_workers 1 --output_dir "$out"
