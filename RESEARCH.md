# Research notes: when `from package import name` returns a submodule

These notes record how the primary reproduction was selected and what was
measured. Each claim carries one of these labels:

| Label | Meaning |
|---|---|
| **OBSERVED** | Output of a command in this lab, run on the versions named (3.9.6, 3.11.15, 3.13.9, 3.14.9 unless stated) |
| **SOURCE** | Read in the CPython source (local stdlib files or release tags on GitHub), not executed |
| **DOC** | Stated in the Python documentation or a PEP |
| **REPORTED** | Stated in a third-party source (issue, Q&A, blog); not reproduced here unless also OBSERVED |
| **HYPOTHESIS** | Expected from the model but not tested |

The behaviors are classified on two axes. A class is always written as
"<version class>; <nature class>", sometimes followed by a short note.

| Axis | Class | Meaning |
|---|---|---|
| Version | consistent | Identical on every version run (3.9.6, 3.11.15, 3.13.9, 3.14.9) |
| Version | version-specific | Differs between the versions run; the note names the versions |
| Version | regression | A change in a newer version that breaks code that worked before, and that an upstream source calls a regression or a bug; that source is cited |
| Nature | documented rule | Stated in the Language Reference, the tutorial, the library docs or a Final PEP |
| Nature | undocumented consequence | Follows from documented rules, but no document describes it. The order dependence is the main example |
| Nature | CPython implementation detail | Depends on how CPython implements the documented rules: for example the `hasattr` in `_handle_fromlist` that causes a second `__getattr__` call (H-C1), or the binding of `import a.b as c` through the attribute, which CPython's own tests pin (H-A3). Another implementation could behave differently |
| Nature | stdlib tooling | Behavior of a standard-library tool (`unittest.mock`, `pydoc`, `pickle` and `multiprocessing`, `logging.config`, `unittest`, error-message hints), not of the import system itself |
| Nature | cosmetic | Presentation only, such as traceback marker lines or the unittest test-id format |

No observed behavior qualifies as a regression. The only upstream source in
these notes that calls one of the observed version changes a bug is
python/cpython#117860 (open, labelled `type-bug`; REPORTED). It reports that
`mock.patch` targets in the reports shape (§3), which worked on 3.10, fail
on 3.11 and later, and a core developer there agrees that the 3.11 change
was a breaking change. The lab ran `mock.patch` only in the services shape
(H-B4, OBSERVED), where the older behavior was itself a failure: 3.9.6
raises `AttributeError`, while 3.11.15, 3.13.9 and 3.14.9 apply the patch
and load the submodule. The lab does observe one change that breaks code
which worked before: `pydoc.locate("reports.render")` returns the function
on 3.9.6 and 3.11.15 and the module on 3.13.9 and 3.14.9 (H-E4), so calling
the result works on the older two and raises
`TypeError: 'module' object is not callable` on the newer two (OBSERVED:
`python -B -c "import pydoc; f = pydoc.locate('reports.render'); print(f('x'))"`).
No source in these notes calls that change a bug, so under the definition
above it is version-specific, not a regression.

## 1. Question

A function defined in a module of a package could not be imported or used
correctly from a root `main.py`. Absolute and relative imports were both
tried. The original layout and exception are unknown. The working
hypothesis was not a circular import. The question was which import-system
behaviors can produce "the import looks right but I do not get the function",
and which of them is the strongest teaching case.

Excluded from the primary reproduction: circular imports, a missing
`__init__.py`, running a nested module directly, the wrong working directory,
misspellings, missing dependencies, shadowing a standard-library name, a
broken `PYTHONPATH`, artificial exceptions, monkey-patching the import
system, deleting `sys.modules` entries, reassigning attributes by hand, and
`sys.path` manipulation.

## 2. Method

- **Fresh interpreters only.** Import state is global to a process, so every
  step of every experiment runs in a new interpreter:
  `python -B -E -s`, with `PYTHON*` variables removed from the environment,
  in the lab root or in a temporary directory. `-B` keeps the lab free of
  bytecode files, `-E` ignores `PYTHON*` variables, and `-s` ignores the user
  site-packages. The pytest steps and the `requests` check are the
  exception: they drop `-s` because pytest and requests are installed in
  the user site of 3.9.6.
- **Predict, run, compare.** `experiments/run_experiments.py` holds 28
  experiments. Each states a prediction, runs, prints the raw output, and
  checks the output against the prediction for the running interpreter:
  - CONFIRMED: every step was checked and matches the prediction.
  - MISMATCH: at least one step contradicts the prediction (the prediction
    or the model behind it is wrong).
  - NOT VERIFIED: no step contradicts the prediction, but at least one step
    could not be checked on this interpreter, because no prediction was
    recorded for this Python version or because a tool the step needs
    (pytest, requests, pip, curses) is not installed for it. The reason is
    printed next to the verdict.

  Every check runs, so a MISMATCH in one step wins over a NOT VERIFIED in
  another. `--check` exits 1 only on MISMATCH.
  `python experiments/run_experiments.py --only H-XX` reproduces any
  experiment cited below. The ids in these notes are the experiment ids.
- **Versions.** Every experiment, scenario and test was run with all locally
  available interpreters:

  | Version | Interpreter |
  |---|---|
  | 3.9.6 | `/usr/bin/python3` → Xcode command line tools build (Clang 21.0.0) |
  | 3.11.15 | Homebrew `python3.11` |
  | 3.13.9 | Homebrew `python3.13` |
  | 3.14.9 | Homebrew `python3.14` |
  | 3.10, 3.12, 3.15 | NOT RUN (not installed; nothing was installed for this lab) |

  Platform: macOS on Apple silicon, 2026-12-05.
- **Recorded results.** OBSERVED with
  `python -B experiments/run_experiments.py --summary --check`:

  | Version | CONFIRMED | MISMATCH | NOT VERIFIED (reason printed by the harness) |
  |---|---|---|---|
  | 3.9.6 | 28 | 0 | 0 |
  | 3.11.15 | 26 | 0 | 2: H-A6 (requests is not installed for this interpreter), H-B3 (pytest is not installed for this interpreter) |
  | 3.13.9 | 26 | 0 | 2: the same two, for the same reasons |
  | 3.14.9 | 26 | 0 | 2: the same two, for the same reasons |

  pytest 7.4.2 and requests 2.32.5 are installed only in the user site of
  `/usr/bin/python3` (3.9.6). So the pytest steps of H-B3 and the requests
  step of H-A6 were checked only on 3.9.6; their other steps were checked on
  all four versions. `--check` exits 0 on all four. The 11 `main.py`
  scenarios end as documented on all four versions, and the 33 unit tests
  pass on all four. Outputs below are from 3.14.9 unless a version is named.
  `<LAB>` and `<TMP>` replace absolute paths.
