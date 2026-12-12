#!/usr/bin/env bash
set -uo pipefail
cd "$(dirname "$0")/../.."
PY=external/SWE-agent/.venv/bin/python
T=e2e/compaction/tasks_compaction.json
L=e2e/compaction/queue.log
say() { echo "[$(date +%H:%M:%S)] $*" | tee -a "$L"; }
say "STEP 4: budget sweep probe"
$PY e2e/compaction/probe_budget_sweep.py --per-task 4 --budget 7 >> "$L" 2>&1; say "sweep exit $?"
say "STEP 3: hybrid summarize_views arm, 10 pilot tasks"
python3 e2e/compaction/run_compaction.py --name gpt41 --arms summarize_views --tasks 10 --tasks-file $T --budget 26 >> "$L" 2>&1; say "hybrid exit $?"
say "STEP 1a: 64k budget arms, 10 pilot tasks"
python3 e2e/compaction/run_compaction.py --name gpt41_64k --arms truncate_64k,valid_views_64k,summarize_64k --tasks 10 --tasks-file $T --budget 20 >> "$L" 2>&1; say "64k exit $?"
say "STEP 1b: extend 32k run (5 arms) toward 28 tasks"
python3 e2e/compaction/run_compaction.py --name gpt41 --arms full,truncate,valid_views,summarize,summarize_views --tasks 28 --tasks-file $T --budget 60 >> "$L" 2>&1; say "extension exit $?"
say "ANALYSIS"
$PY e2e/compaction/analyze_compaction.py --name gpt41 --arms full,truncate,valid_views,summarize,summarize_views >> "$L" 2>&1
$PY e2e/compaction/analyze_compaction.py --name gpt41_64k --full-name gpt41 --arms full,truncate_64k,valid_views_64k,summarize_64k --title "64k-char history budget" >> "$L" 2>&1
say "ALL DONE"
