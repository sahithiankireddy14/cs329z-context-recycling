# Context recycling in coding agents

Coding agents often reopen files they have already viewed. We call this **context recycling**: rereading file content that has not changed since the agent last saw it. This repository asks what causes it and which harness design choices reduce it.

* Slides: `Context recycling in coding agents.pdf`
* Proposal: `cs329z_project_proposal.pdf`

The work has four steps. We **measure** rereads in public SWE-bench Verified trajectories, **test causes** by replaying the exact prompt before a reread with one factor changed, **probe** whether the model can still recall what it is about to reread, and **fix** the harness and run the fix end to end.

## Main results

**Context recycling takes two forms.** When the harness removes old tool outputs, rereads are forgetting. When the harness keeps full history, rereads are zoom ins on lines the agent still knows, usually right before an edit.

**1. Removing content is the largest cause.** Rereads are 2.6x as frequent when the harness had hidden the earlier view (0.293 vs. 0.113). Change in reread rate when one factor is changed (gpt-4o-mini, baseline 0.198):

| Factor changed | Change |
|---|---:|
| Full history, no collapsing | 0.105 lower |
| Content back with an "unchanged" note | 0.089 lower |
| Earlier view 3x larger | 0.082 lower |
| Repeat earlier view at end of context | 0.079 lower |
| Delete intervening steps | 0.064 lower |
| "Unchanged since step p" note only | 0.043 lower |
| Restore earlier view in place only | 0.028 lower |

**2. When a view is cut, recall collapses but the model stays sure.** A view still in the prompt is recalled at 0.89 (the model rates itself 100 out of 100 sure). A view cut from the prompt is recalled at 0.11, yet the model still rates itself 78. Recall does not decay with age while the view stays in the prompt (0.88 to 0.90 at every age).

**3. Keeping valid file views fixes forgetting.** End to end (SWE-agent 1.1, gpt-4.1, 19 tasks), keeping each file's latest still valid view cut rereads of hidden views from 11 to 1. Of the rereads that remain, 83% are followed by an edit.

**4. Summaries cause rereads, and adding views back fixes it.** Compaction at a 32k character budget (gpt-4.1, 17 tasks):

| Arm | Rereads | Total cost |
|---|---:|---:|
| Full history | 20 | $10.1 |
| Truncate | 35 | $6.4 |
| Keep valid views | 94 | $6.4 |
| Summarize | 162 | $8.7 |
| Summarize + views | 65 | $5.4 |

**5. With full history, rereads become zoom ins before edits.** Rereads per 100 file views:

| Run | Exact repeats | Zoom ins |
|---|---:|---:|
| SWE-agent 0.x + GPT-4 Turbo (2024, last five outputs kept) | 10.8 | 2.1 |
| SWE-agent 1.0 + Claude 4 Sonnet | 1.7 | 17.5 |
| mini SWE-agent + Claude Opus 4.6 | 1.1 | 11.4 |
| mini SWE-agent + GPT-5.2 | 0.0 | 2.2 |

72 to 77% of mini SWE-agent zoom ins are followed by an edit within two steps. Claude Opus 4.6 recalls 0.94 of the lines it is about to zoom in on (0.98 for a control region). In 92% of probes it says it would not view the lines again, yet it rereads them in 6 of 8 cases when allowed to act.

## Repository layout

| Path | Contents |
|---|---|
| `src/context_recycling/` | Trajectory converter, reread detector, LLM judges, replay engine, current harness parsers, CLI |
| `scripts/` | Downloads, measurement, replay, probes, analyses, verification |
| `e2e/` | End to end SWE-agent runs and the fix config |
| `e2e/compaction/` | Compaction runs, arm configs, analyses and the budget sweep probe |
| `e2e/swe_agent_history_processors.patch` | Our SWE-agent history processors (`ValidFileViewsLastN` and the compactors) |
| `artifacts/` | Archived results: measurement (`v4`), replay (`v5`), current harnesses and end to end runs (`final`) |
| `tests/` | Unit and regression tests |

## 1. Setup