- **Predictions that changed.** Before the harness existed, an exploratory
  round ran in scratch directories, and a prediction was written down before
  each run. Three of those predictions did not match, and one run showed
  something that no prediction covered:
  1. `pydoc.locate('reports.render')` was predicted to return the function
     on every version. It returned the function on 3.9.6 and 3.11.15 and the
     module on 3.13.9 and 3.14.9. [SOURCE] `pydoc.safeimport` changed from
     `__import__` plus a `getattr` walk (3.9.6 `pydoc.py` lines 435 and
     451-452; 3.11.15 lines 457 and 473-474) to `importlib.import_module`
     (3.13.9 line 510; 3.14.9 line 514). This became H-E4.
  2. `pydoc.locate('services.process')` was predicted to be a getattr-first
     lookup on 3.9 and 3.11 that returns the function without side effects.
     In fact `safeimport` imports the dotted path before it walks
     attributes, so it is itself a trigger. OBSERVED in H-E4 on all four
     versions (step `pydoc.locate as a trigger`).
  3. `-X importtime` was predicted to list `consumers` and
     `consumers.worker`, with `services.process` nested under them, both for
     `import consumers.worker` and for
     `importlib.import_module("consumers.worker")`. That held for the
     statement. For the `import_module` call it lists only
     `services.operations`, `services` and `services.process` (the imports
     made by statements inside `consumers/worker.py`), with
     `services.process` at the top level: it does not report the modules
     that `importlib.import_module` loads itself. OBSERVED on all four
     versions with `python -B -X importtime -c "import importlib;
     importlib.import_module('consumers.worker')"`. This became H-B7, which
     adds the `"import"` audit event and the discovery scenario; its
     prediction held.
  4. Reading a module attribute from the function
     (`import reports.render as r; r.TEMPLATE`) was predicted to raise
     `AttributeError: 'function' object has no attribute 'TEMPLATE'` with no
     hint, and it did on all four versions. Not predicted: module dunders
     read from the function get misleading hints on 3.11.15, 3.13.9 and
     3.14.9 (`'__file__'. Did you mean: '__le__'?` and
     `'__spec__'. Did you mean: '__doc__'?`), and none on 3.9.6. OBSERVED
     with `python -B -c "import reports.render as r; r.__file__"` (and
     `r.__spec__`) on all four versions; the harness does not run it.

  The harness predictions were written after that round, so CONFIRMED means
  "reproduces as recorded", not "predicted blind". The steps added later
  (§4: `importlib.import_module` in H-C1, H-C2 and H-C4, the `..` forms in
  H-D4, `pydoc.locate as a trigger` in H-E4 and the spawn pool in H-E6) also
  record behavior that had been seen before their predictions were written.
  While the harness was being built, the first H-B7 stack probe
  (`traceback.print_stack(limit=4)`) printed only frozen importlib frames,
  and the experiment reported MISMATCH. The probe was changed to skip frozen
  frames and was split into H-B6 and H-B7; the prediction did not change.
  An adversarial review then found checks that could not fail: bare
  `"module"` substring checks in H-A1 and H-C4 (every traceback contains
  `in <module>`), an H-D1 fragment that `main.py` prints itself, and an
  `all_of` that dropped problems found by version-independent steps. These
  were fixed: those H-A1 and H-C4 steps must also exit 0, H-D1 matches the
  traceback frame in `services/consumer.py`, and every check runs even when
  another one cannot be made. The results did not change. After the same
  review, a step whose tool is missing counts as NOT VERIFIED instead of
  CONFIRMED, which turned H-A6 and H-B3 into NOT VERIFIED on 3.11.15,
  3.13.9 and 3.14.9 (table above).
- **Literature.** The Language Reference, the tutorial, the importlib and
  data model docs, PEPs 328, 366, 451, 562, 690 and 810, and the CPython
  source were read. CPython issues (bugs.python.org and GitHub), Stack
  Overflow, discuss.python.org, mailing lists and third-party trackers were
  searched. Several pages were read through a summarizing fetch tool; those
  sources are paraphrased. Every quotation in these notes was checked
  against the raw text of its page. Statuses are as of 2026-12-05.

## 3. The model

Three rules explain every observation in these notes.

**R1. Loading a submodule binds it on its parent.** [DOC] Language Reference
§5.4.2: whatever mechanism loads a submodule, a binding to it is placed in
the parent's namespace. The section also states an invariant: if
`sys.modules` contains both `spam` and `spam.foo`, then `spam.foo` must be
the `foo` attribute of `spam`. [SOURCE] `_find_and_load_unlocked` in
`Lib/importlib/_bootstrap.py` calls `setattr(parent_module, child, module)`
right after the submodule is loaded: 3.9.6 line 992, 3.11.15 line 1155,
3.13.9 line 1339, 3.14.9 line 1350. A submodule that is already in
`sys.modules` returns earlier, so the parent attribute is written once per
*load* (normally once per process; see H-E5).

**R2. A package's namespace is its `__init__.py` globals.** [DOC] A package is
a module whose attributes are the globals of its `__init__.py`. When
`__init__.py` binds a name, it writes into the dictionary where R1 later
stores the submodule. There is no priority: the last write wins.

