# Replay results

## Was the earlier view still in context? (SWE-agent Last-5 history)

| File-view rereads | Collapsed | Visible | Collapsed share |
|---|---:|---:|---:|
| consensus_legitimate | 44 | 118 | 27.2% |
| all_file_views | 240 | 345 | 41.0% |
| other_or_disagreement | 138 | 163 | 45.8% |
| consensus_redundant | 58 | 64 | 47.5% |

## openai/gpt-4.1@T0.0 (1 sample(s) per case)

| Stratum | n | Baseline reread rate | 95% CI |
|---|---:|---:|---|
| redundant_all | 122 | 0.082 | 0.045–0.144 |
| redundant_collapsed | 58 | 0.121 | 0.060–0.229 |
| redundant_visible | 64 | 0.047 | 0.016–0.129 |
| redundant_strict | 21 | 0.095 | 0.027–0.289 |
| legitimate_all | 60 | 0.317 | 0.213–0.442 |
| legitimate_collapsed | 12 | 0.333 | 0.138–0.609 |
| legitimate_visible | 48 | 0.312 | 0.199–0.453 |

### Causes (redundant rereads)

| Condition | Stratum | n | Baseline | Condition | Δ | ↓ / ↑ cases | sign-test p |
|---|---|---:|---:|---:|---:|---|---:|
| Retention: earlier view kept in place | redundant_all | 122 | 0.082 | 0.057 | -0.025 | 5 / 2 | 0.4531 |
| Retention: earlier view kept in place | redundant_collapsed | 58 | 0.121 | 0.069 | -0.052 | 5 / 2 | 0.4531 |
| Retention: earlier view kept in place | redundant_visible | 64 | 0.047 | 0.047 | +0.000 | 0 / 0 | 1.0000 |
| Retention: no observation collapsing at all | redundant_all | 122 | 0.082 | 0.041 | -0.041 | 6 / 1 | 0.1250 |
| Retention: no observation collapsing at all | redundant_collapsed | 58 | 0.121 | 0.052 | -0.069 | 5 / 1 | 0.2188 |
| Retention: no observation collapsing at all | redundant_visible | 64 | 0.047 | 0.031 | -0.016 | 1 / 0 | 1.0000 |
| Distance: earlier view repeated at end of context | redundant_all | 122 | 0.082 | 0.000 | -0.082 | 10 / 0 | 0.0020 |
| Distance: earlier view repeated at end of context | redundant_collapsed | 58 | 0.121 | 0.000 | -0.121 | 7 / 0 | 0.0156 |
| Distance: earlier view repeated at end of context | redundant_visible | 64 | 0.047 | 0.000 | -0.047 | 3 / 0 | 0.2500 |
| Task switching: intervening steps removed | redundant_all | 122 | 0.082 | 0.066 | -0.016 | 8 / 6 | 0.7905 |
| Task switching: intervening steps removed | redundant_collapsed | 58 | 0.121 | 0.121 | +0.000 | 6 / 6 | 1.0000 |
| Task switching: intervening steps removed | redundant_visible | 64 | 0.047 | 0.016 | -0.031 | 2 / 0 | 0.5000 |
| Uncertainty: truthful 'unchanged/modified since step p' note | redundant_all | 122 | 0.082 | 0.033 | -0.049 | 7 / 1 | 0.0703 |
| Uncertainty: truthful 'unchanged/modified since step p' note | redundant_collapsed | 58 | 0.121 | 0.052 | -0.069 | 5 / 1 | 0.2188 |
| Uncertainty: truthful 'unchanged/modified since step p' note | redundant_visible | 64 | 0.047 | 0.016 | -0.031 | 2 / 0 | 0.5000 |
| Retention + uncertainty note | redundant_all | 122 | 0.082 | 0.049 | -0.033 | 9 / 5 | 0.4240 |
| Retention + uncertainty note | redundant_collapsed | 58 | 0.121 | 0.069 | -0.052 | 6 / 3 | 0.5078 |
| Retention + uncertainty note | redundant_visible | 64 | 0.047 | 0.031 | -0.016 | 3 / 2 | 1.0000 |
| View size: earlier view 3x larger (restored) | redundant_all | 98 | 0.082 | 0.000 | -0.082 | 8 / 0 | 0.0078 |
| View size: earlier view 3x larger (restored) | redundant_collapsed | 53 | 0.113 | 0.000 | -0.113 | 6 / 0 | 0.0312 |
| View size: earlier view 3x larger (restored) | redundant_visible | 45 | 0.044 | 0.000 | -0.044 | 2 / 0 | 0.5000 |