You need Python 3.11 or newer. The end to end runs also need Python 3.12, Docker, the AWS CLI and an OpenRouter API key.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
```

The SWE-agent runs use SWE-agent 1.1.0 at commit `3ea751c` with our patch:

```bash
git clone https://github.com/SWE-agent/SWE-agent.git external/SWE-agent
git -C external/SWE-agent checkout 3ea751c087f32b16e039a2233dd6eefecef325d5
git -C external/SWE-agent apply ../../e2e/swe_agent_history_processors.patch
python3.12 -m venv external/SWE-agent/.venv
external/SWE-agent/.venv/bin/pip install -e external/SWE-agent 'swebench==5.0.2'
```

For steps that call a model, copy `.env.example` to `.env` and set `OPENROUTER_API_KEY`.

## 2. Verify the archived results (offline, about a minute)

No API key, downloads or Docker needed.

```bash
python -m pytest -q
python scripts/verify_results_v4.py
python scripts/verify_results_v5.py
python scripts/verify_results_final.py
```

These check the archive checksums, recompute the measurement and replay summaries from the saved model answers, and check the zoom in probe numbers.

## 3. Recompute the end to end and compaction results (no API calls)

```bash
tar -xzf artifacts/final/e2e_runs.tar.gz
tar -xzf artifacts/final/compaction_runs.tar.gz
tar -xzf artifacts/final/eval_reports.tar.gz
PY=external/SWE-agent/.venv/bin/python
$PY e2e/analyze_e2e.py
$PY e2e/classify_remaining_rereads.py
$PY e2e/compaction/analyze_compaction.py --name gpt41 --arms full,truncate,valid_views,summarize,summarize_views
git diff --exit-code e2e/
```

The last command confirms the regenerated summaries match the committed ones.

## 4. Rebuild the measurements from public trajectories (no API calls)

The 2024 SWE-agent GPT-4 run (496 trajectories):

```bash
bash scripts/download_sweagent_full.sh
python -m context_recycling.cli convert-sweagent \
  --input-dir data/raw/sweagent_gpt4_20240402/trajs \
  --results data/raw/sweagent_gpt4_20240402/results.json \
  --output data/processed/sweagent_gpt4_full_v4.jsonl
python -m context_recycling.cli detect \
  --events data/processed/sweagent_gpt4_full_v4.jsonl \
  --output results/sweagent_full_candidates_v4.jsonl
cp artifacts/v4/sweagent_full_*_predictions_v4.jsonl results/
bash scripts/check_saved_v4_results.sh
python scripts/check_history_processor.py
python scripts/build_replay_cases.py
python scripts/fetch_view_size_expansions.py
```

The current full history harnesses (Table 4 in the paper):

```bash
bash scripts/download_public_runs.sh
python scripts/current_harness_rereads.py
```

## 5. Rerun the experiments that call models

Each runner stops at its `--budget` (USD) and resumes where it left off.

| Experiment | Command |
|---|---|
| LLM judges | `RUN_RESULTS_DIR=results/fresh_v4 bash scripts/run_full_classifier_comparison.sh` |
| Cause replay (Table 2) | see below |
| Budget sweep probe (Figure 1) | `external/SWE-agent/.venv/bin/python e2e/compaction/probe_budget_sweep.py --per-task 4 --budget 7` |
| Fix end to end | `python e2e/run_e2e.py --budget 60` |
| Compaction | `python e2e/compaction/run_compaction.py --name gpt41 --arms full,truncate,valid_views,summarize,summarize_views --tasks 17 --tasks-file e2e/compaction/tasks_compaction.json --budget 60` |
| Zoom in recall probe | `python scripts/probe_current_harness.py --probe anchor --budget 15` |
| Zoom in next action replay | `python scripts/probe_zoomin_cause.py --budget 15` |

Cause replay (run `baseline` first so identical prompts reuse its answer):

```bash
M="--model openai/gpt-4o-mini --samples 5 --temperature 1.0"
python scripts/run_replay_experiments.py --cases results/replay/cases.json $M --conditions baseline --budget 5
python scripts/run_replay_experiments.py --cases results/replay/cases.json $M --budget 40 \
  --conditions full_history,restore_prev,move_closer,remove_detour,status_note,restore_status_note,view_size
python scripts/analyze_replay.py
```

## Where each result comes from

| Result | Output file |
|---|---|
| Table 2 and the 2.6x | `artifacts/v5/replay_summary.json` |
| Figure 1 | `e2e/compaction/probe_sweep_summary_gpt41.json` |
| Fix, 11 to 1 and 83% | `e2e/remaining_rereads_gpt41.json` |
| Table 3, compaction | `e2e/compaction/summary_gpt41.json` |
| Table 4, zoom ins | `artifacts/final/current_harnesses/summary.json` |
| Zoom in recall probe | `artifacts/final/current_harnesses/probe_anchor_summary.json` |
| Zoom in next action replay | `artifacts/final/current_harnesses/zoomin_cause_runs.jsonl` |
