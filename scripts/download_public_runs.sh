#!/usr/bin/env bash
set -euo pipefail

experiments=https://raw.githubusercontent.com/SWE-bench/experiments/main/evaluation/verified

for run in 20240402_sweagent_claude3opus 20240620_sweagent_claude3.5sonnet 20240728_sweagent_gpt4o; do
  mkdir -p "data/raw/$run/trajs"
  aws s3 sync "s3://swe-bench-submissions/verified/$run/trajs/" "data/raw/$run/trajs" --no-sign-request --only-show-errors
  curl -fL --retry 3 --silent --show-error "$experiments/$run/results/results.json" -o "data/raw/$run/results.json"
  echo "$run: $(find "data/raw/$run/trajs" -name '*.traj' | wc -l | tr -d ' ') trajectories"
done

for entry in verified/20250522_sweagent_claude-4-sonnet-20250514 verified/20251127_openhands_claude-opus-4-5 \
             bash-only/20260217_mini-v2.0.0_claude-4-6-opus bash-only/20260217_mini-v2.0.0_gpt-5-2-high; do
  run=${entry#*/}
  mkdir -p "data/raw/current/$run/trajs"
  aws s3 sync "s3://swe-bench-submissions/$entry/trajs/" "data/raw/current/$run/trajs" --no-sign-request --only-show-errors
  echo "$run: $(find "data/raw/current/$run/trajs" -type f | wc -l | tr -d ' ') files"
done

mkdir -p data/raw/current/meta
cp artifacts/final/current_meta/*.json data/raw/current/meta/
