# Final-stage results: testing causes, recall probes, and harness fixes

This picks up where the midterm left off. At the midterm, the **measure** step was
complete: 1,545 candidate repeats were detected, and 122 file views labeled
redundant by both Jev and Mistral formed the working dataset. This document covers
the remaining proposal steps: **test causes**, **probe**, and **fix**. All numbers
come from `artifacts/v5/` and can be re-checked offline with
`python scripts/verify_results_v5.py`.

## 0. The original agent could not see half of the "redundant" rereads

The 2024 SWE-agent GPT-4 run used a history processor that replaced every
observation except the issue and the **last five** with `Old output omitted (N lines)`.
We inferred this from the recorded `tokens_sent`. Across 275 trajectories with
≥15 calls, a last-5 history gives a stable 4.09 characters per token (coefficient of
variation 0.033). A full history gives 5.49 with a CV of 0.137, and the ratio drifts
with trajectory length. Last-3 and last-8 fit worse
(`scripts/check_history_processor.py`, `artifacts/v5/history_processor_check.json`).

| File-view rereads | Earlier view collapsed at decision time |
|---|---:|
| All 585 | 240 (41.0%) |
| 122 consensus-redundant | 58 (47.5%) |
| 162 consensus-legitimate | 44 (27.2%) |

The classifiers saw the full trace, so they often called a reread "redundant" when the
agent literally no longer had the earlier output (Fisher's exact p = 0.0005 for
redundant vs. legitimate). **This is a measurement artifact in the midterm labels.**
"Already available" has to be judged against the context the agent actually had, not
against the trajectory log.

## 1. Method: counterfactual next-action replay

Each trajectory stores the exact message history, and the step-to-message mapping is
exact for all 496 trajectories. For each case we rebuild the prompt the agent saw
before the reread, with the last-5 collapsing applied. We change **one factor** and
ask a model for its next action. A deterministic detector then decides whether that
action re-reads the earlier lines: a file-view command whose predicted window overlaps
the earlier view by ≥5 lines, or an exact repeat. The window predictor reproduces
SWE-agent's real windows for 99.4% of 2,467 observed views.

- **Cases:** the 122 consensus-redundant file views, plus 60 consensus-legitimate
  file views as controls (seed 329).
- **Models:** the original `gpt-4-1106-preview` is not available on OpenRouter.
  - **gpt-4o-mini:** temperature 1, 5 samples per case, giving a per-case reread
    probability. This is the primary model.
  - **gpt-4.1:** temperature 0, 1 sample per case. This is the secondary model.
- **Statistics:** each condition is compared with baseline using an exact two-sided
  sign test over the cases whose reread rate changed (McNemar for single samples).
- **Identical prompts:** when a condition's prompt is byte-identical to baseline
  (e.g., restoring a view that was already visible), the baseline answer is reused.

### Does a modern model re-issue these rereads at all?

| Baseline reread rate | Redundant (n=122) | Legitimate (n=60) |
|---|---:|---:|
| gpt-4.1, T=0 | 8.2% | 31.7% |
| gpt-4.1-mini, T=0 | 18.0% | 40.0% |
| gpt-4o-mini, T=1 ×5 | 19.8% | 40.7% |
| gpt-4o-2024-05-13, T=0 | 33.9% (n=121) | – |

From the same contexts, every model re-reads the **legitimate** cases far more often
than the redundant ones (gpt-4.1: Fisher p = 0.0001). This is independent behavioral
evidence that the consensus labels capture something real, though the labels are not
human-validated yet (§5). Newer and stronger models reproduce fewer redundant rereads,
so part of the original behavior was specific to GPT-4 Turbo.

## 2. Test causes (gpt-4o-mini, redundant cases, 5 samples per case)

| Factor manipulated | Δ reread rate, all (n=122) | Earlier view collapsed (n=58) | Earlier view visible (n=64) |
|---|---:|---:|---:|
| Retention: restore only the earlier view, in place | −0.028 (p=0.19) | −0.059 (p=0.19) | 0 (identical prompt) |
| Retention: full history, no collapsing | **−0.105 (p<0.0001)** | **−0.162 (p=0.0002)** | −0.053 (p=0.049) |
| Distance: repeat the earlier view at the end of the context | **−0.079 (p=0.0009)** | **−0.134 (p=0.002)** | −0.028 (p=0.19) |
| Task switching: delete the intervening steps | **−0.064 (p=0.008)** | −0.103 (p=0.06) | −0.028 (p=0.09) |
| Uncertainty: truthful "unchanged / modified since step p" note | −0.043 (p=0.049) | −0.069 (p=0.17) | −0.019 (p=0.24) |
| Retention + uncertainty note | **−0.089 (p=0.0001)** | **−0.148 (p<0.0001)** | −0.034 (p=0.26) |
| View size: earlier view 3× larger (n=98 with verified file content) | **−0.082 (p=0.0005)** | −0.098 (p=0.02) | −0.062 (p=0.02) |

Baselines: 0.198 overall, 0.293 when the view was collapsed, 0.113 when it was visible.

