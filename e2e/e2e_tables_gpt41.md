# End-to-end results (gpt41, 19 tasks)

| Metric | Baseline (Last-5) | Fix (valid file views) | Tasks fix lower / higher | p |
|---|---:|---:|---|---:|
| Resolved | 10/19 | 11/19 | only-baseline 1 / only-fix 2 | 1.000 |
| Steps (API calls) (total) | 453 | 409 | 13 / 5 | 0.096 |
| Cost (USD) (total) | $5.69 | $6.06 | 9 / 10 | 1.000 |
| Prompt tokens (total) | 5,502,051 | 5,671,152 | 10 / 9 | 1.000 |
| File views (total) | 102 | 94 | 7 / 8 | 1.000 |
| File-view rereads (total) | 37 | 29 | 6 / 5 | 1.000 |
| …after earlier view hidden (total) | 18 | 15 | 4 / 5 | 1.000 |
| …unchanged, no edit (total) | 30 | 23 | 7 / 2 | 0.180 |

| Task | Base resolved | Fix resolved | Base steps | Fix steps | Base rereads | Fix rereads | Base $ | Fix $ |
|---|---|---|---:|---:|---:|---:|---:|---:|
| matplotlib__matplotlib-20676 | ✅ | ✅ | 20 | 19 | 3 | 3 | 0.21 | 0.26 |
| scikit-learn__scikit-learn-14983 | – | – | 13 | 17 | 0 | 1 | 0.13 | 0.19 |
| matplotlib__matplotlib-25960 | – | – | 18 | 17 | 0 | 0 | 0.17 | 0.17 |
| scikit-learn__scikit-learn-13142 | ✅ | ✅ | 14 | 19 | 0 | 0 | 0.15 | 0.20 |
| django__django-16454 | ✅ | – | 14 | 37 | 1 | 2 | 0.12 | 0.62 |
| sphinx-doc__sphinx-8721 | ✅ | ✅ | 17 | 13 | 0 | 0 | 0.17 | 0.13 |
| sympy__sympy-16766 | ✅ | ✅ | 55 | 12 | 5 | 0 | 0.58 | 0.09 |
| django__django-12713 | ✅ | ✅ | 17 | 13 | 1 | 1 | 0.19 | 0.13 |
| django__django-13343 | ✅ | ✅ | 26 | 33 | 1 | 2 | 0.35 | 0.54 |
| django__django-15629 | – | – | 34 | 30 | 3 | 1 | 0.41 | 0.49 |
| psf__requests-1921 | – | – | 20 | 18 | 3 | 1 | 0.19 | 0.16 |
| scikit-learn__scikit-learn-26323 | ✅ | ✅ | 11 | 11 | 0 | 0 | 0.09 | 0.10 |
| sympy__sympy-24066 | – | ✅ | 9 | 8 | 0 | 0 | 0.08 | 0.06 |
| astropy__astropy-8707 | ✅ | ✅ | 29 | 23 | 4 | 2 | 0.29 | 0.32 |
| django__django-11299 | ✅ | ✅ | 32 | 25 | 0 | 3 | 0.40 | 0.38 |
| matplotlib__matplotlib-20488 | – | ✅ | 19 | 37 | 4 | 5 | 0.24 | 0.77 |
| sympy__sympy-20438 | – | – | 22 | 18 | 2 | 0 | 0.20 | 0.18 |
| django__django-11734 | – | – | 47 | 35 | 7 | 5 | 0.99 | 0.69 |
| django__django-11885 | – | – | 36 | 24 | 3 | 3 | 0.75 | 0.58 |
