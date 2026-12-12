# Context recycling in coding agents

Coding agents often reopen files they have already viewed. We call this context recycling, which means rereading file content that has not changed since the agent last saw it. This project asks what causes it and which harness design choices reduce it.

The slides are in [Context recycling in coding agents.pdf](<Context recycling in coding agents.pdf>) and the proposal is in [cs329z_project_proposal.pdf](cs329z_project_proposal.pdf). All saved model outputs, agent runs and result files are in the [artifacts](artifacts/) folder.

The work has four steps. We measure rereads in public SWE-bench Verified trajectories. We test causes by replaying the exact prompt before a reread with one factor changed. We probe whether the model can still recall what it is about to reread. We then change the harness and run the change end to end.

## Main results

Context recycling takes two forms. When the harness removes old tool outputs, the agent rereads because it forgot. When the harness keeps the full history, the agent rereads a smaller part of lines it still knows, usually right before an edit. We call these zoom ins.

### 1. Removing content is the largest cause

Rereads are 2.6 times as frequent when the harness had hidden the earlier view (0.293 compared with 0.113). The table shows how much the reread rate drops when one factor is changed (gpt-4o-mini, starting rate 0.198).

| Factor changed | Drop in reread rate |
|---|---:|
| Keep the full history | 0.105 |
| Give the content back with a note that the file is unchanged | 0.089 |
| Make the earlier view 3 times larger | 0.082 |
| Repeat the earlier view at the end of the context | 0.079 |
| Delete the steps in between | 0.064 |
| Add only a note that the file is unchanged | 0.043 |
| Restore the earlier view in its original place | 0.028 |

### 2. The model forgets cut content without noticing

When a view is still in the prompt, the model recalls 0.89 of its lines and rates itself 100 out of 100 sure. When the view has been cut, it recalls only 0.11 of the lines but still rates itself 78. Recall does not get worse with age as long as the view stays in the prompt (0.88 to 0.90 at every age).

### 3. Keeping valid file views fixes forgetting

We ran SWE-agent 1.1 with gpt-4.1 on 19 tasks. Keeping the latest unchanged view of each file reduced rereads of hidden views from 11 to 1. Most remaining rereads (83%) come right before an edit.

### 4. Summaries cause rereads, and adding file views back fixes it

We limited the history to 32k characters and ran gpt-4.1 on 17 tasks.

| Method | Rereads | Total cost |
|---|---:|---:|
| Full history | 20 | $10.1 |
| Truncate | 35 | $6.4 |
| Keep valid views | 94 | $6.4 |
| Summarize | 162 | $8.7 |
| Summarize and add views back | 65 | $5.4 |

### 5. With full history, rereads become zoom ins before edits

Rereads per 100 file views.

| Agent and model | Exact repeats | Zoom ins |
|---|---:|---:|
| SWE-agent 0.x with GPT-4 Turbo (2024, keeps last five outputs) | 10.8 | 2.1 |
| SWE-agent 1.0 with Claude 4 Sonnet | 1.7 | 17.5 |
| mini SWE-agent with Claude Opus 4.6 | 1.1 | 11.4 |
| mini SWE-agent with GPT-5.2 | 0.0 | 2.2 |

Between 72 and 77% of mini SWE-agent zoom ins come right before an edit. Claude Opus 4.6 recalls 0.94 of the lines it is about to zoom in on, close to the 0.98 it recalls for lines it does not revisit. In 92% of cases it says it would not look at the lines again, yet it rereads them in 6 of 8 cases when we let it act.

## Repository layout

| Path | Contents |
|---|---|
| `src/context_recycling/` | Reread detection, LLM labeling, prompt replay and the command line tool |
| `scripts/` | Downloads, measurement, replay, probes and analyses |
| `e2e/` | End to end SWE-agent runs and the fix config |
| `e2e/compaction/` | Compaction runs, configs, analyses and the recall probe |
| `e2e/swe_agent_history_processors.patch` | Our changes to SWE-agent |
| `artifacts/` | Archived results and runs |
| `tests/` | Tests |

## How to reproduce

### 1. Setup