With gpt-4.1 the baseline is lower (8.2%), so the tests have less power, but the
pattern is the same:
- Repeating the earlier view at the end removes **all 10** rereads (10↓/0↑, p = 0.002).
- A 3× view removes all 8 eligible ones (p = 0.008).
- The status note gives 7↓/1↑ (p = 0.07).
- Restoring the view in place gives only 5↓/2↑.

**Interpretation.**
1. **Losing content to collapsing is the biggest single cause.** Rereads are about 2.6×
   as frequent when the earlier view was collapsed (0.293 vs. 0.113), and putting the
   content back removes about half of them.
2. **Where the content sits matters, not only whether it is present.** Restoring the one
   earlier view in place barely helps. Repeating it at the end, or restoring the whole
   history, helps a lot. Two reasons are plausible. Many collapsed cases involve the agent
   looking at *other regions* of the same file in between (38 of 58), and those views
   are collapsed too. Content in the middle of a long context is also used less reliably
   (Liu et al., 2023).
3. **View size matters even when the earlier view was visible** (−0.062, p = 0.02).
   Some rereads come from navigating within a narrow 100-line window.
4. **Task switching and uncertainty have smaller effects.** A truthful "unchanged" note
   on its own helps only slightly. It helps much more when the content is also present,
   because a note can't replace content the agent cannot see.

## 3. Recall probe

Just before the reread, we ask the model to reproduce 20 lines of the earlier view
verbatim and to rate its confidence.

| | Visible: exact recall | Visible: confidence | Collapsed: exact recall | Collapsed: confidence | Collapsed: confident (≥80) but ≤20% recall |
|---|---:|---:|---:|---:|---:|
| gpt-4.1 | 0.863 | 0.996 | **0.056** | 0.736 | **68.6%** |
| gpt-4o-mini | 0.448 | 0.926 | **0.035** | 0.896 | **93.1%** |

- **Collapsed rereads are true forgetting, not distrust.** Every gpt-4.1 reread of a
  collapsed redundant case was preceded by near-zero recall (7/7), and the same holds
  for gpt-4o-mini (28/28).
- **Models don't know what they have lost.** Asked why they would view the file again,
  models almost never say the content is unavailable (gpt-4o-mini: 3/350 collapsed
  probes). Their stated confidence stays high even when recall is near zero.
- **When the view was visible, some rereads are distrust or habit.** gpt-4.1 had high
  recall before 2 of its 3 visible redundant rereads. gpt-4o-mini's visible rereads were
  mixed: 6 remembered, 8 partial, 8 forgot. Its exact recall is weak even when the lines
  are visible.

## 4. Fix: harness interventions

Each fix is a general rule applied to the whole history, not a per-case edit. We
evaluate each on two things: redundant rereads (want ↓) and the legitimate controls
(want no change).

| Harness | Redundant, all | Redundant, collapsed | Legitimate, all | Legitimate, collapsed | Prompt size over all 496 runs |
|---|---:|---:|---:|---:|---:|
| Baseline (last-5) | 0.198 | 0.293 | 0.407 | 0.533 | 1.000 |
| **A2: keep every still-valid, uncovered file view** | **0.128 (p=0.005)** | **0.155 (p=0.002)** | 0.403 (p=1.0) | 0.483 | **1.076** |
| A1: keep only the latest valid view per file | 0.167 (p=0.12) | 0.234 | 0.400 | 0.533 | 1.022 |
| B: label collapsed outputs (file, lines, unchanged/modified) | 0.182 (p=1.0) | 0.269 | 0.410 | 0.483 | ≈1.000 |
| A2 + B | 0.146 (p=0.10) | 0.166 (p=0.007) | 0.383 | 0.417 | ≈1.076 |
| Full history (reference) | 0.093 (p<0.0001) | 0.131 | 0.430 | 0.417 | 1.327 |

Rates are for gpt-4o-mini; gpt-4.1 shows the same direction (A2: 7↓/2↑, legitimate
19 → 18 of 60).

- **Fix A2 (file-validity-aware retention) is the recommended change.** A view stays
  in context until the file is edited (successful or unknown edit/create), or until a
  later view covers the same lines.
  - Deterministically, it brings back the earlier view in 49 of 58 collapsed redundant
    cases. The other 9 had real intervening edits, so withholding the stale view is
    correct. It brings it back in only 2 of 12 collapsed legitimate cases; the other 10
    had edits.
  - It gets about 85% of full history's reduction on collapsed cases (−0.138 vs.
    −0.162), with roughly a quarter of the extra prompt (+7.6% vs. +32.7%).
  - It leaves legitimate rereads unchanged (0.407 → 0.403).
  - When A2 removes a reread, the most common next action is an **edit**, followed by a
    targeted search.
- **A1 is too coarse.** SWE-agent shows 100-line windows, so one view per file misses
  the cases where the agent returns to a different region of the same file.
- **B (labels without content) does nothing.** Telling the agent *what* was omitted
  doesn't help; it needs the content itself. This agrees with the probe results.