### Harness fixes

| Condition | Stratum | n | Baseline | Condition | Δ | ↓ / ↑ cases | sign-test p |
|---|---|---:|---:|---:|---:|---|---:|
| Fix A1: retain latest still-valid view of each file | redundant_all | 122 | 0.082 | 0.066 | -0.016 | 3 / 1 | 0.6250 |
| Fix A1: retain latest still-valid view of each file | redundant_collapsed | 58 | 0.121 | 0.103 | -0.017 | 2 / 1 | 1.0000 |
| Fix A1: retain latest still-valid view of each file | legitimate_all | 60 | 0.317 | 0.317 | +0.000 | 0 / 0 | 1.0000 |
| Fix A1: retain latest still-valid view of each file | legitimate_collapsed | 12 | 0.333 | 0.333 | +0.000 | 0 / 0 | 1.0000 |
| Fix A2: retain every still-valid, uncovered file view | redundant_all | 122 | 0.082 | 0.041 | -0.041 | 7 / 2 | 0.1797 |
| Fix A2: retain every still-valid, uncovered file view | redundant_collapsed | 58 | 0.121 | 0.052 | -0.069 | 6 / 2 | 0.2891 |
| Fix A2: retain every still-valid, uncovered file view | legitimate_all | 60 | 0.317 | 0.300 | -0.017 | 1 / 0 | 1.0000 |
| Fix A2: retain every still-valid, uncovered file view | legitimate_collapsed | 12 | 0.333 | 0.333 | +0.000 | 0 / 0 | 1.0000 |
| Fix B: collapsed outputs say what they showed + file status | redundant_all | 122 | 0.082 | 0.082 | +0.000 | 3 / 3 | 1.0000 |
| Fix B: collapsed outputs say what they showed + file status | redundant_collapsed | 58 | 0.121 | 0.155 | +0.034 | 1 / 3 | 0.6250 |
| Fix B: collapsed outputs say what they showed + file status | legitimate_all | 60 | 0.317 | 0.317 | +0.000 | 1 / 1 | 1.0000 |
| Fix B: collapsed outputs say what they showed + file status | legitimate_collapsed | 12 | 0.333 | 0.333 | +0.000 | 0 / 0 | 1.0000 |
| Fix A1 + B | redundant_all | 122 | 0.082 | 0.049 | -0.033 | 5 / 1 | 0.2188 |
| Fix A1 + B | redundant_collapsed | 58 | 0.121 | 0.086 | -0.034 | 3 / 1 | 0.6250 |
| Fix A1 + B | legitimate_all | 60 | 0.317 | 0.300 | -0.017 | 1 / 0 | 1.0000 |
| Fix A1 + B | legitimate_collapsed | 12 | 0.333 | 0.333 | +0.000 | 0 / 0 | 1.0000 |
| Fix A2 + B | redundant_all | 122 | 0.082 | 0.041 | -0.041 | 7 / 2 | 0.1797 |
| Fix A2 + B | redundant_collapsed | 58 | 0.121 | 0.034 | -0.086 | 6 / 1 | 0.1250 |
| Fix A2 + B | legitimate_all | 60 | 0.317 | 0.333 | +0.017 | 0 / 1 | 1.0000 |
| Fix A2 + B | legitimate_collapsed | 12 | 0.333 | 0.417 | +0.083 | 0 / 1 | 1.0000 |
| Reference: full history (no collapsing) | redundant_all | 122 | 0.082 | 0.041 | -0.041 | 6 / 1 | 0.1250 |
| Reference: full history (no collapsing) | redundant_collapsed | 58 | 0.121 | 0.052 | -0.069 | 5 / 1 | 0.2188 |
| Reference: full history (no collapsing) | legitimate_all | 60 | 0.317 | 0.317 | +0.000 | 1 / 1 | 1.0000 |
| Reference: full history (no collapsing) | legitimate_collapsed | 12 | 0.333 | 0.333 | +0.000 | 0 / 0 | 1.0000 |

### Recall probe

| Earlier view | n | Mean exact recall | Recall ≥0.8 | Recall ≤0.2 | Mean stated confidence | Overconfident (≥80 conf, ≤0.2 recall) |
|---|---:|---:|---:|---:|---:|---:|
| visible | 112 | 0.863 | 84.8% | 13.4% | 0.996 | 13.4% |
| collapsed | 70 | 0.056 | 1.4% | 95.7% | 0.736 | 68.6% |