**R3. From-imports and `import a.b as c` read attributes.** [DOC] §7.11: for
`from package import name`, Python checks for an attribute first and
imports a submodule only if the attribute is missing. Tutorial §6.4 says the
same. [SOURCE] `_handle_fromlist` imports `package.name` only under
`elif not hasattr(module, x)`: 3.9.6 line 1055, 3.11.15 line 1229,
3.13.9 line 1412, 3.14.9 line 1431. The `IMPORT_FROM` opcode then performs
`getattr(package, name)`, and falls back to `sys.modules["package.name"]`
only if the attribute is missing. That fallback was added in 3.5 for
circular imports (bpo-17636 / python/cpython#61836). `import a.b as c`
compiles to `IMPORT_NAME 'a.b'` followed by `IMPORT_FROM 'b'` (H-D2), so it
is an attribute lookup too. It used `LOAD_ATTR` before 3.7. bpo-30024
switched it to `IMPORT_FROM` to gain the `sys.modules` fallback. In that
discussion (python/cpython#74210) attribute semantics were kept on purpose.

PEP 562 adds one rule: [DOC] a module-level `__getattr__` is called only
when normal attribute lookup fails (data model §3.3.2.1).

Consequence (undocumented): when a package binds a public name equal to the
name of one of its submodules, the meaning of `package.name` depends on
whether that submodule was loaded before or after the package bound the
name. Nothing in the language restores the other value. Class: consistent;
undocumented consequence.

These notes name the two resulting shapes after the lab packages:
- **services shape**: `__init__.py` binds a public name, and a same-named
  submodule is loaded later (`services`). The attribute becomes the
  submodule, so what callers get depends on import order.
- **reports shape** (the reverse shape): `__init__.py` imports the submodule
  and then rebinds its name (`reports`). The attribute stays the function
  in every order, and `import a.b as c` binds the function.

## 4. Candidates

### A. Package attribute vs same-named submodule

**H-A1. Any first load of the submodule replaces the function.**
Prediction: every mechanism that loads `services.process` flips the
attribute. Mechanisms that only locate it do not.
OBSERVED (all four versions, identical):

| Before `from services import process` | Bound |
|---|---|
| nothing (fresh interpreter) | function |
| `import services.process` | module |
| `from services.process import STAGES` | module |
| `importlib.import_module("services.process")` | module |
| `__import__("services.process")` | module |
| an `import services.process` inside a function | module |
| `importlib.util.find_spec("services.process")` | function |
| `pkgutil.iter_modules(services.__path__)` | function |

The harness also requires every `module` row to exit 0, so a snippet that
crashes cannot pass. Class: consistent; documented rule (R1 + R3). The order
dependence itself is consistent; undocumented consequence.

**H-A2. Loading the submodule in `__init__.py` before the re-export "pins" the
function, and creates the reverse trap.**
Layout: `from . import process as _process_module`, then
`from .operations import process`. OBSERVED: `from pinned import process` is
a function in both orders. But `import pinned.process as m` is also the
function, and `m.STAGES` raises
`AttributeError: 'function' object has no attribute 'STAGES'`. Class:
consistent; undocumented consequence, for the pinned
`from pinned import process`. The `import pinned.process as m` result is
the H-A3 behavior: consistent; CPython implementation detail. The §5.4.2
invariant is broken silently.

**H-A3. The reverse shape (`reports`).** `reports/__init__.py` runs
`from .render import render`, so the submodule is loaded first and the
function overwrites it. OBSERVED (`python main.py --scenario reverse`):

```
  1. import reports.render as render_module    # looks like a module import
     bound: function reports.render.render
  2. importlib.import_module('reports.render')
     -> module reports.render
  3. render_module.TEMPLATE    # the caller expects the module constant '<h1>{}</h1>'
...
AttributeError: 'function' object has no attribute 'TEMPLATE'
```

This shape does not depend on import order. It contradicts the §7.11
sentence that the `as` name is "bound directly to the imported module".
CPython's own tests pin the behavior
(`RelativeImportTests.test_rebinding`, see §9). Class: consistent; CPython
implementation detail (pinned by CPython's tests; the §7.11 wording says
otherwise).

**H-A4. Star imports and `__all__`.** OBSERVED:
- `from starpkg import *`, where `__all__ = ['helpers']` names an unbound
  submodule, loads and binds the module (`module True`).
- `from services import *` binds the function and does not load
  `services.process` (`function False`), because the name already exists.
- `from lazy_services import *` binds the module. Its existence check calls
  `__getattr__`, which loads the submodule.

[SOURCE] The `'*'` branch of `_handle_fromlist` runs the same
`hasattr`-then-import logic over `__all__`. Class: consistent; documented
rule (tutorial §6.4.1). In 3.11+ the tutorial even notes that a function in `__init__.py`
shadows a same-named submodule for star imports. That note is true only
until the submodule is loaded.

**H-A5. The error message.** OBSERVED:
- Calling the submodule prints `'module' object is not callable` on all four
  versions, with no hint.
- Calling the top-level module `pprint` prints
  `'module' object is not callable. Did you mean: 'pprint.pprint(...)'?` on
  3.13.9 and 3.14.9, and no hint on 3.9.6 and 3.11.15.

[SOURCE] The hint first appears in v3.12.0 (3.12 NOT RUN). Class:
version-specific; stdlib tooling (an error-message hint: absent on 3.9.6 and
3.11.15, present on 3.13.9 and 3.14.9).

**H-A6. Real code has both shapes.** OBSERVED:
- `curses.has_key` changes from `builtin_function_or_method` to `module`
  after `import curses.has_key`.
- `pip._internal.main` changes from `function` to `module` after
  `import pip._internal.main`. Checked with pip 21.2.4 (3.9.6), 26.1.2
  (3.11.15), 25.2 (3.13.9) and 26.2.2 (3.14.9).
- `import unittest.main as m` binds the class `TestProgram`;
  `importlib.import_module("unittest.main")` returns the module.
- `import requests.__version__ as v` binds the str `'2.32.5'` (requests
  2.32.5, in the 3.9.6 user site). requests is not installed for 3.11.15,
  3.13.9 and 3.14.9, so H-A6 is NOT VERIFIED there; its other three steps
  match on all four versions.

So both shapes occur in real code: the services shape with a callable in
`curses` and pip, and the reports shape in `unittest` and requests. How
common either shape is was not measured.

### B. Import-order-dependent public API

The candidate asks whether a statement can work in isolation and fail after
an unrelated module is loaded, with no cycle, no source change, and the same
working directory and interpreter. All of that is OBSERVED.

**H-B1. Primary reproduction.** `python main.py` exits 1 with
`TypeError: 'module' object is not callable`. `python main.py --scenario
baseline` exits 0 with `'processed:order-42'`. Full output in README.md.

**H-B2. Plugin discovery.** `pkgutil.iter_modules` +
`importlib.import_module` over the package imports `services.consumer`,
`services.operations` and `services.process`, so the from-import binds the
module. No code names `services.process`. OBSERVED, exit 1.

**H-B3. Test collection.** Test runners import every collected module before
running any test. OBSERVED:

| Command | Result |
|---|---|
| `python -m unittest suite_demo.check_api` | `OK` |
| `python -m unittest suite_demo.check_api suite_demo.check_worker` | `FAILED (errors=1)`, `TypeError: 'module' object is not callable` |
| same, files in the reverse order | `FAILED (errors=1)` |
| `python -m unittest discover -s suite_demo -t . -p "check_*.py"` | `FAILED (errors=1)` |
| `pytest suite_demo/check_api.py` (pytest 7.4.2, 3.9.6 only) | `1 passed` |
| `pytest suite_demo/check_api.py suite_demo/check_worker.py` | `1 failed, 1 passed` |
| `pytest --doctest-modules suite_demo/check_api.py services` | `1 failed` (`services` contains no doctests; collecting it is enough) |

The failing test is the API test. The cause is another test module's
top-level import. The four unittest rows hold on all four versions. pytest
is installed only for 3.9.6; on 3.11.15, 3.13.9 and 3.14.9 the pytest steps
print `No module named pytest`, so H-B3 is NOT VERIFIED there. The harness
also checks each pytest step's exit status: 0 for `check_api.py` alone, 1
for the other two. Class: consistent; undocumented consequence (the order
dependence, triggered by test collection).

**H-B4. `unittest.mock.patch` with a dotted target.**
`mock.patch("services.process.STAGES", ...)`, OBSERVED:
- 3.9.6: the patch fails with `AttributeError` (the attribute walk meets
  the function), and the package is not changed.
- 3.11.15, 3.13.9 and 3.14.9: the patch is applied, and afterwards
  `from services import process` binds the module. Resolving the target
  loaded the submodule, and the flip outlives the patch.

[SOURCE] `mock` switched from its own attribute walker (`_importer`) to
`pkgutil.resolve_name` in 3.11.0. 3.10.0 still uses `_importer` (3.10 NOT
RUN). REPORTED: the open issue python/cpython#117860 says that the same
3.11 change broke a target in the reports shape (see the taxonomy at the
top).
Class: version-specific; stdlib tooling (3.9.6: `AttributeError`, nothing
flips; 3.11.15, 3.13.9 and 3.14.9: the patch is applied and the package
flips).

**H-B5. `logging.config` resolves twice.** OBSERVED (all four versions):

```
attempt 1: ValueError: Cannot resolve 'services.process.STAGES': No module named 'services.process.STAGES'; 'services.process' is not a package
attempt 2: ('received', 'validated', 'processed')
```

Attempt 1 walks attributes, meets the function, and tries to import
`services.process.STAGES` as a module. That import loads
`services.process` first, which flips the attribute, and then fails. Attempt
2 succeeds. Class: consistent; stdlib tooling (the resolver behind
`dictConfig` and `fileConfig`).

**H-B6. Finding the trigger with a probe.** Put a four-line
`traceback.extract_stack()` probe at the top of the submodule.
OBSERVED, for `python main.py`:

```
[probe] <TMP>/main.py:368: main()
[probe] <TMP>/main.py:364: function()
[probe] <TMP>/main.py:72: import consumers.worker  # noqa: F401  (imported for its side effect on services)
[probe] <TMP>/consumers/worker.py:10: from services.process import STAGES
```

For `--scenario discovery`, the last lab frame is
`main.py:109: importlib.import_module(info.name)`. The probe then prints one
standard-library frame,
`importlib/__init__.py:…: return _bootstrap._gcd_import(name[level:], package, level)`,
at line 127 on 3.9.6, 126 on 3.11.15 and 88 on 3.13.9 and 3.14.9.

**H-B7. Observers that need no file edits.** OBSERVED (all four versions):
- `python -X importtime main.py` lists `services.process`.
- `python -X importtime main.py --scenario discovery` lists `services` and
  `services.operations`, but not `services.process` or `services.consumer`,
  which `importlib.import_module` loaded directly.
- An `"import"` audit hook (`sys.addaudithook`) has the same blind spot:
  it fires for the worker's import statement, not for the discovery loop.
- A `sys.meta_path` finder that only observes (`find_spec` returns `None`)
  fires in both scenarios and names the importing line.

HYPOTHESIS (consistent with SOURCE reading, not proven at runtime): both
`-X importtime` and the `"import"` audit event are emitted in C, on the path
used by the import statement and `__import__()`, which
`importlib.import_module()` bypasses.

### C. PEP 562 lazy exports vs eager exports

**H-C1. Lazy export from a differently named module.**
`lazy_other/__init__.py` maps `process` to `.operations`, and an unrelated
`lazy_other/process.py` exists. OBSERVED:
- In a fresh interpreter `from lazy_other import process` binds the
  function, and `__getattr__` runs **twice** for one statement (log
  `['process', 'process']`): once for the `hasattr` in `_handle_fromlist`,
  once for `IMPORT_FROM`.
- After `import lazy_other.process` it binds the module and `__getattr__`
  never runs (log `[]`).
- `importlib.import_module('lazy_other.process')` returns the submodule,
  which is then the package attribute, and `__getattr__` never runs
  (`module True`, log `[]`).

The lazy layout is order-dependent like the eager one. Class: consistent;
CPython implementation detail (the second `__getattr__` call).

**H-C2. Lazy export from a same-named submodule (`lazy_services`).**
OBSERVED: the first `from lazy_services import process` in a fresh
interpreter binds the module. The log shows exactly one `__getattr__` call,
which returned the function. Two plain attribute reads print
`function module`. `importlib.import_module('lazy_services.process')`
returns the submodule and never calls `__getattr__` (`module True`, log
`[]`).

Explanation:
1. The `hasattr` check in `_handle_fromlist` calls `__getattr__`.
2. `__getattr__` imports `lazy_services.process`. By R1 that sets the
   package attribute to the submodule.
3. `__getattr__` returns the function, so `hasattr` is true.
4. `IMPORT_FROM` then looks the name up again. The attribute now exists, so
   normal lookup returns the submodule and `__getattr__` is not called.

Class: consistent; CPython implementation detail. The double lookup is not
specified, and a single-lookup implementation would bind the function.

**H-C3. The real role of `__all__`.** With `__all__ = []`,
`from noall import process` still binds the function, and
`from noall import *` binds nothing. OBSERVED. `__all__` only affects star
imports. Class: consistent; documented rule.

**H-C4. A caching `__getattr__`** (it stores the value in `globals()`).
OBSERVED:
- In a fresh interpreter the from-import binds the function.
- If the submodule is imported first, the from-import binds the module and
  `__getattr__` never runs. The harness requires this step to exit 0.
- If the cache is filled first, `import lazy_cached.process as m` binds the
  function (the reports shape).
- `importlib.import_module('lazy_cached.process')` returns the submodule and
  never calls `__getattr__` (`module True`, log `[]`).

Caching moves the problem; it does not remove it. REPORTED (source of
v0.4): lazy-loader 0.1–0.5 caches the same-name case this way.
lazy-loader 0.6 (PR #171) adds a module subclass whose `__setattr__`
ignores the import system's assignment. That is stable, but it gives up the
§5.4.2 invariant.

OBSERVED (the `importlib.import_module` steps of H-C1, H-C2 and H-C4, all
four versions): `importlib.import_module()` returns the submodule in every
lazy variant, the package attribute is that submodule afterwards, and
`__getattr__` is never called. [DOC] The importlib docs say it returns the
specified module.

### D. Absolute vs relative imports

**H-D1, H-D4. Equivalence.** Each relative statement was placed in a
one-line module inside `services`. It was imported in a fresh interpreter
and after `import consumers.worker`, and compared with its absolute twin in
the same process. OBSERVED (`kind(relative), kind(absolute), relative is
absolute`, identical on all four versions):

| Relative (inside `services/`) | Absolute twin | Fresh | After worker |
|---|---|---|---|
| `from . import process` | `from services import process` | `function function True` | `module module True` |
| `from .operations import process` | `from services.operations import process` | `function function True` | `function function True` |
| `from .process import STAGES` | `from services.process import STAGES` | `tuple tuple True` | `tuple tuple True` |
| `from . import operations` | `from services import operations` | `module module True` | `module module True` |
| `import .process` | `import services.process` | `SyntaxError: invalid syntax` (relative imports exist only in the from-form) | |

From the sibling top-level package `consumers`, the relative forms fail.
OBSERVED (H-D4, all four versions, exit status 1, in a fresh interpreter):

| Relative (inside `consumers/`) | Absolute twin | Result of `import consumers.rel_…` |
|---|---|---|
| `from ..services import process` | `from services import process` | `ImportError: attempted relative import beyond top-level package` |
| `from ..services.process import STAGES` | `from services.process import STAGES` | `ImportError: attempted relative import beyond top-level package` |

All forms that are valid for these modules work, except where they read the
colliding name, and there the relative form fails exactly like the absolute
one. OBSERVED: `python main.py --scenario relative` shows the failure inside
`services/consumer.py` (`from . import process`): on all four versions the
last traceback frame is `File "<LAB>/services/consumer.py", line 14, in
consume`, at `return process(item)`. The harness checks that frame, not the
path that `main.py` prints itself.

[DOC] Language Reference §7.11 allows relative imports
"within the same top package", and PEP 328 defines the dots: "Two or more
leading dots give a relative import to the parent(s) of the current
package, one level per dot after the first." `consumers` and `services`
share no top package, so `..` from `consumers` has nowhere to go. The
documentation row in §9 quotes these sources. Class: consistent; documented
rule.

**H-D2. Bytecode.** OBSERVED on all four versions:

```
import reports.render as render_module     [('IMPORT_NAME', 'reports.render'), ('IMPORT_FROM', 'render')]
from services import process               [('IMPORT_NAME', 'services'), ('IMPORT_FROM', 'process')]
from . import process                      [('IMPORT_NAME', ''), ('IMPORT_FROM', 'process')]
```

Relative and absolute from-imports differ only in the `IMPORT_NAME` operand
and level. Class: consistent; CPython implementation detail (the bytecode).

**H-D3. Relative import in the root `main.py`.** OBSERVED: `python entry.py`
and `python -m entry` both raise
`ImportError: attempted relative import with no known parent package`. This
is the well-known excluded case: a top-level script has no parent package.
It fails before the collision could matter, so trying a relative import
from a root `main.py` cannot fix this problem. [DOC] PEP 328: a module whose
name has no package information, such as `'__main__'`, resolves relative
imports "as if the module were a top level module". Class: consistent;
documented rule.

Answer to candidate D: relative imports fix nothing here. Inside a package
they are the same lookup as the absolute form (H-D1, H-D2, H-D4). In a
top-level script they fail for an unrelated reason (H-D3). Between sibling
top-level packages, such as `consumers` and `services`, a relative import is
impossible (`ImportError: attempted relative import beyond top-level
package`, H-D4), so it can neither cause nor fix the flip.

### E. `sys.modules` vs package attributes; identity

**H-E1. The two views can disagree.** OBSERVED:

```
services fresh: function | sys.modules entry exists: False
services after worker: attribute is sys.modules entry: True
reports: function | sys.modules entry: module | same object: False
```

In `services` the views agree once the flip has happened. In `reports` they
disagree permanently, which breaks the §5.4.2 invariant without any error.

**H-E2. References bound before the flip survive.**
`python main.py --scenario late-binding`: `process('order-42')` through the
early reference still returns `'processed:order-42'` after the worker loads.
`services.process('order-42')`, looked up at call time, raises `TypeError`.
OBSERVED. A from-import copies a reference; it does not create an alias.

**H-E3. Repeated imports and reload.** OBSERVED:
- After the worker, a second `import services.process` leaves
  `services.process` a module: cached modules are not loaded again, so R1
  does not run.
- `importlib.reload(services)` re-runs `__init__.py` and restores the
  function.
- After that reload, `import services.process as m` binds the function, and
  the attribute is no longer the `sys.modules` entry. Reload turned
  `services` into the reverse shape.

**H-E4. Dotted-path resolvers disagree about `reports.render`.** OBSERVED:

| Resolver | Result |
|---|---|
| `operator.attrgetter("render")(reports)` | function |
| `importlib.import_module("reports.render")` | module |
| `pkgutil.resolve_name("reports.render")` | module |
| `pkgutil.resolve_name("reports:render")` | function |
| `pkgutil.resolve_name("reports.render.TEMPLATE")` | `<h1>{}</h1>` |
| `logging.config` `BaseConfigurator.resolve("reports.render.TEMPLATE")` | `ValueError` |
| `pydoc.locate("reports.render")` | function on 3.9.6 and 3.11.15; module on 3.13.9 and 3.14.9 |

[SOURCE] `pydoc` switched to `importlib.import_module` in v3.12.0 (3.12 NOT
RUN). Class: version-specific; stdlib tooling (function on 3.9.6 and
3.11.15, module on 3.13.9 and 3.14.9).

`pydoc.locate` is also a trigger. OBSERVED (step `pydoc.locate as a
trigger`, all four versions):
`pydoc.locate(services.process) -> module | then from services import process -> module`.
[SOURCE] On every version `pydoc.locate` imports each dotted prefix
through `safeimport` before any attribute lookup (`__import__` plus a
`getattr` walk on 3.9.6 and 3.11.15, only `importlib.import_module` on
3.13.9 and 3.14.9; line numbers in §2), so locating `services.process`
loads the submodule and flips the package.
Class: consistent; stdlib tooling.

**H-E5. Once per load, not once per process.** Inside
`mock.patch.dict(sys.modules)` (a common test-isolation idiom), the worker
import flips the attribute. When the block exits, `services.process` is
removed from `sys.modules`, but the package attribute still holds the
orphaned module. The next import loads a new module object and rebinds the
attribute again. OBSERVED:
`after the block: module | in sys.modules: False`,
`next import -> a new module object: True`. The same qualified name then
has two module objects alive. The primary reproduction never touches
`sys.modules`; this experiment uses a standard test idiom on purpose, in its
own interpreter.

**H-E6. Pickle.** With `jobs/__init__.py` defining `process()` and a
`jobs/process.py` present, OBSERVED:
- Before the flip, `pickle.dumps(function)` round-trips.
- After `import jobs.process` it fails:
  `PicklingError: Can't pickle <function process at 0x…>: it's not the same object as jobs.process`.
- A `multiprocessing` pool with the spawn start method runs the early
  reference before the flip (`before: ['job:a']`). After
  `import jobs.process`, sending the same reference to the pool fails with
  the same `PicklingError` (step `spawn pool before and after`).

Pickle finds `sys.modules["jobs"]` and then follows `__qualname__` with
attribute lookups, which now reach the submodule. Class: consistent; stdlib
tooling.

**H-E7. Secondary candidate: the same file under two names.** `app_main.py`
imports `plugin.py`, which imports `app_main`. Running
`python app_main.py` executes the file twice, as `'__main__'` and as
`'app_main'`, and the two module objects have separate state:

```
executing app_main.py as '__main__'
executing app_main.py as 'app_main'
__main__ REGISTRY: []
app_main REGISTRY: ['plugin']
same module object: False
```

OBSERVED. It is real and confusing, but it needs a cycle through the entry
point. Variants also need `sys.path` to contain a package directory. Both
are excluded for the primary, and the trap is well known (Coghlan's "double
import trap", PEP 395).

## 5. Selecting the primary reproduction

Criteria from the brief, checked against the strongest candidate of each
group (✓ meets, ~ partly, ✗ fails):

| Criterion | B1 import order (services shape) | A3 reverse (reports shape) | B3 test collection | C2 lazy same-name | E7 double import |
|---|---|---|---|---|---|
| Same statement works in a fresh interpreter (order-dependent) | ✓ the baseline works (H-B1) | ✗ fails in a fresh interpreter too (H-A3) | ✓ `check_api` passes alone (H-B3) | ✗ the first from-import already binds the module (H-C2) | n/a: nothing fails; the state splits between two module objects (H-E7) |
| Deterministic | ✓ | ✓ | ✓ | ✓ | ✓ |
| Ordinary code only | ✓ | ✓ | ✓ | ~ (PEP 562 hook) | ✓ |
| No circular import | ✓ | ✓ | ✓ | ✓ | ✗ |
| Reproduces with `python main.py` | ✓ | ✓ | ✗ (needs a test runner) | ✓ | ✗ (needs its own entry) |
| Surprising object distinction | ✓ function vs module | ✓ | ✓ | ✓ | ~ (two modules) |
| Practical relevance | ✓ startup order, discovery, tests, tools | ✓ (requests, unittest) | ✓ | ✓ (SPEC 1 ecosystem) | ~ |
| Minimal | ✓ 5 short files | ✓ | ~ | ~ | ✓ |
| Understandable on its own | ✓ | ✓ | ✓ | ~ (double lookup) | ✓ |
| Not a duplicate of a beginner error | ~ (symptom resembles `import tqdm; tqdm()`) | ✓ | ~ | ✓ | ✗ |
| Explains "absolute and relative both failed" | ✓ | ~ | ~ | ✓ | ✗ |

B1 was chosen as the primary. Without the first row, B1 and A3 score the
same (nine ✓ and one ~ each): both reproduce with `python main.py` and need
no cycle, no hook and no tool. B1 is the only candidate that is
order-dependent and also reproduces with `python main.py`, and it keeps the
working control one flag away (`--scenario baseline`). The other candidates
became secondary scenarios (reverse, lazy, discovery, late-binding,
relative) or experiments.
The ~ on "beginner error" is handled by showing the baseline: the same
statement works in a fresh interpreter, so this is not
`import tqdm; tqdm()`.

## 6. Comparison of import statements

The full matrix is in README.md ("Comparing import statements"). It is
printed by `python main.py --scenario compare` and identical on all four
versions. The unit tests check every cell again in its own fresh
interpreter, and they compare all 18 printed rows with the expected table.
Summary:

| Statement | Fresh | After `import consumers.worker` |
|---|---|---|
| `import services` → `services.process` | function | module |
| `import services.process` → `services.process` | module | module |
| `import services.process as process_module` | module | module |
| `from services import process` | function | module |
| `from services import *` | function | module |
| `from services.operations import process` | function | function |
| `importlib.import_module("services.process")` | module | module |
| `from . import process` (in `services/consumer.py`) | function | module |

In `reports`, `import reports.render as render_module`,
`import reports.render` followed by `reports.render`,
`from reports import render` and `from reports.render import render` all
give the function. `importlib.import_module` and
`sys.modules["reports.render"]` give the module.

## 7. Identity observations

From `python main.py --scenario diagnostics` (3.14.9; ids differ per run):

```
State after `import services`
  services.__dict__['process'] -> function services.operations.process (id=0x109f99170, callable=True)
  sys.modules['services.process'] -> <missing> (not present)
...
State after `import consumers.worker`
  services.__dict__['process'] -> module services.process (id=0x109f94860, callable=False)
  sys.modules['services.process'] -> module services.process (id=0x109f94860, callable=False)
  package attribute is sys.modules entry: True
```

The unit tests check the rest:
- After the worker import, only the value of the key `process` in
  `services.__dict__` changes. No key is added or removed
  (`test_attribute_changes_and_namespace_keeps_its_keys`).
- A reference bound earlier `is` `services.operations.process`. A reference
  bound later `is` `sys.modules["services.process"]`, and the two are not
  the same object (`test_identity_of_function_and_module`).
- The entry point's `__spec__` and `__package__` are `None`, and
  `sys.path[0]` is the lab directory (`--verbose`). No path manipulation is
  involved.

## 8. Versions

| Behavior | 3.9.6 | 3.10 | 3.11.15 | 3.12 | 3.13.9 | 3.14.9 | 3.15 | Class |
|---|---|---|---|---|---|---|---|---|
| Core flip (H-A1, H-B1) | ✓ | NOT RUN | ✓ | NOT RUN | ✓ | ✓ | NOT RUN | consistent; documented rule |
| Order dependence and its triggers (H-A1, H-B1, H-B2, H-B3) | ✓ | NOT RUN | ✓ | NOT RUN | ✓ | ✓ | NOT RUN | consistent; undocumented consequence (pinned by `test_rebinding2`) |
| Reverse shape (H-A3) | ✓ | NOT RUN | ✓ | NOT RUN | ✓ | ✓ | NOT RUN | consistent; CPython implementation detail (pinned by `test_rebinding`) |
| Lazy double lookup (H-C1, H-C2) | ✓ | NOT RUN | ✓ | NOT RUN | ✓ | ✓ | NOT RUN | consistent; CPython implementation detail |
| Relative ≡ absolute; `..` between top-level packages and relative imports in a root script fail (H-D1, H-D3, H-D4) | ✓ | NOT RUN | ✓ | NOT RUN | ✓ | ✓ | NOT RUN | consistent; documented rule |
| `logging.config` (H-B5), `pydoc.locate` trigger (H-E4), pickle and spawn pool (H-E6) | ✓ | NOT RUN | ✓ | NOT RUN | ✓ | ✓ | NOT RUN | consistent; stdlib tooling |
| Call hint for top-level modules (H-A5) | no hint | NOT RUN | no hint | NOT RUN (source: hint) | hint | hint | NOT RUN | version-specific; stdlib tooling |
| `mock.patch` dotted target (H-B4) | AttributeError | NOT RUN (source: as 3.9) | patch + flip | NOT RUN | patch + flip | patch + flip | NOT RUN | version-specific; stdlib tooling |
| `pydoc.locate("reports.render")` (H-E4) | function | NOT RUN | function | NOT RUN (source: module) | module | module | NOT RUN | version-specific; stdlib tooling |
| unittest test ids in output | `test (module.Class)` | NOT RUN | `test (module.Class.test)` | NOT RUN | same | same | NOT RUN | version-specific; cosmetic |
| Traceback marker lines | none | NOT RUN | caret-only (`^^^`) lines, for example under `result = process(ITEM)` | NOT RUN | `~~~^^` lines, for example `~~~~^^` under `main()` | same as 3.13.9 | NOT RUN | version-specific; cosmetic |

The classes follow the taxonomy at the top of these notes, including its
test for a regression. Python 3.15 has been released (the docs at
docs.python.org/3 are 3.15.2) but is not installed here. The 3.15 claims
below are HYPOTHESIS or REPORTED.

## 9. Documentation vs observed behavior

| Source | Says | Observed | Assessment |
|---|---|---|---|
| LR §5.4.2 | Loading a submodule binds it on the parent; `sys.modules["spam.foo"]` must be `spam.foo` | H-A1 matches. The invariant is silently broken in `reports` (H-E1) and after reload (H-E3) | Rule accurate; the invariant is not enforced |
| LR §7.11, `as` clause | The `as` name is bound "directly to the imported module" | `import reports.render as render_module` binds a function (H-A3, H-D2) | **Inaccurate** for packages that rebind a submodule name. No issue or doc change reporting this wording was found (search not exhaustive) |
| LR §7.11, from-form | Attribute first, then submodule | Matches (H-A1, H-C1) | Accurate. Order dependence not mentioned |
| Tutorial §6.4 | `from package import item` tests whether the package defines `item` first | Matches | Accurate. The answer changes when the submodule loads |
| Tutorial §6.4.1 (3.11+) | A function in `__init__.py` shadows a same-named submodule for star imports | True only until the submodule is loaded (H-A4, compare table) | Incomplete |
| Data model §3.3.2.1 / PEP 562 | `__getattr__` runs only when normal lookup fails | Matches, and that is why the lazy variants fail (H-C1, H-C2, H-C4) | Accurate for the lookup rule. The from-import double call is not documented, and PEP 562's Discussion says the opposite about `from . import some_global`: "Note that the latter sets the module attribute, thus `__getattr__` will be called only once." A from-import from a package looks the name up twice (the `hasattr` in `_handle_fromlist`, then `IMPORT_FROM`), and `from . import some_global` always names a package, so a `__getattr__` that does not bind the name runs twice (H-C1: `['process', 'process']`). [SOURCE] `_handle_fromlist` runs only for modules with `__path__`, so a from-import from a plain module looks the name up once. Only one that binds it, as the PEP's lazy-submodule example does by importing the submodule, runs once (H-C2) |
| `importlib.import_module` docs | Returns the specified module | Always the module (H-A1, H-E4), also for the lazy packages, whose `__getattr__` it never calls (H-C1, H-C2, H-C4) | Accurate |
| LR §7.11 and §5.7 "Package Relative Imports"; PEP 328 | §7.11: a relative import works "within the same top package", and `from . import mod` in package `pkg` imports `pkg.mod`. §5.7: "relative imports may only use the second form" (the from-form). PEP 328: "Two or more leading dots give a relative import to the parent(s) of the current package, one level per dot after the first." A module named `'__main__'` resolves relative imports "as if the module were a top level module" | A relative form binds what its absolute twin binds, and `import .process` is a `SyntaxError` (H-D1, H-D2, H-D4). `..` from the top-level package `consumers` raises `ImportError: attempted relative import beyond top-level package` (H-D4). A root script cannot use relative imports (H-D3) | Accurate. The two error messages are not described |
| CPython test suite (3.13.9, 3.14.9) | `RelativeImportTests.test_rebinding` expects `import package3.submodule as submodule` to give the rebinding class. `test_rebinding2` expects `from package4 import submodule` to give a class before and the module after `import package4.submodule` | Same behaviors (H-A3, H-A1) | Pinned by regression tests, not declared intended. The tests were added under python/cpython#117860 (2024; PR #118176, also merged into 3.12 as PR #118432). In the PR review their author says they were added only so that a future change in behavior shows up in the tests. The issue is still open, and the core developers there call the inconsistency something to avoid. Absent from the 3.11.15 suite |

## 10. Prior art

The core phenomenon is **not novel**. The lab claims no originality for it.

### Exact duplicates (function or class in `__init__.py` + a later, unrelated load of the same-named submodule)

- Alyssa Coghlan, [*Traps for the Unwary in Python's Import System*](https://ncoghlan-devs-python-notes.readthedocs.io/en/latest/python_concepts/import_traps.html): the "submodules are added to the package namespace" trap. It states the general rule, and the same page covers the double import trap (H-E7).
- [python/cpython#127623](https://github.com/python/cpython/issues/127623) (2024, Python 3.13): a function in `__init__.py`, an empty same-named submodule, `TypeError: 'module' object is not callable` after a submodule import. Closed as not planned.
- [Stack Overflow 17666566](https://stackoverflow.com/questions/17666566) (2013): class `C`, bound in package `A.B` (its `__init__.py`) by `from B import C`, is replaced by the submodule `A.B.C` after `from A.B.C import func2`, so `A.B.func1`, which uses `C`, stops working. The only answer blames circular imports.
- [Stack Overflow 33415379](https://stackoverflow.com/questions/33415379) (2015, Python 2.7): a function disappears from the package after importing from its same-named submodule. Unanswered.
- CPython `test_rebinding2` (python/cpython#117860, 2024): the same order dependence with a class, encoded as a regression test.

### Closely related (same mechanism; different object or variant)

- [bpo-33547](https://bugs.python.org/issue33547) (2018, an int; closed as not a bug, with an explanation of the asymmetry)
- [bpo-2210](https://bugs.python.org/issue2210) (2008, Python 2 implicit relative import; won't fix)
- [bpo-43477](https://bugs.python.org/issue43477) (a proposal to drop the parent binding; refused)
- [bpo-31385](https://bugs.python.org/issue31385) (a star import overwrites a submodule attribute; not a bug)
- [bpo-24029](https://bugs.python.org/issue24029) (led to the §5.4.2 documentation)
- [python/cpython#74210](https://github.com/python/cpython/issues/74210) (bpo-30024; attribute semantics of `import a.b as c` kept on purpose)
- [python/cpython#61836](https://github.com/python/cpython/issues/61836) (bpo-17636; the `IMPORT_FROM` fallback, with an order-dependence discussion in 2013)
- [python/cpython#117860](https://github.com/python/cpython/issues/117860) (`mock.patch` resolution differs between 3.10 and 3.11+; open)
- [python/cpython#106556](https://github.com/python/cpython/issues/106556) (tutorial wording on `__all__`; open)
- Griffe, [*Avoid member-submodule name shadowing*](https://mkdocstrings.github.io/griffe/guide/users/recommendations/python-code/) (both regimes)
- [pyright#3532](https://github.com/microsoft/pyright/issues/3532) and [pyright#2140](https://github.com/microsoft/pyright/issues/2140) ("as designed": runtime order dependence cannot be modelled statically)
- [mypy#7203](https://github.com/python/mypy/issues/7203) (open)
- [ty#4942](https://github.com/astral-sh/ty/issues/4942)
- PEP 562 lazy variant:
  - [SPEC 1](https://scientific-python.org/specs/spec-0001/) caveat (doctests; recommends `_my_func.py`)
  - lazy-loader [PR #8](https://github.com/scientific-python/lazy-loader/pull/8), [PR #9](https://github.com/scientific-python/lazy-loader/pull/9), [issue #54](https://github.com/scientific-python/lazy-loader/issues/54) and [PR #171](https://github.com/scientific-python/lazy-loader/pull/171) (0.6 guard)
  - [huggingface_hub PR #874](https://github.com/huggingface/huggingface_hub/pull/874)
  - scikit-image commit [f0be6ef](https://github.com/scikit-image/scikit-image/commit/f0be6ef7cd3cc6afc232249fe78d3b6ba270cca5) (one test's import changes what another test sees)
- PEP 810 (3.15 lazy imports):
  - [PEP 810](https://peps.python.org/pep-0810/) reification rule (no overwrite)
  - [python/cpython#151208](https://github.com/python/cpython/issues/151208) (this lab's shape under `-X lazy_imports=all`: after `import a.foo`, `a.foo` stayed the function from `__init__.py` on 3.15, where 3.14 gives the submodule; open)
  - [#157757](https://github.com/python/cpython/issues/157757) (`lazy import a.b as c` bound the attribute `a.b` instead of importing the submodule; closed as completed on 2026-09-26)
  - [#158086](https://github.com/python/cpython/issues/158086) (`unittest.main` resolves to the submodule under `-X lazy_imports=all`, reported on a JIT build; open)
  - [#161265](https://github.com/python/cpython/issues/161265) / [PR #161279](https://github.com/python/cpython/pull/161279) (a lazy `from .sub import sub` binding in a package is overwritten when the submodule is imported elsewhere; both open)
  - discussion post [#183](https://discuss.python.org/t/pep-810-explicit-lazy-imports/104131/183)
- Stack Overflow:
  - [22374155](https://stackoverflow.com/questions/22374155) (sympy), [45928549](https://stackoverflow.com/questions/45928549), [54096838](https://stackoverflow.com/questions/54096838), [2519511](https://stackoverflow.com/questions/2519511), [33003728](https://stackoverflow.com/questions/33003728)
  - `mock.patch` and `monkeypatch` cost of the stable shape: [40509588](https://stackoverflow.com/questions/40509588), [52324568](https://stackoverflow.com/questions/52324568), [70220763](https://stackoverflow.com/questions/70220763)
  - [44064445](https://stackoverflow.com/questions/44064445), [26051874](https://stackoverflow.com/questions/26051874), [12558060](https://stackoverflow.com/questions/12558060)

### Related

- [discuss.python.org 25600](https://discuss.python.org/t/module-getattr-invoked-twice-importlib-bug/25600) (package `__getattr__` called twice by a from-import; the double lookup behind H-C1)
- [discuss.python.org 24440](https://discuss.python.org/t/why-do-relative-from-imports-also-add-the-submodule-itself-to-the-namespace/24440)
- [SO 66863566](https://stackoverflow.com/questions/66863566)
- [PEP 690](https://peps.python.org/pep-0690/) (rejected)
- Double import trap: [SO 46708659](https://stackoverflow.com/questions/46708659), [SO 8644596](https://stackoverflow.com/questions/8644596), [PEP 395](https://peps.python.org/pep-0395/) (withdrawn)

### Not found

These searches were reasonable but not exhaustive:
- A source that describes the PEP 562 same-name case in which the first
  from-import binds the module because of the double lookup (H-C2).
- A report that the §7.11 `as`-clause wording is inaccurate. The behavior
  itself is described in SO 45928549, SO 54096838 and bpo-31385. Only SO
  54096838 discusses the import documentation. Its asker asks whether the
  behavior is documented. Its first answer quotes §5.4.2, §5.3 and the §7.11
  from-form steps and says that the module reference never goes through
  attribute lookup. In a comment, the same answerer then concedes that
  Python does use attribute traversal there, against the specification. The
  asker's later answer explains the `as` binding as an attribute lookup of
  `parent.a`. No one there quotes the §7.11 `as` sentence or reports it as a
  documentation error.

Items that were not searched for at all are listed in §12.

## 11. Uncertainties and limitations

- Only macOS was used. Linux, Windows and PyPy were not run. Nothing in the
  mechanism is platform-specific (HYPOTHESIS).
- 3.10, 3.12 and 3.15 were not run. Statements about them come from source
  reading and are labelled.
- pytest results come from one version (pytest 7.4.2 on 3.9.6). The
  requests check also ran on 3.9.6 only. That is why H-B3 and H-A6 are NOT
  VERIFIED on 3.11.15, 3.13.9 and 3.14.9.
- How common the services shape with a callable is in real code is unknown.
  H-A6 OBSERVED it in `curses` and pip, and the reports shape in `unittest`
  and requests. No broader scan was made for these notes.
- The C-level cause of the H-B7 blind spot is inferred from source reading.
- Several prior-art pages were read through a summarizing fetch tool, and
  bugs.python.org returned HTTP 503 at times. Statuses of open issues may
  have changed after 2026-12-05.
- The original problem that motivated the lab is unknown. This lab shows a
  strong candidate that fits the description; it does not prove that it
  was the cause.

## 12. Further experiments

1. Run the suite on 3.10 and 3.12 (for example with an isolated
   `uv python install` into a temporary directory) to replace the
   source-reading claims with runtime evidence.
2. Python 3.15 with `-X lazy_imports=all` (PEP 810). HYPOTHESIS: a lazily
   imported `consumers.worker` that is never used never loads
   `services.process`, so `python main.py` might pass. REPORTED:
   python/cpython#151208 is this lab's shape under that option. A package
   `a` defines a function `foo()` in `__init__.py` and has a submodule
   `a/foo.py`; after `import a.foo`, 3.14 gives the submodule as `a.foo`,
   but 3.15 with `-X lazy_imports=all` kept the function. The issue is open
   on 2026-12-05. Its comments report a partial fix, a relapse in
   3.15.0rc3, and later a passing quick test of one variant on `main` and
   3.15. #161265 reports the reports shape turning order-dependent under lazy
   imports. Both suggest that the lazy rules differ from the eager ones
   here.
3. Import sorters. HYPOTHESIS: with their default settings, isort and ruff
   order `import x` before `from x import y`. That would reorder a working
   `from services import process` / `import consumers.worker` pair into the
   failing order. Neither tool is installed here.
4. Concurrency. During the first load, `sys.modules` already holds
   `services.process` while the attribute is still the function. A thread
   that runs `from services import process` in that window should get the
   function (HYPOTHESIS). Design: block inside `services/process.py` on a
   `threading.Event`.
5. `importlib.util.LazyLoader`, `pytest --import-mode=importlib`, and
   `test.support.import_helper.import_fresh_module` as further triggers or
   cures.
6. A prevalence scan of a real project's virtual environment with
   `diagnostics.name_collisions()` applied to every installed package.
7. Not searched yet: prior art for the `-X importtime` / audit-hook blind
   spot (H-B7), for the `logging.config` fail-then-succeed behavior (H-B5),
   and for the `patch.dict(sys.modules)` orphan (H-E5).