- **Cost trade-off, stated honestly.** Calls that issued consensus-redundant file-view
  rereads make up only **1.5%** of baseline prompt characters; all file-view rereads
  make up **7.0%**. On per-call prompt size alone, A2's +7.6% is break-even at best. Its
  case rests on fewer wasted steps and on not editing from forgotten code, and only
  end-to-end runs can measure that (§4c).

## 4b. Does the pattern generalize? Other public SWE-agent runs

Three more public SWE-bench Verified submissions use the same 2024 SWE-agent harness:
the 100-line viewer, with last-5 history confirmed by the same token-count test
(`results/crossmodel/history_processor_*.json`). The detector was run on each, with no
API calls. The "hazard" is the reread rate at distance *d*: rereads *d* steps after a
view, divided by the number of views that have a step *d* later. Normally it falls
with distance. If hiding causes rereads, it should jump at *d* = 6, the first step at
which the earlier view is hidden.

| Run | Trajectories | Resolved | Rereads per 100 views | Rereads after view hidden | Hazard d=5 → d=6 | p |
|---|---:|---:|---:|---:|---|---:|
| GPT-4 (original) | 496 | 22.6% | 23.7 | 41.0% | 0.013 → 0.023 (1.7×) | 0.02 |
| GPT-4o | 465 | 24.9% | 32.2 | 55.5% | 0.019 → 0.038 (2.0×) | 0.0005 |
| Claude 3.5 Sonnet | 500 | 33.6% | 47.2 | 71.1% | 0.030 → 0.035; keeps rising to 0.055 at d=8 | 0.26 |
| Claude 3 Opus | 443 | 15.1% | 22.0 | 36.5% | 0.022 → 0.016 (none) | 0.32 |

- **The GPT models show a clear jump right where the view gets hidden.** For GPT-4o
  the reread rate doubles at d = 6, even though it otherwise falls with distance.
- **Claude 3.5 Sonnet re-reads the most.** 71% of its rereads come after the view was
  hidden, and its hazard rises from d = 5 to d = 8 rather than jumping at one step.
- **Claude 3 Opus shows no effect.**
- **Overall:** the "re-reading what the harness hid" pattern appears in 3 of 4 models,
  with different shapes, so it is not specific to GPT-4.
- **Resolution and rereads.** In all four runs, trajectories that contain rereads are
  resolved less often. That is confounded: harder tasks run longer and reread more.

Reproduce with `scripts/cross_model_rereads.py`, after downloading, converting, and
detecting each run as in the README.

## 4c. End-to-end comparison on SWE-bench Verified (gpt-4.1, 19 tasks)

**Setup**
- **Harness.** The fix was ported into SWE-agent 1.1 as a history processor
  (`ValidFileViewsLastN`, type `valid_file_views`). The patch is in
  `e2e/swe_agent_history_processors.patch`.
- **Arms.** Both arms used SWE-agent's bundled 0.7 config
  (`config/sweagent_0_7/07.yaml`: 100-line windowed tools, last-5 history) with
  gpt-4.1 at temperature 0 and a $1 cap per task. The fix arm adds
  `e2e/fix_valid_file_views.yaml`.
- **Tasks.** The 20 SWE-bench Verified instances whose GPT-4 trajectories had the most
  consensus-redundant rereads (`e2e/tasks.json`).
  - `sympy__sympy-20428` was excluded for infrastructure reasons: SWE-ReX's image
    build hung twice under x86 emulation, before either arm took a step.
  - On `django__django-11734`, the baseline arm hit the $1 cap after 47 steps without
    submitting. It is counted as unresolved.
- **Scoring.** Patches were scored with the SWE-bench harness, under x86 emulation on
  Apple Silicon. Orchestration is in `e2e/run_e2e.py`, analysis in `e2e/analyze_e2e.py`,
  and outputs in `artifacts/v5/e2e/`.

**Results.** p-values are paired per task: exact McNemar for resolution, exact sign
test for the rest.

| | Baseline (last-5) | Fix (valid file views) | Tasks where fix is lower / higher | p |
|---|---:|---:|---|---:|
| Resolved | 10/19 | 11/19 | only baseline 1 / only fix 2 | 1.00 |
| Steps (total) | 453 | 409 (−10%) | 13 / 5 | 0.096 |
| Cost (total) | $5.69 | $6.06 (+6%) | 9 / 10 | 1.00 |
| Prompt tokens (total) | 5.50M | 5.67M (+3%) | 10 / 9 | 1.00 |
| File-view rereads | 37 | 29 (−22%) | 6 / 5 | 1.00 |
| …after the earlier view was hidden | 18 | 15 | 4 / 5 | 1.00 |
| …unchanged, no edit in between | 30 | 23 (−23%) | 7 / 2 | 0.18 |

**Reading.**
- **Direction.** Every efficiency metric moves the way the replay predicted: fewer
  steps, fewer rereads, and fewer unchanged no-edit rereads. Resolution is one task
  higher.
- **Significance.** No difference is statistically significant at n = 19. Steps come
  closest: the fix took fewer steps on 13 tasks and more on 5 (p = 0.096).
