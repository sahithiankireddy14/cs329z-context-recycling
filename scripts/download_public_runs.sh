#!/usr/bin/env bash
set -euo pipefail

for entry in verified/20250522_sweagent_claude-4-sonnet-20250514 verified/20251127_openhands_claude-opus-4-5 \
             bash-only/20260217_mini-v2.0.0_claude-4-6-opus bash-only/20260217_mini-v2.0.0_gpt-5-2-high; do
  run=${entry#*/}
  mkdir -p "data/raw/current/$run/trajs"
  aws s3 sync "s3://swe-bench-submissions/$entry/trajs/" "data/raw/current/$run/trajs" --no-sign-request --only-show-errors
  echo "$run: $(find "data/raw/current/$run/trajs" -type f | wc -l | tr -d ' ') files"
done

mkdir -p data/raw/current/meta
cp artifacts/final/current_meta/*.json data/raw/current/meta/
