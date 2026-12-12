#!/usr/bin/env bash
set -euo pipefail
arm=$1; model=$2; per=$3; total=$4; filter=$5
root=$(cd "$(dirname "$0")/.." && pwd)
out=${6:-$root/e2e/runs/$arm}
key=$(grep '^OPENROUTER_API_KEY=' "$root/.env" | cut -d= -f2- | tr -d '"'"'"' \r\n')
export OPENROUTER_API_KEY="$key"
configs=(--config "$root/external/SWE-agent/config/sweagent_0_7/07.yaml")
[ "$arm" = fix ] && configs+=(--config "$root/e2e/fix_valid_file_views.yaml")
cd "$root/external/SWE-agent"
exec .venv/bin/sweagent run-batch "${configs[@]}" \
  --instances.type swe_bench --instances.subset verified --instances.split test \
  --instances.filter "$filter" --instances.deployment.platform linux/amd64 \
  --agent.model.name "openrouter/$model" --agent.model.temperature 0 \
  --agent.model.per_instance_cost_limit "$per" --agent.model.total_cost_limit "$total" \
  --num_workers 1 --output_dir "$out"