- **Cost.** The fix keeps more views in context, so each call costs more. Fewer steps
  roughly cancel this out: total prompt tokens rose 3% and cost rose 6%.
- **Variance.** Individual tasks swing a lot.
  - `sympy__sympy-16766`: the baseline took 55 steps with 5 rereads; the fix took 12
    steps with none. Both arms resolved it.
  - `django__django-11734`: the baseline ran out of budget at 47 steps; the fix
    submitted at 35.
  - `django__django-16454`: the baseline resolved it in 14 steps; the fix wandered
    for 37 steps and failed.
  - `matplotlib__matplotlib-20488`: resolved only by the fix, which used 37 steps
    against the baseline's 19.

  Some of this variance is plain trajectory divergence. At T = 0 a single changed
  token early on sends the two arms down different paths.
- **Why the effect is small.** gpt-4.1 rereads much less than the original GPT-4: about
  2 rereads per task, against 4–5 in the original trajectories for these tasks. So the
  fix has less to act on.
- **Conclusion.** The end-to-end run agrees with the replay result in direction. Detecting
  a task-success difference of this size would take far more tasks, or a model that
  rereads more.

## 4d. Current harnesses (2025–26): do redundant rereads still happen?

**Data.** Public SWE-bench Verified trajectories from four current runs, about 500 tasks
each. None of these harnesses hides earlier output:

| Run | History handling |
|---|---|
| SWE-agent 1.0 + Claude 4 Sonnet | full history (`cache_control` only) |
| mini-SWE-agent 2.0 + Claude Opus 4.6 | full linear history, bash only |
| mini-SWE-agent 2.0 + GPT-5.2 (high) | full linear history, bash only |
| OpenHands + Claude Opus 4.5 | export drops shell commands |

The parser is `src/context_recycling/current_harnesses.py`; the analysis is
`scripts/current_harness_rereads.py`, with outputs in `results/current_harnesses/`.

**Definition.** A *nothing-new reread* is a file view whose every line was already shown
earlier with identical content, with no edit to that file in between. These rereads are
split into exact repeats (same range as an earlier view) and *zoom-ins* (a narrower slice
of content already shown).

| Run | Nothing-new / 100 views | Exact repeats | Zoom-ins | Trajectories with ≥1 |
|---|---:|---:|---:|---:|
| SWE-agent 0.x + GPT-4 Turbo, Last-5 (2024) | 12.9 | 10.8 | 2.1 | 23% |
| SWE-agent 1.0 + Claude 4 Sonnet | 19.2 | 1.7 | 17.5 | 83% |
| mini-SWE-agent 2.0 + Claude Opus 4.6 | 12.5 | 1.1 | 11.4 | 61% |
| mini-SWE-agent 2.0 + GPT-5.2 (high) | 2.2 | 0.0 | 2.2 | 17% |
| OpenHands + Claude Opus 4.5 (shell steps assumed non-editing) | 19.0 | 2.1 | 16.9 | 85% |

- **OpenHands is only an upper bound.** If any shell step may edit, its rate falls to
  0.9 per 100 views.
- **Exact repeats.** These, the 2024 pattern, nearly disappear once nothing is hidden.
- **Zoom-ins.** These remain common for Claude-based agents.

**Recall probe at zoom-ins.** The setup:
- **Model.** `claude-opus-4.6`, the model that produced the mini-SWE-agent trajectories.
- **Cases.** 60 zoom-ins: 30 where the content was last shown ≤ 5 steps earlier, 30 more
  than 5 steps earlier.
- **Prompt.** The exact message history before the zoom-in.
- **Control.** At the same step, a region shown at a similar distance that the agent never
  views again.

**First probe (recite lines N–M).** It misleads in this harness. `sed -n` output carries
no line numbers, so the model often recalls the right code shifted by a line, or cannot
place line N inside a large block. Its exact-number score is about 0.35 for both arms. With
a constant line offset allowed, the score is 0.75–0.83 for cases and about 0.67 for
controls.

**Second probe (anchor).** The model is shown one line it saw and asked for the lines that
followed. It was scored on 53 complete pairs (`scripts/probe_current_harness.py --probe
anchor`; budget stop):

| | Zoom-in region | Control region |
|---|---:|---:|
| Mean verbatim recall | 0.94 | 0.98 |
| …content last shown ≤ 5 steps earlier | 0.97 | 1.00 |
| …content last shown > 5 steps earlier | 0.90 | 0.96 |
| Confidence | 91 | 89 |
| Would view again | 8% | 0% |

The case/control difference is not significant (sign test p = 0.55).

**Why zoom in if the content is remembered?** Zoom-ins are mostly the step just before an
edit. They are followed by an edit to the same file within two steps in:
- 72% of mini-SWE-agent + Claude Opus 4.6 zoom-ins (vs. 21% for other views);
- 77% of mini-SWE-agent + GPT-5.2 zoom-ins (vs. 16%);
- 28% of SWE-agent 1.0 zoom-ins (vs. 12%).

In mini-SWE-agent, 30% (Claude) and 58% (GPT-5.2) of zoom-ins add line numbers (`nl -ba`
or `cat -n`) to content first read without them.