Baseline rereads by recall: {"legitimate / collapsed / forgot(<=0.2)": 3, "legitimate / collapsed / partial": 1, "legitimate / visible / forgot(<=0.2)": 1, "legitimate / visible / remembered(>=0.8)": 14, "redundant / collapsed / forgot(<=0.2)": 7, "redundant / visible / forgot(<=0.2)": 1, "redundant / visible / remembered(>=0.8)": 2}

## openai/gpt-4.1-mini@T0.0 (1 sample(s) per case)

| Stratum | n | Baseline reread rate | 95% CI |
|---|---:|---:|---|
| redundant_all | 122 | 0.180 | 0.122–0.258 |
| redundant_collapsed | 58 | 0.138 | 0.072–0.249 |
| redundant_visible | 64 | 0.219 | 0.135–0.334 |
| redundant_strict | 21 | 0.286 | 0.138–0.500 |
| legitimate_all | 60 | 0.400 | 0.286–0.526 |
| legitimate_collapsed | 12 | 0.417 | 0.193–0.680 |
| legitimate_visible | 48 | 0.396 | 0.270–0.537 |

### Causes (redundant rereads)

| Condition | Stratum | n | Baseline | Condition | Δ | ↓ / ↑ cases | sign-test p |
|---|---|---:|---:|---:|---:|---|---:|

### Harness fixes

| Condition | Stratum | n | Baseline | Condition | Δ | ↓ / ↑ cases | sign-test p |
|---|---|---:|---:|---:|---:|---|---:|

## openai/gpt-4o-2024-05-13@T0.0 (1 sample(s) per case)

| Stratum | n | Baseline reread rate | 95% CI |
|---|---:|---:|---|
| redundant_all | 121 | 0.339 | 0.261–0.427 |
| redundant_collapsed | 58 | 0.276 | 0.178–0.402 |
| redundant_visible | 63 | 0.397 | 0.285–0.520 |
| redundant_strict | 21 | 0.667 | 0.454–0.828 |
| legitimate_all | 0 | – | – |
| legitimate_collapsed | 0 | – | – |
| legitimate_visible | 0 | – | – |

### Causes (redundant rereads)

| Condition | Stratum | n | Baseline | Condition | Δ | ↓ / ↑ cases | sign-test p |
|---|---|---:|---:|---:|---:|---|---:|

### Harness fixes

| Condition | Stratum | n | Baseline | Condition | Δ | ↓ / ↑ cases | sign-test p |
|---|---|---:|---:|---:|---:|---|---:|

## openai/gpt-4o-mini@T0.0 (1 sample(s) per case)

| Stratum | n | Baseline reread rate | 95% CI |
|---|---:|---:|---|
| redundant_all | 122 | 0.213 | 0.150–0.294 |
| redundant_collapsed | 58 | 0.293 | 0.192–0.420 |
| redundant_visible | 64 | 0.141 | 0.076–0.246 |
| redundant_strict | 21 | 0.238 | 0.106–0.451 |
| legitimate_all | 60 | 0.433 | 0.316–0.559 |
| legitimate_collapsed | 12 | 0.583 | 0.320–0.807 |
| legitimate_visible | 48 | 0.396 | 0.270–0.537 |

### Causes (redundant rereads)

| Condition | Stratum | n | Baseline | Condition | Δ | ↓ / ↑ cases | sign-test p |
|---|---|---:|---:|---:|---:|---|---:|

### Harness fixes

| Condition | Stratum | n | Baseline | Condition | Δ | ↓ / ↑ cases | sign-test p |
|---|---|---:|---:|---:|---:|---|---:|

## openai/gpt-4o-mini@T1.0 (5 sample(s) per case)

| Stratum | n | Baseline reread rate | 95% CI |
|---|---:|---:|---|
| redundant_all | 122 | 0.198 | 0.137–0.278 |
| redundant_collapsed | 58 | 0.293 | 0.192–0.420 |
| redundant_visible | 64 | 0.113 | 0.056–0.213 |
| redundant_strict | 21 | 0.171 | 0.066–0.379 |
| legitimate_all | 60 | 0.407 | 0.292–0.533 |
| legitimate_collapsed | 12 | 0.533 | 0.279–0.771 |
| legitimate_visible | 48 | 0.375 | 0.252–0.516 |

