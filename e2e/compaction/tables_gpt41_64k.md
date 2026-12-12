# Compaction (gpt-4.1, SWE-agent 1.1 default config, 10 tasks, 64k-char history budget)

| Arm | Resolved | Steps | Cost | Prompt tokens | File views | Nothing-new rereads | …earlier view hidden | …still visible | Compactions |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| full | 5/10 | 305 | $5.77 | 7,530,456 | 74 | 11 (14.9/100 views) | 0 | 11 | 0 |
| truncate_64k | 5/10 | 343 | $3.65 | 3,635,156 | 101 | 15 (14.9/100 views) | 1 | 14 | 0 |
| valid_views_64k | 4/10 | 354 | $3.80 | 4,056,699 | 91 | 18 (19.8/100 views) | 0 | 18 | 0 |
| summarize_64k | 3/10 | 561 | $6.25 | 7,169,368 | 204 | 78 (38.2/100 views) | 22 | 56 | 25 |

Paired vs. full history (tasks lower / higher; sign test p):

- **truncate_64k**: steps 4/5 (p=1.00); cost 7/3 (p=0.34); nothing_new 1/5 (p=0.22); resolved only-full 0 / only-truncate_64k 0
- **valid_views_64k**: steps 4/6 (p=0.75); cost 6/4 (p=0.75); nothing_new 1/5 (p=0.22); resolved only-full 1 / only-valid_views_64k 0
- **summarize_64k**: steps 4/5 (p=1.00); cost 6/4 (p=0.75); nothing_new 1/6 (p=0.12); resolved only-full 2 / only-summarize_64k 0

| Task | full (res/steps/rereads hidden+visible) | truncate_64k (res/steps/rereads hidden+visible) | valid_views_64k (res/steps/rereads hidden+visible) | summarize_64k (res/steps/rereads hidden+visible) |
|---|---|---|---|---|
| matplotlib__matplotlib-20676 | – 23 0+0 | – 22 1+2 | – 27 0+0 | – 17 0+0 |
| scikit-learn__scikit-learn-14983 | – 19 0+0 | – 26 0+0 | – 28 0+1 | – 19 0+1 |
| matplotlib__matplotlib-25960 | – 28 0+0 | – 28 0+2 | – 36 0+0 | – 25 0+2 |
| scikit-learn__scikit-learn-13142 | ✅ 33 0+8 | ✅ 31 0+3 | ✅ 24 0+2 | ✅ 26 0+3 |
| django__django-16454 | – 22 0+1 | – 33 0+2 | – 35 0+1 | – 28 0+1 |
| sphinx-doc__sphinx-8721 | ✅ 26 0+0 | ✅ 45 0+1 | ✅ 65 0+1 | – 130 12+17 |
| sympy__sympy-16766 | ✅ 30 0+1 | ✅ 24 0+1 | ✅ 34 0+4 | – 127 0+24 |
| django__django-12713 | ✅ 34 0+0 | ✅ 44 0+0 | ✅ 28 0+0 | ✅ 42 0+1 |
| django__django-13343 | ✅ 25 0+0 | ✅ 41 0+2 | – 19 0+5 | ✅ 19 0+0 |
| django__django-15629 | – 65 0+1 | – 49 0+1 | – 58 0+4 | – 128 10+7 |