**Reading.** In current full-history harnesses, rereads are mainly about getting ready to
edit: the agent fetches exact text or line numbers right before writing an edit. They are
not forgetting. The forgetting mechanism from §2–3 depends on a harness that hides
content. Where history is kept, recall of earlier views is high even 6–30 steps later.
These rereads are also cheap: they repeat 4–9% of viewed lines, against 18% in 2024.
Probe spend was $15.17.

## 4e. Which problems trigger rereads, and what is left under the fix?

**Q2: problem type** (`scripts/reread_by_problem_type.py`;
`results/current_harnesses/by_problem_type.md`). The metric is nothing-new rereads per
100 file views. It is split by:
- SWE-bench Verified's human difficulty estimate;
- the size of the reference fix;
- repository;
- resolved vs. unresolved;
- trajectory length.

Ratios for difficulty, fix size and resolution are Mantel-Haenszel estimates, stratified
by length tertile. Confidence intervals come from a trajectory bootstrap.

| Run | ≥1 h vs <15 min | larger fix vs 1 file ≤10 lines | unresolved vs resolved | long vs short trajectory |
|---|---:|---:|---:|---:|
| SWE-agent 0.x + GPT-4 Turbo (2024, Last-5) | 1.09 [0.62–1.80] | 0.85 [0.59–1.23] | 1.16 [0.69–3.25] | **4.06 [2.30–8.90]** |
| SWE-agent 1.0 + Claude 4 Sonnet | 1.16 [0.84–1.58] | 1.07 [0.92–1.26] | 1.10 [0.93–1.27] | 0.86 [0.73–1.04] |
| mini-SWE-agent 2.0 + Claude Opus 4.6 | 0.87 [0.60–1.25] | 0.85 [0.72–1.01] | 0.91 [0.75–1.09] | 1.41 [1.08–1.84] |
| mini-SWE-agent 2.0 + GPT-5.2 | 1.22 [0.49–2.46] | 1.20 [0.81–1.80] | 1.06 [0.67–1.63] | 0.97 [0.57–1.94] |
| OpenHands + Claude Opus 4.5 (upper bound) | 1.19 [0.98–1.45] | 1.12 [0.99–1.26] | 1.03 [0.91–1.17] | 1.40 [1.23–1.63] |

- **Problem type barely matters.** Difficulty, fix size and repository change the rate
  little; every difficulty and fix-size interval includes 1.
- **Length matters only under hiding.** In the 2024 Last-5 run, long trajectories reread
  4× as often per view as short ones (17.1 vs. 4.2 per 100 views). Hidden content piles up
  as a run grows. In full-history harnesses the length effect is 0.86–1.41.
- **The raw link to failure is a length effect.** In 2024, unresolved tasks reread more
  (13.6 vs. 7.8), but after adjusting for length the ratio is 1.16, with an interval that
  includes 1.
- **The model matters most.** At every difficulty level, GPT-5.2 rereads at about 2 per
  100 views and Claude agents at 11–20.

**Q3: rereads left under the fix** (`e2e/classify_remaining_rereads.py`). Each
end-to-end reread is classified by replaying that arm's actual history processor on the
exact history before the reread.

| Arm | Rereads | After an edit (legitimate) | Earlier view hidden | Visible, same window | Visible, overlapping window | Followed by an edit of that file within 2 steps |
|---|---:|---:|---:|---:|---:|---:|
| Baseline (Last-5) | 37 | 7 | 11 | 3 | 16 | 27 |
| Fix (valid file views) | 29 | 6 | **1** | 5 | 17 | 24 |

- **The fix removes the forgetting-type rereads,** from 11 to 1.
- **The rest are present in both arms.** These are rereads of content still in view:
  22 under the fix vs. 19 in the baseline. 83% of the fix arm's rereads are followed
  within two steps by an edit to the same file.
- **The cause is the 0.7 tool design.** Its `edit` command works on the currently open
  file by line number, so the agent runs `open`/`goto` to position the window before
  editing. That is the same pre-edit pattern as the zoom-ins in current harnesses (§4d).

## 4f. Compaction pilot: does context pressure bring forgetting back in a current harness?

**Setup** (`e2e/compaction/`).
- **Harness and model:** SWE-agent 1.1's current default config (`str_replace_editor`,
  function calling) with gpt-4.1 at T = 0, a $1.50 cap per task, on the first 10 tasks of
  `e2e/tasks.json`.
- **Arms:** the only difference between arms is the history processor.
  - **full:** the default config, keeping full history.
  - **Three budgeted arms:** each caps history (everything except the system prompt and
    task) at 32k characters (about 8k tokens).
    - **truncate:** elide the oldest tool outputs first.
    - **valid_views:** evict other outputs first, then stale file views, and only then
      still-valid views.
    - **summarize:** replace older steps with a gpt-4.1 summary and keep the newest 16k
      characters verbatim, like OpenHands' and Claude Code's compaction.