You need Python 3.11 or newer. The end to end runs also need Python 3.12, Docker, the AWS CLI and an OpenRouter API key.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
```

Install SWE-agent 1.1.0 and apply our patch.

```bash
git clone https://github.com/SWE-agent/SWE-agent.git external/SWE-agent
git -C external/SWE-agent checkout 3ea751c087f32b16e039a2233dd6eefecef325d5
git -C external/SWE-agent apply ../../e2e/swe_agent_history_processors.patch
python3.12 -m venv external/SWE-agent/.venv
external/SWE-agent/.venv/bin/pip install -e external/SWE-agent 'swebench==5.0.2'
```

For steps that call a model, copy `.env.example` to `.env` and set `OPENROUTER_API_KEY`.

### 2. Recompute the results from the saved model outputs

This needs no API key. Every model answer and agent run we used is saved in `artifacts/`, and these commands recompute the results from them.

```bash
tar -xzf artifacts/final/e2e_runs.tar.gz
tar -xzf artifacts/final/compaction_runs.tar.gz
tar -xzf artifacts/final/eval_reports.tar.gz
PY=external/SWE-agent/.venv/bin/python
```

Result 1

```bash
python scripts/analyze_replay.py --offline \
  --runs artifacts/v5/replay_runs.jsonl.gz artifacts/v5/runs_gpt4omini_t1.jsonl.gz \
  --cases artifacts/v5/cases.json --index artifacts/v5/fileview_index.json \
  --output-dir results/replay_offline
```

Result 2

```bash
$PY e2e/compaction/probe_budget_sweep.py --offline
```

Results 3 and 4

```bash
$PY e2e/analyze_e2e.py
$PY e2e/classify_remaining_rereads.py
$PY e2e/compaction/analyze_compaction.py --name gpt41 --arms full,truncate,valid_views,summarize,summarize_views
```

Result 5 probes

```bash
python scripts/probe_current_harness.py --probe anchor --offline
python scripts/probe_zoomin_cause.py --offline
```

The table for result 5 is rebuilt from public trajectories in step 3. To confirm that results 2 to 4 match the committed ones, run `git diff --exit-code e2e/`.

### 3. Rebuild the measurements from public trajectories

This needs no API key. First the 2024 SWE-agent GPT-4 run (496 trajectories).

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
python scripts/audit_trajectory_evidence.py
python scripts/summarize_classifier_results.py
python scripts/check_history_processor.py
python scripts/build_replay_cases.py
python scripts/fetch_view_size_expansions.py
```

Then the current agents for result 5.

```bash
bash scripts/download_public_runs.sh
python scripts/current_harness_rereads.py
```

### 4. Optionally rerun the experiments that call models

This step calls models again, so it costs money and the answers will differ slightly from ours. Each command stops when it reaches its `--budget` in USD and picks up where it left off when run again.

| Experiment | Command |
|---|---|
| LLM labels | `RUN_RESULTS_DIR=results/fresh_v4 bash scripts/run_full_classifier_comparison.sh` |
| Result 1 | see the commands below the table |
| Result 2 | `external/SWE-agent/.venv/bin/python e2e/compaction/probe_budget_sweep.py --per-task 4 --budget 7` |
| Result 3 | `python e2e/run_e2e.py --budget 60` |
| Result 4 | `python e2e/compaction/run_compaction.py --name gpt41 --arms full,truncate,valid_views,summarize,summarize_views --tasks 17 --tasks-file e2e/compaction/tasks_compaction.json --budget 60` |
| Result 5 recall | `python scripts/probe_current_harness.py --probe anchor --budget 15` |
| Result 5 rereads | `python scripts/probe_zoomin_cause.py --budget 15` |

For result 1, run the baseline first so that unchanged prompts reuse its answer.

```bash
M="--model openai/gpt-4o-mini --samples 5 --temperature 1.0"
python scripts/run_replay_experiments.py --cases results/replay/cases.json $M --conditions baseline --budget 5
python scripts/run_replay_experiments.py --cases results/replay/cases.json $M --budget 40 \
  --conditions full_history,restore_prev,move_closer,remove_detour,status_note,restore_status_note,view_size
python scripts/analyze_replay.py
```