### Causes (redundant rereads)

| Condition | Stratum | n | Baseline | Condition | Δ | ↓ / ↑ cases | sign-test p |
|---|---|---:|---:|---:|---:|---|---:|
| Retention: earlier view kept in place | redundant_all | 122 | 0.198 | 0.170 | -0.028 | 14 / 7 | 0.1892 |
| Retention: earlier view kept in place | redundant_collapsed | 58 | 0.293 | 0.234 | -0.059 | 14 / 7 | 0.1892 |
| Retention: earlier view kept in place | redundant_visible | 64 | 0.113 | 0.113 | +0.000 | 0 / 0 | 1.0000 |
| Retention: no observation collapsing at all | redundant_all | 122 | 0.198 | 0.093 | -0.105 | 37 / 8 | 0.0000 |
| Retention: no observation collapsing at all | redundant_collapsed | 58 | 0.293 | 0.131 | -0.162 | 24 / 4 | 0.0002 |
| Retention: no observation collapsing at all | redundant_visible | 64 | 0.113 | 0.059 | -0.053 | 13 / 4 | 0.0490 |
| Distance: earlier view repeated at end of context | redundant_all | 122 | 0.198 | 0.120 | -0.079 | 37 / 13 | 0.0009 |
| Distance: earlier view repeated at end of context | redundant_collapsed | 58 | 0.293 | 0.159 | -0.134 | 23 / 6 | 0.0023 |
| Distance: earlier view repeated at end of context | redundant_visible | 64 | 0.113 | 0.084 | -0.028 | 14 / 7 | 0.1892 |
| Task switching: intervening steps removed | redundant_all | 122 | 0.198 | 0.134 | -0.064 | 30 / 12 | 0.0079 |
| Task switching: intervening steps removed | redundant_collapsed | 58 | 0.293 | 0.190 | -0.103 | 20 / 9 | 0.0614 |
| Task switching: intervening steps removed | redundant_visible | 64 | 0.113 | 0.084 | -0.028 | 10 / 3 | 0.0923 |
| Uncertainty: truthful 'unchanged/modified since step p' note | redundant_all | 122 | 0.198 | 0.156 | -0.043 | 29 / 15 | 0.0488 |
| Uncertainty: truthful 'unchanged/modified since step p' note | redundant_collapsed | 58 | 0.293 | 0.224 | -0.069 | 17 / 9 | 0.1686 |
| Uncertainty: truthful 'unchanged/modified since step p' note | redundant_visible | 64 | 0.113 | 0.094 | -0.019 | 12 / 6 | 0.2379 |
| Retention + uncertainty note | redundant_all | 122 | 0.198 | 0.110 | -0.089 | 37 / 10 | 0.0001 |
| Retention + uncertainty note | redundant_collapsed | 58 | 0.293 | 0.145 | -0.148 | 24 / 3 | 0.0000 |
| Retention + uncertainty note | redundant_visible | 64 | 0.113 | 0.078 | -0.034 | 13 / 7 | 0.2632 |
| View size: earlier view 3x larger (restored) | redundant_all | 98 | 0.222 | 0.141 | -0.082 | 26 / 6 | 0.0005 |
| View size: earlier view 3x larger (restored) | redundant_collapsed | 53 | 0.302 | 0.204 | -0.098 | 15 / 4 | 0.0192 |
| View size: earlier view 3x larger (restored) | redundant_visible | 45 | 0.129 | 0.067 | -0.062 | 11 / 2 | 0.0225 |

### Harness fixes