- **Implementation:** the processors are `BudgetTruncate`, `BudgetValidViews` and
  `BudgetSummarize`, added to `external/SWE-agent/sweagent/agent/history_processors.py`.
- **Why this budget:** uncompacted histories reached 100k+ characters, so the budget binds
  midway through most tasks.
- **Classifying rereads:** each nothing-new reread is classified by what the model actually
  saw at that step. For truncate and valid_views the processor is replayed; for summarize
  the logged cut points are used. Total spend was $17.58 for the agent runs plus $1.22 for
  the probe.

| Arm | Resolved | Steps | Cost | Prompt tokens | Nothing-new rereads | …earlier view hidden | …visible | Compactions |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| full | 5/10 | 282 | $5.73 | 6.92M | 17 | 0 | 17 | – |
| truncate | 5/10 | 342 | $3.66 | 2.48M | 30 | 15 | 15 | – |
| valid_views | 6/10 | 338 | $2.84 | 2.26M | 22 | 10 | 12 | – |
| summarize | 5/10 | 488 | $5.35 | 3.35M | 72 | 33 | 39 | 55 |

- **Cost.** valid_views was cheaper than full on 9 of 10 tasks (sign test p = 0.02),
  and it solved one task more.
- **Summarization saved nothing.** It took 73% more steps than full (more steps on 8 of 10
  tasks, p = 0.11), and it reread the most. Two of its runs became loops of 121 and 127
  steps that went back over code the summaries had dropped. Full history needed 23 and 42
  steps on those tasks.

**Recall probe after compaction** (`e2e/compaction/probe_compaction.py`). The probe points
are steps where an earlier, unchanged file view was no longer in the prompt.
- **Prompt:** the exact compacted prompt is rebuilt, with tool calls flattened to text.
- **Question:** gpt-4.1 is asked to recite 20 numbered lines, and to give its confidence
  and whether it would view them again.
- **Control:** a still-visible view at the same step.
- **Scoring:** answers in either `N:code` or `N<TAB>code` form are accepted.

| Arm | Probe | n | Recall | Confidence | Would view again | Overconfident (≥ 70 confidence, < 0.5 recall) |
|---|---|---:|---:|---:|---:|---:|
| truncate | hidden | 24 | 0.12 | 85 | 17% | 71% |
| truncate | visible | 24 | 0.88 | 100 | 0% | 12% |
| valid_views | hidden* | 16 | 0.56 | 88 | 12% | 31% |
| valid_views | visible | 16 | 0.94 | 100 | 0% | 6% |
| summarize | hidden | 16 | 0.08 | 50 | 62% | 38% |
| summarize | visible | 16 | 0.66 | 99 | 6% | 31% |

\*Under valid_views, a "hidden" view was usually dropped because a later view covered it,
so the lines were often still visible elsewhere in the prompt.

**Reading.**
- **Unnoticed forgetting returns under pressure.** Truncation, the common default, gives
  the same pattern as the 2024 Last-5 harness: near-zero recall with high confidence.
- **Summarization trades one failure for another.** The summary tells the model that
  content was removed, so its confidence falls to 50 and it says it would view the file
  again 62% of the time. Calibration improves, but the model then really does reread,
  which produced the loops and the extra steps.
- **valid_views gives the best trade-off.** Under the same budget it keeps the content the
  agent still needs, and it had the lowest cost with no loss in resolution. *At 17 tasks
  this does not hold up: valid_views ties truncation on cost and does not solve more
  (§4g).*
- **Caveat.** Ten tasks and one model make this a pilot. The 32k budget is tight compared
  with real compaction thresholds.

## 4g. Follow-ups: budget sweep, a hybrid compactor, a 64k budget, and 17 tasks

**What ran** (`e2e/compaction/queue.sh`; log `e2e/compaction/queue.log`).
1. **Budget sweep.** A probe-only experiment with no new agent runs.
2. **A hybrid compactor, `summarize_views`.** It works like summarize, but file views folded
   into the summary that are still valid (file not edited since, not covered by a later
   view) are re-inserted verbatim after the summary.
   - They are added newest first, up to 8k characters.
   - Implemented as `BudgetSummarizeKeepViews` in `history_processors.py`.
3. **The three compacted arms at a 64k-character budget** (about 16k tokens), on the 10
   pilot tasks.
4. **All five arms at 32k, extended toward 28 tasks.**
   - The task list is `e2e/compaction/tasks_compaction.json`: the 19 e2e tasks, then 9
     seeded extra Verified tasks with a single gold file.
   - **Outage:** OpenRouter credits ran out during task 18. All 11 remaining tasks
     failed in every arm with HTTP 402.
   - Those runs are kept in `e2e/compaction/runs/_failed_402_credits/` and excluded, which
     leaves **17 tasks complete in all 5 arms**.
   - On resume, the full arm of django-15629 was rerun because its pilot run had no saved
     patch. That run took 65 steps instead of 42.
- **Spend:** about $39.5 in total.
  - $21.3 on the 32k runs (including the hybrid on the pilot tasks);
  - $13.7 on the 64k runs;
  - $4.45 on the sweep.

### Budget sweep: forgetting is all-or-nothing

