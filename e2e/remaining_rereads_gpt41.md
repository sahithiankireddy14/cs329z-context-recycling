| Arm | Rereads | after_edit | hidden | visible_exact | visible_partial | followed by edit of that file (≤2 steps) |
|---|---:|---:|---:|---:|---:|---:|
| baseline | 37 | 7 | 11 | 3 | 16 | 27 |
| fix | 29 | 6 | 1 | 5 | 17 | 24 |

Visible-but-reread cases under the fix:

- matplotlib__matplotlib-20676 [visible_partial] d=1: `open lib/matplotlib/widgets.py 1991` → `goto 2073`
- matplotlib__matplotlib-20676 [visible_partial] d=2: `goto 2073` → `goto 2158`
- matplotlib__matplotlib-20676 [visible_partial] d=3: `goto 2342` → `goto 2321` → edit
- scikit-learn__scikit-learn-14983 [visible_partial] d=4: `open sklearn/model_selection/_split.py` → `goto 105`
- django__django-12713 [visible_partial] d=3: `open tests/admin_ordering/tests.py` → `goto 180` → edit
- django__django-13343 [visible_partial] d=14: `open django/db/models/fields/files.py 216` → `open django/db/models/fields/files.py 225` → edit
- django__django-15629 [visible_partial] d=7: `open django/db/backends/mysql/schema.py` → `open django/db/backends/mysql/schema.py 100`
- psf__requests-1921 [visible_partial] d=5: `open requests/utils.py 540` → `open requests/utils.py 548` → edit
- astropy__astropy-8707 [visible_exact] d=5: `open astropy/io/fits/header.py 330` → `open astropy/io/fits/header.py 330` → edit
- astropy__astropy-8707 [visible_exact] d=5: `open astropy/io/fits/card.py 548` → `open astropy/io/fits/card.py 548` → edit
- django__django-11299 [visible_partial] d=3: `open django/db/models/sql/query.py 1324` → `scroll_down`
- django__django-11299 [visible_partial] d=9: `scroll_down` → `open django/db/models/sql/query.py 1337` → edit
- django__django-11299 [visible_partial] d=1: `open tests/constraints/tests.py` → `goto 1` → edit
- matplotlib__matplotlib-20488 [visible_partial] d=1: `open "/testbed/lib/matplotlib/colors.py" 1463` → `goto 1543` → edit
- matplotlib__matplotlib-20488 [visible_exact] d=8: `open "/testbed/lib/matplotlib/tests/test_image.py" 1237` → `open "/testbed/lib/matplotlib/tests/test_image.py" 1242` → edit
- matplotlib__matplotlib-20488 [visible_exact] d=4: `open "/testbed/lib/matplotlib/tests/test_image.py" 1242` → `goto 1240` → edit
- django__django-11734 [visible_exact] d=7: `open tests/queries/test_qs_combinators.py` → `open tests/queries/test_qs_combinators.py 1` → edit
- django__django-11734 [visible_partial] d=16: `open tests/queries/test_qs_combinators.py 140` → `open tests/queries/test_qs_combinators.py 150` → edit
- django__django-11734 [visible_partial] d=1: `open tests/queries/test_qs_combinators.py 150` → `open tests/queries/test_qs_combinators.py 156` → edit
- django__django-11734 [visible_partial] d=20: `open tests/queries/models.py 1` → `open tests/queries/models.py 99` → edit
- django__django-11885 [visible_partial] d=1: `goto 300` → `goto 180` → edit
- django__django-11885 [hidden] d=11: `goto 180` → `open django/db/models/deletion.py 300` → edit
- django__django-11885 [visible_partial] d=10: `open tests/delete/tests.py` → `open tests/delete/tests.py 340` → edit
