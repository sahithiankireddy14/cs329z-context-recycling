# Compaction (gpt-4.1, SWE-agent 1.1 default config, 17 tasks, 32k-char history budget)

| Arm | Resolved | Steps | Cost | Prompt tokens | File views | Nothing-new rereads | …earlier view hidden | …still visible | Compactions |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| full | 9/17 | 574 | $10.14 | 13,958,886 | 149 | 20 (13.4/100 views) | 0 | 20 | 0 |
| truncate | 10/17 | 609 | $6.41 | 4,663,367 | 186 | 35 (18.8/100 views) | 16 | 19 | 0 |
| valid_views | 9/17 | 648 | $6.42 | 5,184,501 | 251 | 94 (37.5/100 views) | 35 | 59 | 0 |
| summarize | 7/17 | 879 | $8.68 | 6,220,080 | 417 | 162 (38.8/100 views) | 85 | 77 | 93 |
| summarize_views | 8/17 | 676 | $5.43 | 4,621,070 | 203 | 65 (32.0/100 views) | 25 | 40 | 65 |

Paired vs. full history (tasks lower / higher; sign test p):

- **truncate**: steps 7/9 (p=0.80); cost 14/3 (p=0.01); nothing_new 5/8 (p=0.58); resolved only-full 1 / only-truncate 2
- **valid_views**: steps 9/8 (p=1.00); cost 13/4 (p=0.05); nothing_new 5/9 (p=0.42); resolved only-full 1 / only-valid_views 1
- **summarize**: steps 5/12 (p=0.14); cost 10/7 (p=0.63); nothing_new 3/9 (p=0.15); resolved only-full 2 / only-summarize 0
- **summarize_views**: steps 9/8 (p=1.00); cost 16/1 (p=0.00); nothing_new 2/9 (p=0.07); resolved only-full 2 / only-summarize_views 1

| Task | full (res/steps/rereads hidden+visible) | truncate (res/steps/rereads hidden+visible) | valid_views (res/steps/rereads hidden+visible) | summarize (res/steps/rereads hidden+visible) | summarize_views (res/steps/rereads hidden+visible) |
|---|---|---|---|---|---|
| matplotlib__matplotlib-20676 | – 23 0+0 | – 19 0+0 | ✅ 22 0+0 | – 127 21+20 | – 18 0+0 |
| scikit-learn__scikit-learn-14983 | – 19 0+0 | – 22 3+0 | – 21 3+1 | – 22 0+2 | – 18 0+2 |
| matplotlib__matplotlib-25960 | – 28 0+0 | – 47 1+1 | – 57 0+1 | – 33 0+1 | – 34 0+0 |
| scikit-learn__scikit-learn-13142 | ✅ 33 0+8 | ✅ 43 0+4 | ✅ 42 1+6 | ✅ 37 1+0 | ✅ 75 6+13 |
| django__django-16454 | – 22 0+1 | ✅ 42 0+4 | – 35 1+1 | – 35 0+1 | – 39 1+4 |
| sphinx-doc__sphinx-8721 | ✅ 26 0+0 | ✅ 24 0+1 | ✅ 37 5+2 | ✅ 33 0+0 | – 49 0+2 |
| sympy__sympy-16766 | ✅ 30 0+1 | ✅ 21 0+0 | ✅ 21 0+0 | ✅ 22 0+0 | ✅ 21 0+0 |
| django__django-12713 | ✅ 34 0+0 | ✅ 46 0+0 | ✅ 28 0+0 | ✅ 29 0+1 | ✅ 19 0+0 |
| django__django-13343 | ✅ 25 0+0 | – 25 0+2 | ✅ 23 0+1 | ✅ 29 0+3 | ✅ 21 0+0 |
| django__django-15629 | – 65 0+1 | – 53 11+3 | – 52 0+0 | – 121 11+11 | – 86 0+2 |
| psf__requests-1921 | – 27 0+0 | – 28 0+0 | – 21 0+1 | – 28 0+0 | – 23 0+0 |
| scikit-learn__scikit-learn-26323 | ✅ 16 0+0 | ✅ 22 0+0 | ✅ 29 0+1 | ✅ 21 0+5 | ✅ 18 0+0 |
| sympy__sympy-24066 | ✅ 29 0+1 | ✅ 24 0+0 | ✅ 20 0+1 | – 27 1+4 | ✅ 19 0+2 |
| astropy__astropy-8707 | ✅ 45 0+2 | ✅ 26 0+1 | ✅ 24 0+0 | ✅ 22 0+0 | ✅ 50 9+4 |
| django__django-11299 | – 58 0+0 | ✅ 68 1+1 | – 111 25+38 | – 198 48+26 | ✅ 121 8+9 |
| matplotlib__matplotlib-20488 | ✅ 41 0+0 | ✅ 27 0+2 | – 32 0+4 | – 23 0+0 | – 37 0+2 |
| sympy__sympy-20438 | – 53 0+6 | – 72 0+0 | – 73 0+2 | – 72 3+3 | – 28 1+0 |