`e2e/compaction/probe_budget_sweep.py`, results in `probe_sweep_summary_gpt41.json`.
- **Sample points:** 49 steps from real agent histories in the pilot trajectories. At each,
  a still-valid file view would be elided by truncation at 16k characters.
- **Prompts:** the prompt is rebuilt under oldest-first truncation at 16k, 32k, 64k and
  128k characters (only budgets smaller than the history), and under full history.
- **Question:** gpt-4.1 recites 20 lines of that view, as in §4f. That gives 195 probes.

| Condition | n | Share of probes where the view is hidden | Recall | Confidence | Would view again |
|---|---:|---:|---:|---:|---:|
| full history | 49 | 0% | 0.90 | 100 | 2% |
| truncate 128k | 20 | 5% | 0.85 | 100 | 0% |
| truncate 64k | 35 | 14% | 0.74 | 96 | 3% |
| truncate 32k | 42 | 38% | 0.63 | 88 | 14% |
| truncate 16k | 49 | 100% | 0.09 | 81 | 24% |
| **view in prompt** (any budget) | 124 | – | **0.89** | **100** | 1% |
| **view truncated away** (any budget) | 71 | – | **0.11** | **78** | 27% |

- **No gradual decay.** While a view is still in the prompt, recall stays at 0.88–0.90
  whether it is under 16k or over 64k characters old.
- **Once the view is gone, recall drops to about 0.1,** while confidence stays at about 78.
  68% of these answers are confident (≥ 70) but wrong (< 0.5 recall).
- **The budget only sets how often a needed view is removed.** It does not change how
  much the model forgets when that happens.

### 32k budget, 17 tasks, five arms

`e2e/compaction/tables_gpt41.md`.

| Arm | Resolved | Steps | Cost | Nothing-new rereads (per 100 views) | …earlier view hidden | Compactions |
|---|---:|---:|---:|---:|---:|---:|
| full | 9/17 | 574 | $10.14 | 20 (13.4) | 0 | – |
| truncate | 10/17 | 609 | $6.41 | 35 (18.8) | 16 | – |
| valid_views | 9/17 | 648 | $6.42 | 94 (37.5) | 35 | – |
| summarize | 7/17 | 879 | $8.68 | 162 (38.8) | 85 | 93 |
| **summarize_views** (hybrid) | 8/17 | 676 | **$5.43** | 65 (32.0) | 25 | 65 |

Compared with full history (tasks where the arm cost less / more, with sign-test p):

| Arm | Cost less / more | p |
|---|---:|---:|
| truncate | 14 / 3 | 0.01 |
| valid_views | 13 / 4 | 0.05 |
| summarize | 10 / 7 | 0.63 |
| summarize_views | 16 / 1 | < 0.001 |

- **No arm's resolution differs from full by more than 2 tasks,** which is noise at
  n = 17.
- **The pilot's valid_views advantage did not replicate.**
  - valid_views ties truncation on cost and resolution.
  - Its reread count is dominated by one loop: django-11299 took 111 steps, with 25 + 38
    rereads.
  - The pilot's "valid_views is best" reading (§4f) should be dropped.
- **Summarization is the clear loser,** with the most steps, the most rereads and the fewest
  solves.
  - It looped on matplotlib-20676 (127 steps), django-15629 (121) and django-11299 (198).
- **The hybrid fixes most of summarization's loops.**
  - The same three tasks took 18, 86 and 121 steps.
  - Nothing-new rereads fell from 162 to 65, and rereads of hidden views from 85 to 25.
  - Total steps were close to full history (676 vs. 574).
  - It was the cheapest arm, cheaper than full on 16 of 17 tasks.

### 64k budget, 10 pilot tasks

`e2e/compaction/tables_gpt41_64k.md`. The full arm is shared with the 32k run.

| Arm | Resolved | Steps | Cost | Nothing-new rereads | …earlier view hidden | Compactions |
|---|---:|---:|---:|---:|---:|---:|
| full | 5/10 | 305 | $5.77 | 11 | 0 | – |
| truncate_64k | 5/10 | 343 | $3.65 | 15 | 1 | – |
| valid_views_64k | 4/10 | 354 | $3.80 | 18 | 0 | – |
| summarize_64k | 3/10 | 561 | $6.25 | 78 | 22 | 25 |

- **Truncation-driven forgetting nearly disappears at 64k.** Only 1 reread of a hidden
  view remains, and truncation matches full history on resolution at 63% of the cost.
  This is what the sweep predicts, since few needed views fall outside a 64k window.
- **Summarization still loops at the looser budget.** It took 130, 127 and 128 steps on
  sphinx-8721, sympy-16766 and django-15629, and lost 2 tasks that full history solved.
  The problem is the summary step itself, not the tightness of the budget.

### What the follow-ups change

1. **The model forgets dropped content and doesn't notice.** This is the robust result.
   Across 2024 Last-5, the §4f probe and this sweep, a removed view is recalled at about
   0.1 with high confidence, while a present view is recalled at about 0.9 at any age.