| Condition | Stratum | n | Baseline | Condition | Δ | ↓ / ↑ cases | sign-test p |
|---|---|---:|---:|---:|---:|---|---:|
| Fix A1: retain latest still-valid view of each file | redundant_all | 122 | 0.198 | 0.167 | -0.031 | 14 / 6 | 0.1153 |
| Fix A1: retain latest still-valid view of each file | redundant_collapsed | 58 | 0.293 | 0.234 | -0.059 | 10 / 5 | 0.3018 |
| Fix A1: retain latest still-valid view of each file | legitimate_all | 60 | 0.407 | 0.400 | -0.007 | 2 / 0 | 0.5000 |
| Fix A1: retain latest still-valid view of each file | legitimate_collapsed | 12 | 0.533 | 0.533 | +0.000 | 0 / 0 | 1.0000 |
| Fix A2: retain every still-valid, uncovered file view | redundant_all | 122 | 0.198 | 0.128 | -0.070 | 28 / 10 | 0.0051 |
| Fix A2: retain every still-valid, uncovered file view | redundant_collapsed | 58 | 0.293 | 0.155 | -0.138 | 20 / 4 | 0.0015 |
| Fix A2: retain every still-valid, uncovered file view | legitimate_all | 60 | 0.407 | 0.403 | -0.003 | 2 / 3 | 1.0000 |
| Fix A2: retain every still-valid, uncovered file view | legitimate_collapsed | 12 | 0.533 | 0.483 | -0.050 | 1 / 0 | 1.0000 |
| Fix B: collapsed outputs say what they showed + file status | redundant_all | 122 | 0.198 | 0.182 | -0.016 | 23 / 23 | 1.0000 |
| Fix B: collapsed outputs say what they showed + file status | redundant_collapsed | 58 | 0.293 | 0.269 | -0.024 | 11 / 11 | 1.0000 |
| Fix B: collapsed outputs say what they showed + file status | legitimate_all | 60 | 0.407 | 0.410 | +0.003 | 5 / 7 | 0.7744 |
| Fix B: collapsed outputs say what they showed + file status | legitimate_collapsed | 12 | 0.533 | 0.483 | -0.050 | 2 / 1 | 1.0000 |
| Fix A1 + B | redundant_all | 122 | 0.198 | 0.138 | -0.061 | 29 / 10 | 0.0034 |
| Fix A1 + B | redundant_collapsed | 58 | 0.293 | 0.200 | -0.093 | 17 / 5 | 0.0169 |
| Fix A1 + B | legitimate_all | 60 | 0.407 | 0.400 | -0.007 | 9 / 7 | 0.8036 |
| Fix A1 + B | legitimate_collapsed | 12 | 0.533 | 0.517 | -0.017 | 2 / 2 | 1.0000 |
| Fix A2 + B | redundant_all | 122 | 0.198 | 0.146 | -0.052 | 29 / 17 | 0.1038 |
| Fix A2 + B | redundant_collapsed | 58 | 0.293 | 0.166 | -0.128 | 19 / 5 | 0.0066 |
| Fix A2 + B | legitimate_all | 60 | 0.407 | 0.383 | -0.023 | 10 / 5 | 0.3018 |
| Fix A2 + B | legitimate_collapsed | 12 | 0.533 | 0.417 | -0.117 | 3 / 0 | 0.2500 |
| Reference: full history (no collapsing) | redundant_all | 122 | 0.198 | 0.093 | -0.105 | 37 / 8 | 0.0000 |
| Reference: full history (no collapsing) | redundant_collapsed | 58 | 0.293 | 0.131 | -0.162 | 24 / 4 | 0.0002 |
| Reference: full history (no collapsing) | legitimate_all | 60 | 0.407 | 0.430 | +0.023 | 9 / 10 | 1.0000 |
| Reference: full history (no collapsing) | legitimate_collapsed | 12 | 0.533 | 0.417 | -0.117 | 3 / 1 | 0.6250 |

### Recall probe

| Earlier view | n | Mean exact recall | Recall ≥0.8 | Recall ≤0.2 | Mean stated confidence | Overconfident (≥80 conf, ≤0.2 recall) |
|---|---:|---:|---:|---:|---:|---:|
| visible | 560 | 0.448 | 37.7% | 49.1% | 0.926 | 47.1% |
| collapsed | 350 | 0.035 | 0.9% | 98.0% | 0.896 | 93.1% |

Baseline rereads by recall: {"legitimate / collapsed / forgot(<=0.2)": 7, "legitimate / visible / forgot(<=0.2)": 14, "legitimate / visible / partial": 5, "legitimate / visible / remembered(>=0.8)": 13, "redundant / collapsed / forgot(<=0.2)": 28, "redundant / visible / forgot(<=0.2)": 8, "redundant / visible / partial": 8, "redundant / visible / remembered(>=0.8)": 6}

## Prompt size across all 496 trajectories (every call)

| History | Prompt chars | Relative to Last-5 |
|---|---:|---:|
| baseline_last5 | 472,107,013 | 1.000 |
| harness_file_memory_A1 | 482,335,864 | 1.022 |
| harness_valid_views_A2 | 508,033,921 | 1.076 |
| full_history | 626,347,825 | 1.327 |

Calls that issued consensus-redundant file-view rereads account for 1.53% of all baseline prompt characters (all file-view rereads: 7.01%).
