Nothing-new rereads per 100 file views (95% CI, trajectory bootstrap).


**difficulty**

| Run | 15 min-1 h | <15 min | >=1 h |
|---|---:|---:|---:|
| SWE-agent 0.x + GPT-4 Turbo (2024, Last-5) | 11.5 (n=246) [8.5–14.7] | 14.4 (n=186) [9.8–18.7] | 15.9 (n=37) [9.0–22.1] |
| SWE-agent 1.0 + Claude 4 Sonnet | 19.9 (n=261) [17.9–22.0] | 18.2 (n=194) [16.0–20.5] | 18.8 (n=45) [14.0–23.9] |
| mini-SWE-agent 2.0 + Claude Opus 4.6 | 13.3 (n=261) [12.0–14.6] | 11.7 (n=194) [10.1–13.5] | 10.8 (n=45) [8.1–13.6] |
| mini-SWE-agent 2.0 + GPT-5.2 | 2.5 (n=261) [1.9–3.2] | 1.8 (n=194) [1.1–2.5] | 2.1 (n=45) [0.9–3.3] |
| OpenHands + Claude Opus 4.5 (upper bound) | 19.5 (n=255) [18.0–21.1] | 16.8 (n=192) [15.2–18.3] | 22.4 (n=42) [18.9–26.0] |

**fix_size**

| Run | 1 file, <=10 lines | larger |
|---|---:|---:|
| SWE-agent 0.x + GPT-4 Turbo (2024, Last-5) | 13.6 (n=300) [10.2–16.9] | 11.8 (n=169) [8.5–14.8] |
| SWE-agent 1.0 + Claude 4 Sonnet | 18.8 (n=317) [17.1–21.0] | 19.7 (n=183) [17.5–21.8] |
| mini-SWE-agent 2.0 + Claude Opus 4.6 | 13.2 (n=317) [11.9–14.5] | 11.7 (n=183) [10.2–13.2] |
| mini-SWE-agent 2.0 + GPT-5.2 | 2.1 (n=317) [1.5–2.7] | 2.4 (n=183) [1.8–3.3] |
| OpenHands + Claude Opus 4.5 (upper bound) | 17.6 (n=313) [16.3–19.0] | 21.0 (n=176) [19.0–22.8] |

**resolved**

| Run | resolved | unresolved |
|---|---:|---:|
| SWE-agent 0.x + GPT-4 Turbo (2024, Last-5) | 7.8 (n=112) [2.7–13.2] | 13.6 (n=357) [11.2–16.1] |
| SWE-agent 1.0 + Claude 4 Sonnet | 18.7 (n=333) [17.2–20.2] | 19.9 (n=167) [17.2–23.2] |
| mini-SWE-agent 2.0 + Claude Opus 4.6 | 12.7 (n=378) [11.6–13.9] | 11.9 (n=122) [10.1–13.7] |
| mini-SWE-agent 2.0 + GPT-5.2 | 2.2 (n=364) [1.7–2.7] | 2.3 (n=136) [1.5–3.1] |
| OpenHands + Claude Opus 4.5 (upper bound) | 18.5 (n=383) [17.3–19.7] | 20.4 (n=106) [18.1–22.5] |

**length**

| Run | long | medium | short |
|---|---:|---:|---:|
| SWE-agent 0.x + GPT-4 Turbo (2024, Last-5) | 17.1 (n=167) [13.7–20.9] | 8.3 (n=154) [5.7–11.1] | 4.2 (n=148) [2.0–6.7] |
| SWE-agent 1.0 + Claude 4 Sonnet | 18.4 (n=171) [16.1–21.0] | 19.1 (n=163) [17.2–21.0] | 21.4 (n=166) [18.7–24.2] |
| mini-SWE-agent 2.0 + Claude Opus 4.6 | 12.5 (n=169) [11.1–13.8] | 14.3 (n=177) [12.7–16.1] | 8.9 (n=154) [6.8–10.9] |
| mini-SWE-agent 2.0 + GPT-5.2 | 2.1 (n=168) [1.5–2.7] | 2.6 (n=172) [1.8–3.5] | 2.1 (n=160) [1.1–3.3] |
| OpenHands + Claude Opus 4.5 (upper bound) | 21.5 (n=164) [19.8–23.3] | 17.2 (n=169) [15.6–18.9] | 15.4 (n=156) [13.4–17.3] |

**Rate ratios** (difficulty/fix size/resolved: Mantel-Haenszel, stratified by trajectory length tertile)

| Run | difficulty: >=1 h vs <15 min | fix_size: larger vs 1 file, <=10 lines | resolved: unresolved vs resolved | length: long vs short |
|---|---:|---:|---:|---:|
| SWE-agent 0.x + GPT-4 Turbo (2024, Last-5) | 1.09 [0.62–1.80] | 0.85 [0.59–1.23] | 1.16 [0.69–3.25] | 4.06 [2.30–8.90] |
| SWE-agent 1.0 + Claude 4 Sonnet | 1.16 [0.84–1.58] | 1.07 [0.92–1.26] | 1.10 [0.93–1.27] | 0.86 [0.73–1.04] |
| mini-SWE-agent 2.0 + Claude Opus 4.6 | 0.87 [0.60–1.25] | 0.85 [0.72–1.01] | 0.91 [0.75–1.09] | 1.41 [1.08–1.84] |
| mini-SWE-agent 2.0 + GPT-5.2 | 1.22 [0.49–2.46] | 1.20 [0.81–1.80] | 1.06 [0.67–1.63] | 0.97 [0.57–1.94] |
| OpenHands + Claude Opus 4.5 (upper bound) | 1.19 [0.98–1.45] | 1.12 [0.99–1.26] | 1.03 [0.91–1.17] | 1.40 [1.23–1.63] |

**By repository** (rate, n trajectories)

| Run | django | sympy | sphinx | matplotlib | scikit-learn | astropy | xarray | pytest | pylint | requests | seaborn | flask |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| SWE-agent 0.x + GPT-4 Turbo (2024, Last-5) | 10.6 (212) | 14.2 (74) | 9.9 (39) | 16.2 (32) | 25.7 (32) | 9.0 (22) | 15.8 (20) | 5.3 (17) | 4.9 (10) | 5.7 (8) | 27.8 (2) | 50.0 (1) |
| SWE-agent 1.0 + Claude 4 Sonnet | 19.9 (231) | 20.2 (75) | 17.6 (44) | 14.0 (34) | 19.9 (32) | 21.4 (22) | 14.8 (22) | 23.6 (19) | 20.2 (10) | 21.1 (8) | 20.0 (2) | 33.3 (1) |
| mini-SWE-agent 2.0 + Claude Opus 4.6 | 11.2 (231) | 13.3 (75) | 15.0 (44) | 10.3 (34) | 16.7 (32) | 16.8 (22) | 12.5 (22) | 9.4 (19) | 12.3 (10) | 10.9 (8) | 13.9 (2) | 0.0 (1) |
| mini-SWE-agent 2.0 + GPT-5.2 | 2.2 (231) | 1.4 (75) | 1.4 (44) | 3.3 (34) | 2.4 (32) | 4.1 (22) | 2.3 (22) | 4.9 (19) | 3.3 (10) | 0.0 (8) | 0.0 (2) | 0.0 (1) |
| OpenHands + Claude Opus 4.5 (upper bound) | 18.8 (225) | 18.2 (73) | 23.8 (44) | 15.4 (33) | 11.9 (32) | 19.2 (22) | 19.7 (22) | 22.3 (18) | 28.9 (10) | 13.6 (7) | 16.1 (2) | 14.3 (1) |