2. **How often forgetting happens depends on the compactor and budget.** Truncation
   causes it at tight budgets and barely at all at 64k. Choosing which outputs to evict
   (valid_views) gave no reliable gain over plain truncation.
3. **LLM summarization is the costly compactor,** at both budgets. The model knows content
   was removed, so it rereads, which leads to loops.
4. **Re-inserting still-valid file views after the summary fixes most of that.**
   - That turns the original fix ("keep the latest valid view of each file") into a design
     recommendation for summarizing compactors, where it pays off most.
   - Re-inserting into truncation added little.
5. **Caveats.** One model (gpt-4.1), 17 and 10 tasks, and no significant resolution
   differences. The 11 credit-failed tasks can be resumed with
   `e2e/compaction/run_compaction.py --name gpt41 --arms full,truncate,valid_views,summarize,summarize_views --tasks 28 --tasks-file e2e/compaction/tasks_compaction.json`
   once credits are topped up. The failed runs were moved out of the run directory, so
   the runner treats them as not yet run.

## 5. Human validation (success criterion κ ≥ 0.7): kit ready, labels pending

`artifacts/v5/annotation_sheet.csv` and `annotation_packet.md` contain 100 blind items:
- 70 sampled uniformly from all 1,545 candidates, for κ.
- 30 sampled from the consensus file views, for the precision of the working dataset.

Each item shows whether the earlier output was collapsed. Fill in `human_label` (and
optionally `still_redundant_given_collapse`), then run
`python scripts/score_human_labels.py`. Model labels are hidden. **No human labels have
been created; that step needs a person.**

## 6. Taxonomy of reread factors (instructor feedback on §3.2)

| Family | Factor | Tested here | Finding |
|---|---|---|---|
| Context retention | Observation collapsing / history truncation | Yes | Largest effect |
| | Position / distance of earlier content | Yes | Large effect; position matters beyond presence |
| | Context length / dilution | Indirectly (full-history condition) | – |
| Viewer design | Window size (100 lines) | Yes | Significant, even when the view was visible |
| | Navigation semantics (goto/scroll offsets, overlap) | Partly (13 of 21 strict matches use goto/scroll) | – |
| State signals | Freshness / "unchanged since" signal | Yes | Small alone; helps with content |
| | Edit-echo windows (edit output shows the file) | No | – |
| Task structure | Task switching / detours | Yes | Moderate |
| | Failed edits and syntax-error loops | No (evidence groups only) | – |
| Model behavior | Distrust / verification habit | Probe | A minority of visible-view rereads |
| | Miscalibrated memory (doesn't know what is lost) | Probe | Strong: high confidence, near-zero recall |
| | Model generation | Baselines across 4 models | Stronger models reread less |
| Prompting | Demonstration/system prompt encouraging "open first" | No | – |

## 7. Limitations

- **The end-to-end comparison is small.** The proposal planned 50 SWE-bench Verified
  tasks; §4c ran 19 (one more was excluded for infrastructure). It used one model and
  one seed, and the tasks were chosen for having many rereads. Its effects agree in
  direction with the replay but are not significant. The binding constraint was
  disk, not API cost: each x86 task image is about 8 GB under emulation.
- **Replay models differ from the original.** `gpt-4-1106-preview` is not available.
  The effects replicate across two models, but their magnitudes are model-specific.
- **The set of conditions is fixed.** The "move closer" condition adds a harness note,
  which may also act as a cue. The view-size condition applies only where the file at
  the base commit matches the earlier view exactly (98 of 122 redundant cases).
- **Multiple comparisons.** About 7 cause conditions × 3 strata × 2 models; treat
  p ≈ 0.05 results as suggestive. The headline effects (p ≤ 0.002) survive Bonferroni
  within each model.
- **The labels themselves are unvalidated** until human annotation is done (§5). §0
  shows they confound "redundant" with "collapsed".
- **Spending.** The e2e runs recorded $11.75 in completed trajectories. Arms that
  were interrupted and rerun added an unrecorded amount on top. Replay API spend was
  $76.64. About $13 of it was a gpt-4o-mini
  sweep accidentally run twice concurrently; the analysis drops the duplicate samples.

## Reproduce

```bash
python scripts/verify_results_v5.py            # offline: checksums + recomputed summary
# Full pipeline (needs data download and OPENROUTER_API_KEY):
python scripts/check_history_processor.py
python scripts/build_replay_cases.py
python scripts/fetch_view_size_expansions.py
python scripts/run_replay_experiments.py --cases results/replay/cases.json --conditions baseline --budget 5
python scripts/run_replay_experiments.py --cases results/replay/cases.json --budget 40 \
  --conditions full_history,restore_prev,move_closer,remove_detour,status_note,restore_status_note,view_size,harness_file_memory,harness_valid_views,harness_annotated_stub,harness_file_memory_annotated,harness_valid_views_annotated,probe
python scripts/analyze_replay.py
```

Run `baseline` before the other conditions so prompts identical to baseline can reuse
its answer. Use `--model openai/gpt-4o-mini --samples 5 --temperature 1.0` for the
primary configuration.
