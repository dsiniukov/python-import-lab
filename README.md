# Python Import Resolution Lab: one import statement, two different objects

![Python standard library only](https://img.shields.io/badge/Python-stdlib%20only-3776AB?logo=python&logoColor=white)
[![Tests](https://github.com/dsiniukov/python-import-lab/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/dsiniukov/python-import-lab/actions/workflows/tests.yml)
[![Open issues](https://img.shields.io/github/issues/dsiniukov/python-import-lab)](https://github.com/dsiniukov/python-import-lab/issues)
[![License MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

**To learn by prediction,** work through [EXERCISES.md](EXERCISES.md) before
you read further or run `python main.py --list`: the rest of this file gives
the answers.

## Objective

This lab reproduces and explains a counterintuitive, documented behavior of
the Python import system. The statement

```python
from services import process
```

binds a **function** in one run and a **module** in another run of the same
program. The interpreter, the working directory and the source code are the
same in both runs, and there is no circular import. The only difference is
whether some other, unrelated code loaded the submodule `services.process`
earlier in the same process. Every import succeeds. The program fails later,
at the call site, with `TypeError: 'module' object is not callable`.

The behavior follows from documented rules (Language Reference
[§5.4.2](https://docs.python.org/3/reference/import.html#submodules) and
[§7.11](https://docs.python.org/3/reference/simple_stmts.html#the-import-statement)).
Its consequences are not spelled out there, and the trap is known
(see [Prior art](#prior-art)). The lab does not claim a discovery. It makes
the mechanism visible, measurable and testable.

**Where it comes from.** The lab was rebuilt around a question from practice.
A function in a module of another package could not be imported or used
correctly from a root `main.py`, and switching between absolute and relative
imports did not help. The original code and exception are not available, so
the lab does not assume a cause. It investigated five candidate mechanisms
([RESEARCH.md](RESEARCH.md)) and chose the one that best fits that description
without circular imports, missing `__init__.py` files, the working directory,
`sys.path` or misspellings.

## The phenomenon in one screen

```
services/__init__.py     from .operations import process        # public API: a function
services/operations.py   def process(item): ...
services/process.py      STAGES = (...)                         # unrelated submodule, same name
consumers/worker.py      from services.process import STAGES    # needs the SUBMODULE
```

```python
# works                              # fails: TypeError: 'module' object is not callable
from services import process         import consumers.worker
process("order-42")                  from services import process
                                     process("order-42")
```

Importing `consumers.worker` loads the submodule `services.process`. Loading a
submodule stores it as an attribute of its parent package, so it replaces the
function that `services/__init__.py` stored under the same name.
`from services import process` returns whatever that attribute holds when the
statement runs.

## Project structure

```
main.py                  Entry point. One scenario per run: python main.py --scenario NAME
diagnostics.py           Introspection helpers for main.py (never imports a lab package)
services/                PRIMARY: function re-exported in __init__.py + same-named submodule
  __init__.py            from .operations import process
  operations.py          def process(item)            <- the function callers want
  process.py             STAGES, stage_label()        <- unrelated submodule named "process"
  consumer.py            from . import process        <- relative import inside the package
consumers/worker.py      from services.process import STAGES   <- the trigger (no cycle)
reports/                 REVERSE shape: __init__.py does `from .render import render`
lazy_services/           PEP 562 lazy export of a function from a same-named submodule
fixes/                   Collision-free copy: services/process.py renamed to stages.py (consumer.py not copied)
suite_demo/              check_api.py passes alone and fails next to check_worker.py
experiments/run_experiments.py   28 predict-run-check experiments behind RESEARCH.md
tests/test_import_resolution.py  unittest suite (behavioral checks run in fresh interpreters)
run_tests.py             Runs the suite; --all-versions: with this and every Python 3.9-3.15 on PATH
README.md  RESEARCH.md  EXERCISES.md
```

Nothing in the primary reproduction (`main.py`, `diagnostics.py`, `services/`,
`consumers/`) edits `sys.path`, `sys.modules` or the import machinery. Two
tests check this. One parses those sources and rejects the usual spellings of
such an edit, including indirect ones such as `from sys import path`,
`p = sys.path`, `os.sys.path`, `vars(services).update(...)` or
`unittest.mock`. A static scan cannot follow dynamic spellings such as
`getattr(sys, "path")`, so the other test runs every scenario in a fresh
interpreter: it records the import machinery before `import main`, runs the
scenario, and checks that `sys.path`, `sys.meta_path`, `sys.path_hooks` and
`builtins.__import__` are unchanged, that every earlier `sys.modules` entry
is still the same object, and that every new entry of the lab is a module
imported under its own name. Some experiments edit import state on purpose,
each in its own child interpreter: H-B7 installs a `sys.meta_path` observer and an
audit hook, H-E3 reloads the package with `importlib.reload`, and H-E5
patches `sys.modules` with `mock.patch.dict`. One unit test repeats the H-E3
reload, also in a child interpreter.

## Requirements

- CPython. The lab was run with CPython 3.9.6, 3.11.15, 3.13.9 and 3.14.9
  (see [Version matrix](#version-matrix)). 3.10, 3.12 and 3.15 were not run.
  The tests use `ast.unparse`, which was added in Python 3.9. Only the
  standard library is used: nothing to install, no virtual environment, no
  configuration.
- Run every command from the lab root (the directory that contains `main.py`).
- The commands say `python`. If your system has no `python` command (for
  example macOS with only the Xcode command line tools), use `python3` or a
  versioned name such as `python3.13`.
- Optional: pytest and requests. The experiment harness runs the pytest
  variants of the test-collection experiment (H-B3) and a requests check
  (H-A6) only if the interpreter can import them. If it cannot, that
  experiment is NOT VERIFIED and the reason is printed, for example
  `(pytest is not installed for this interpreter)`. `--check` still exits 0:
  only a MISMATCH makes it fail.

## Quick start

```bash
python main.py
```

```bash
python main.py --scenario baseline
```

```bash
python main.py --list
```

```bash
python run_tests.py
```

```bash
python experiments/run_experiments.py --summary
```

## Reproduction

### Expected behavior

The default scenario runs three statements. A reader of this code expects the
third one to print `'processed:order-42'`, just as it does without step 1:

```python
import consumers.worker          # 1. an unrelated worker
from services import process     # 2. the public API, exactly as in the baseline
process("order-42")              # 3. expected: 'processed:order-42'
```

### Actual behavior

Output of CPython 3.14.9; 3.13.9 prints exactly the same text. 3.9.6 prints
the same text without the two marker lines `~~~~^^` and `~~~~~~~~^^`. 3.11.15
prints neither of them either, but adds the caret line `^^^^^^^^^^^^^` under
`result = process(ITEM)`. `<LAB>` stands for the lab directory.

```
$ python main.py
Scenario 'import-order': PRIMARY REPRODUCTION: an unrelated module imports the submodule first.
Documented outcome: fails: TypeError (primary reproduction, default)
  1. import consumers.worker    # unrelated worker; it reads services.process.STAGES
  2. from services import process    # the same statement as in --scenario baseline
     bound: module services.process
  3. process('order-42')    # the caller expects 'processed:order-42'
Traceback (most recent call last):
  File "<LAB>/main.py", line 368, in <module>
    main()
    ~~~~^^
  File "<LAB>/main.py", line 364, in main
    function()
    ~~~~~~~~^^
  File "<LAB>/main.py", line 79, in scenario_import_order
    result = process(ITEM)
TypeError: 'module' object is not callable
```

The control runs the same statement in a fresh interpreter:

```
$ python main.py --scenario baseline
Scenario 'baseline': `from services import process` in isolation binds the function.
Documented outcome: works
  1. from services import process
     bound: function services.operations.process
  2. process('order-42')
     -> 'processed:order-42'
```

Add `--verbose` to a scenario to print the interpreter and the entry point:
`sys.version`, `sys.executable`, `sys.path` and the entry point's `__name__`,
`__package__`, `__file__` and `__spec__`. All scenarios except `compare` and
`discovery` then also print the binding of the name under test: its type,
`callable()`, id, whether it `is` the package attribute and the `sys.modules`
entry, and the `__spec__` of the package (and of the bound object if it is a
module). `import-order`, `late-binding` and `discovery` also print the
package attribute and the `sys.modules` entry with their ids, whether they
are the same object, and the names in the package namespace. `compare`
prints only the interpreter block. `--scenario diagnostics` prints all of
these blocks without `--verbose`, step by step, and never calls the function.

### All scenarios

Each command starts a fresh interpreter. Failures are real exceptions with
real tracebacks, and the exit status is 1.

| `python main.py --scenario …` | What it shows | Exit | Result (last line) |
|---|---|---|---|
| `import-order` (default) | **Primary.** An unrelated import changes what the from-import binds | 1 | `TypeError: 'module' object is not callable` |
| `baseline` | The same statement in isolation | 0 | `-> 'processed:order-42'` |
| `late-binding` | A reference bound before the flip keeps working; `services.process(...)` looked up later fails | 1 | `TypeError: 'module' object is not callable` |
| `discovery` | Plugin discovery (`pkgutil.iter_modules` + `importlib.import_module`) triggers it; no code names `services.process` | 1 | `TypeError: 'module' object is not callable` |
| `relative` | `from . import process` inside the package fails the same way | 1 | `TypeError` raised in `services/consumer.py` |
| `reverse` | `import reports.render as render_module` binds the **function** | 1 | `AttributeError: 'function' object has no attribute 'TEMPLATE'` |
| `lazy` | PEP 562 lazy export: the **first** from-import already binds the module | 1 | `TypeError: 'module' object is not callable` |
| `compare` | Every import form, each in its own fresh interpreter | 0 | three tables (below) |
| `fixed` | Caller-side fix: `from services.operations import process` | 0 | `-> 'processed:order-42'` |
| `fixed-layout` | Package-side fix: the submodule is renamed (`fixes/`) | 0 | `name collisions in fixes.services: none` |
| `diagnostics` | Namespace, `sys.modules`, ids and specs at every step | 0 | a summary: `` `from services import process` bound module services.process `` and why |

## Root cause

Three documented rules combine:

1. **Loading a submodule binds it on its parent.** Language Reference §5.4.2:
   when a submodule is loaded by any mechanism, "a binding is placed in the
   parent module's namespace to the submodule object". CPython does this in
   `importlib._bootstrap._find_and_load_unlocked` with
   `setattr(parent_module, child, module)`. It happens only when the
   submodule is actually *loaded*, i.e. when it is not yet in `sys.modules`.
   That is normally once per process, but once per load to be exact (see
   H-E5 in RESEARCH.md).
2. **A package's namespace is its `__init__.py` globals.** The line
   `from .operations import process` writes the name `process` into the same
   dictionary in which the import system later stores the submodule. The last
   writer wins, and nothing restores the earlier value.
3. **`from package import name` reads the attribute first.** It imports a
   submodule `package.name` only when the attribute is missing
   (Language Reference §7.11; tutorial
   [§6.4](https://docs.python.org/3/tutorial/modules.html#packages)). CPython
   implements this in `_handle_fromlist` (`elif not hasattr(module, x)`) and
   in the `IMPORT_FROM` opcode (attribute lookup first, then a fallback to
   `sys.modules["package.name"]`).

Timeline of the primary reproduction:

| Event | `services.__dict__["process"]` | `sys.modules["services.process"]` |
|---|---|---|
| `import services` runs `__init__.py` | the function | not present |
| `import consumers.worker` executes `from services.process import STAGES`: the submodule is loaded, then `setattr(services, "process", <module>)` | **the module** | the module |
| `from services import process` reads the attribute | the module (bound) | the module |
| `import services.process` again | the module (unchanged: cached, no load) | the module |

Why it is hard to diagnose:

- No import fails. The traceback contains no import frames and points at the
  call `process(ITEM)`.
- The message names neither the package nor the submodule. When you call a
  top-level module such as `pprint`, Python 3.13 and 3.14 add
  `Did you mean: 'pprint.pprint(...)'?`. They add nothing for a submodule
  like `services.process` (experiment H-A5).
- The failing statement is identical to the working one. The cause is
  another module, possibly in another package, possibly imported much
  earlier or by a tool (test collection, plugin discovery, `mock.patch`).

## Comparing import statements

`python main.py --scenario compare` runs every statement in its own fresh
interpreter. The tables below are its output on 3.14.9. They are identical
on 3.9.6, 3.11.15 and 3.13.9.

```
Package `services`: function re-exported in __init__.py + unrelated submodule process.py
  statement                                        inspected                  fresh interpreter  after `import consumers.worker`
  -----------------------------------------------  -------------------------  -----------------  -------------------------------
  import services                                  services.process           function           module
  import services.process                          services.process           module             module
  import services.process as process_module        process_module             module             module
  from services import process                     process                    function           module
  from services import *                           process                    function           module
  from services.operations import process          process                    function           function
  m = importlib.import_module('services.process')  m                          module             module
  services/consumer.py: from . import process      services.consumer.process  function           module

Package `reports`: __init__.py does `from .render import render`
  statement                                      inspected                      fresh interpreter
  ---------------------------------------------  -----------------------------  -----------------
  import reports.render as render_module         render_module                  function
  import reports.render                          reports.render                 function
  from reports import render                     render                         function
  from reports.render import render              render                         function
  from reports.render import TEMPLATE            TEMPLATE                       str
  m = importlib.import_module('reports.render')  m                              module
  import reports                                 sys.modules['reports.render']  module

Package `lazy_services`: PEP 562 __getattr__ imports the same-named submodule
  statement                                                  inspected  fresh interpreter
  ---------------------------------------------------------  ---------  -----------------
  from lazy_services import process                          process    module
  import lazy_services; first = lazy_services.process        first      function
  import lazy_services; ...; second = lazy_services.process  second     module
```

What the tables show:

- Every form that reads the package attribute changes behavior after the
  worker import: `services.process`, `from services import process`,
  `from services import *` and the relative `from . import process`. Only
  naming the module that defines the function
  (`from services.operations import process`) is stable.
- **Inside one package, relative and absolute forms are equivalent.**
  `from . import process` binds the very same object as
  `from services import process` in both histories, and so does every other
  relative form tried inside `services/` (H-D1, H-D4). The bytecode differs
  only in the operand and level of `IMPORT_NAME` (H-D2). Switching between
  them cannot fix or cause this problem.
- **From a root script or between top-level packages, relative imports
  cannot be used at all.** They work only within one top-level package
  (§7.11). In the root `main.py`, `from .services import process` raises
  `ImportError: attempted relative import with no known parent package`,
  because a top-level script has no parent package (H-D3). Between the two
  top-level packages, `from ..services import process` in `consumers/`
  raises `ImportError: attempted relative import beyond top-level package`
  (H-D4). So code outside `services` can only use absolute imports, and of
  those only `from services.operations import process` is stable.
- **`import a.b as c` is an attribute lookup.** It compiles to `IMPORT_NAME`
  followed by `IMPORT_FROM`. In `reports`, whose `__init__.py` rebinds the
  name, it binds the function. §7.11 says the name is "bound directly to the
  imported module". CPython binds the attribute `a.b`, and falls back to
  `sys.modules["a.b"]` only when the attribute is missing.
- **CPython's own test suite pins both shapes.**
  `RelativeImportTests.test_rebinding` and `test_rebinding2` in
  `Lib/test/test_import` were added for python/cpython#117860 and are
  present in 3.13.9 and 3.14.9. `test_rebinding2` asserts that
  `from package4 import submodule` gives a class in a fresh interpreter and
  the module after `import package4.submodule`.
- `importlib.import_module()` always returns the module: it returns the
  `sys.modules` entry. In the lazy packages it never even calls
  `__getattr__` (H-C1, H-C2, H-C4).
- `__all__` affects only `from package import *` (H-C3, H-A4).
- `lazy_services`: the first `from lazy_services import process` binds the
  module, because `from`-import looks the name up twice. The first lookup
  calls `__getattr__`, which imports the submodule. The second lookup then
  finds the submodule attribute (H-C2, a CPython implementation detail).

## Fixes

### Recommended

| Fix | How | Pros | Cons |
|---|---|---|---|
| **Import from the defining module** (caller side; `--scenario fixed`) | `from services.operations import process` | One-line change in the caller. Works in every import order. Needs no control over the package | Couples callers to the internal module layout. Other callers that use `services.process` are still exposed. The package API remains a trap |
| **No public name equals a submodule name** (package side; `--scenario fixed-layout`, `fixes/`) | Rename the submodule (`process.py` → `stages.py`), make it private (`_process.py`), or rename the function (`process_item`) | Removes the cause for every caller and every import order. Matches the advice of [Griffe](https://mkdocstrings.github.io/griffe/guide/users/recommendations/python-code/) and [SPEC 1](https://scientific-python.org/specs/spec-0001/) | Renaming a public module or function is an API change. Code that imports `services.process` needs a migration. A compatibility shim named `process.py` would bring the collision back |
| **Guard it with a test** | In a fresh interpreter, `diagnostics.name_collisions(package)` lists submodules whose name is bound to something else (see `FixTests` in the test suite) | Catches new collisions before users do | Must run in a fresh interpreter (after the flip the collision is invisible). Cannot see lazy exports that are not resolved yet |

### Not recommended

- **Reordering imports** (`from services import process` before
  `import consumers.worker`). It works only because an early reference was
  bound before the flip (`--scenario late-binding`). Any other module, test
  runner, plugin loader or import sorter can change the order again, and
  `services.process` is still the module for everyone else.
- **Loading the submodule in `__init__.py` before the re-export.** This pins
  the function, but then `import services.process as m` returns the function,
  and the package attribute no longer matches `sys.modules` (H-A2, H-E1). That
  is the reverse trap.
- **A PEP 562 lazy export.** The first from-import already binds the module
  (H-C2). A caching `__getattr__` is still order-dependent (H-C4).
- **`importlib.reload(services)`.** Not ordinary application code. It restores
  the function and turns the package into the reverse shape (H-E3).
- **Switching between absolute and relative imports.** No effect inside a
  package (H-D1, H-D4). Not possible from a root script or between two
  top-level packages (H-D3, H-D4).
- **Changing `__all__`.** No effect on explicit imports (H-C3).
- **A `__setattr__` guard** such as lazy-loader 0.6's `_ShadowGuardModule`.
  It makes the attribute stable by ignoring the import system's assignment,
  which deliberately breaks the §5.4.2 invariant. Reasonable inside a
  library that owns the pattern, too clever for application code.

## Finding the trigger in your own code

1. **Temporary probe** (catches every load mechanism). Put this at the top of
   the colliding submodule, run the program, and remove it afterwards
   (H-B6):

   ```python
   import traceback
   for frame in traceback.extract_stack()[:-1]:
       if not frame.filename.startswith("<frozen"):
           print(f"[probe] {frame.filename}:{frame.lineno}: {frame.line}")
   ```

   For `python main.py` it prints the chain ending in
   `consumers/worker.py:10: from services.process import STAGES`.
2. **Without editing files**, install a `sys.meta_path` finder that only
   observes (its `find_spec` returns `None`). It sees every load
   (experiment H-B7 contains a complete example).
3. **Know the blind spots.** `python -X importtime` and an `"import"` audit
   hook (`sys.addaudithook`) report modules loaded by import statements. They
   do not report a module that `importlib.import_module()` loads directly,
   and plugin discovery works that way (H-B7). `--scenario discovery` loads
   `services.process`, and it does not appear in the `-X importtime` output.
4. **Audit packages** in a fresh interpreter with
   `diagnostics.name_collisions()`.

## Tests

```bash
python run_tests.py
```

```bash
python run_tests.py --all-versions
```

```bash
python experiments/run_experiments.py --check --summary
```

- `run_tests.py` discovers `tests/` (equivalent:
  `python -m unittest discover -s tests -t .`) and runs 33 tests. No test
  imports a lab package in the test process. Every behavioral check runs in
  a fresh interpreter started with `-B -E -s` (the experiment harness drops
  `-s` for its pytest and requests steps). Source checks only parse files
  with `ast`: three integrity tests do nothing else, and one scenario test
  also parses `main.py`.
- Scenarios that reproduce the problem are expected to fail. Their tests pass
  when they fail exactly as documented: exit status 1 and the documented
  exception as the last line of stderr.
- The tests check:
  - exit codes, exception types and messages, and return values;
  - that the primary reproduction and `--scenario baseline` bind `process`
    with the same statement, `from services import process`, in the source
    of `main.py`, not only in the printed label;
  - function vs module identity (`is`, `id`, `callable`);
  - which `services.__dict__` entries change;
  - the import-form matrix in both histories, and all 18 rows that
    `--scenario compare` prints;
  - survival of earlier references;
  - repeated imports and `reload`;
  - relative ≡ absolute, including bytecode;
  - lazy exports;
  - both fixes and the collision audit;
  - the `suite_demo` pass-alone / fail-together demonstration;
  - `--verbose`, `--list` and invalid arguments;
  - that the primary sources contain no import-system manipulation, also in
    indirect spellings such as `from sys import path` or `p = sys.path`; that
    no scenario changes the import machinery at run time; and that there is
    no import cycle;
  - that no experiment in the harness contradicts its prediction (no
    MISMATCH; NOT VERIFIED is allowed).
- `--all-versions` runs the suite with this interpreter and each Python
  3.9–3.15 found on `PATH` and marks missing versions `NOT RUN`. It exits 1
  if any run fails or if no interpreter could run.

## Version matrix

Run on macOS (Apple silicon) on 2026-12-05. Versions that were not installed
were not run, and nothing is claimed for them from runtime evidence.

| Python | Interpreter | `main.py` scenarios | Test suite | Experiments |
|---|---|---|---|---|
| 3.9.6 | `/usr/bin/python3` (Xcode command line tools) | 11/11 as documented | 33 tests, OK | 28 CONFIRMED |
| 3.10 | — | NOT RUN | NOT RUN | NOT RUN |
| 3.11.15 | Homebrew `python3.11` | 11/11 as documented | 33 tests, OK | 26 CONFIRMED, 2 NOT VERIFIED (H-A6: requests is not installed; H-B3: pytest is not installed) |
| 3.12 | — | NOT RUN | NOT RUN | NOT RUN |
| 3.13.9 | Homebrew `python3.13` | 11/11 as documented | 33 tests, OK | 26 CONFIRMED, 2 NOT VERIFIED (H-A6: requests is not installed; H-B3: pytest is not installed) |
| 3.14.9 | Homebrew `python3.14` | 11/11 as documented | 33 tests, OK | 26 CONFIRMED, 2 NOT VERIFIED (H-A6: requests is not installed; H-B3: pytest is not installed) |
| 3.15 | — | NOT RUN | NOT RUN | NOT RUN |

No experiment gave MISMATCH on any version. pytest and requests are
installed only in the user site of `/usr/bin/python3` (3.9.6). On the other
three versions the other steps of H-A6 and H-B3 still match their
predictions, but the steps that need those tools could not be checked.

Classification of the observed behaviors. Each class is written as
"<version class>; <nature class>", with the scheme defined in RESEARCH.md
(taxonomy). The version class is consistent, version-specific or regression.
The nature class is documented rule, undocumented consequence, CPython
implementation detail, stdlib tooling or cosmetic.

| Behavior | Class |
|---|---|
| Submodule load replaces the package attribute; from-import reads the attribute (H-A1) | consistent; documented rule (§5.4.2, §7.11) |
| Import-order dependence; test-collection and plugin-discovery triggers (H-A1, H-B1, H-B2, H-B3) | consistent; undocumented consequence (pinned by CPython's `test_rebinding2`) |
| `import a.b as c` binds the attribute `a.b` (the reverse shape; H-A3, H-D2) | consistent; CPython implementation detail (pinned by CPython's `test_rebinding`; contradicts the §7.11 wording) |
| Relative ≡ absolute inside a package; relative imports fail in a root script and between top-level packages (H-D1, H-D3, H-D4) | consistent; documented rule (§7.11, §5.7, PEP 328) |
| First lazy from-import binds the module (double lookup; H-C1, H-C2) | consistent; CPython implementation detail |
| `logging.config` fails once, then succeeds (H-B5); `pydoc.locate("services.process")` is a trigger (H-E4); pickle and a spawn pool reject the early reference (H-E6) | consistent; stdlib tooling |
| "Did you mean" hint for called top-level modules (H-A5) | version-specific; stdlib tooling (absent on 3.9.6 and 3.11.15, present on 3.13.9 and 3.14.9) |
| `mock.patch("services.process.STAGES")` (H-B4) | version-specific; stdlib tooling (`AttributeError` on 3.9.6; on 3.11.15, 3.13.9 and 3.14.9 it works but loads the submodule, so the package flips) |
| `pydoc.locate("reports.render")` (H-E4) | version-specific; stdlib tooling (function on 3.9.6 and 3.11.15, module on 3.13.9 and 3.14.9) |
| unittest test ids in the output (H-B3) | version-specific; cosmetic (`test (module.Class)` on 3.9.6, `test (module.Class.test)` on 3.11.15, 3.13.9 and 3.14.9) |
| Traceback marker lines | version-specific; cosmetic (none on 3.9.6; caret-only lines on 3.11.15, for example under `result = process(ITEM)`; `~~~^^` lines on 3.13.9 and 3.14.9, for example `~~~~^^` under `main()`) |

RESEARCH.md explains when a change would count as a regression. By reading
the CPython source at release tags (runtime NOT RUN), the 3.10 behavior of
`mock.patch` matches 3.9, and the error hint and the `pydoc.locate` change
first appear in 3.12.0. Python 3.15 is released but was not installed. Its
PEP 810 lazy imports (`-X lazy_imports=all`) change when submodules are
loaded, and python/cpython#151208 reports this lab's shape behaving
differently under that option, so the primary reproduction may behave
differently there. See RESEARCH.md, "Further experiments".

## Why this is a better explanation than a circular import

- The dependency graph has no cycle: `services` never imports `consumers`
  (a test checks this).
- No import fails, so there is no `ImportError` or "partially initialized
  module" message to point at the imports.
- The same statement works or fails depending on process history, which
  matches "I tried absolute and relative imports" (inside a package neither
  changes anything, and between two top-level packages a relative import
  fails outright: H-D1, H-D4) and "it worked somewhere else" (a different
  entry point, test or tool loads a different set of modules).
- It survives the usual checklist: `__init__.py` present, run from the
  right directory, no typos, nothing shadows the standard library, no
  `sys.path` tricks.


## References

Python documentation:
- Language Reference [§5.4.2 Submodules](https://docs.python.org/3/reference/import.html#submodules) and [§5.3.1 The module cache](https://docs.python.org/3/reference/import.html#the-module-cache)
- Language Reference [§7.11 The import statement](https://docs.python.org/3/reference/simple_stmts.html#the-import-statement)
- Tutorial [§6.4 Packages](https://docs.python.org/3/tutorial/modules.html#packages) and [§6.4.1 Importing * From a Package](https://docs.python.org/3/tutorial/modules.html#importing-from-a-package)
- [importlib](https://docs.python.org/3/library/importlib.html), [`__import__`](https://docs.python.org/3/library/functions.html#import__), Data model [§3.3.2.1 Customizing module attribute access](https://docs.python.org/3/reference/datamodel.html#customizing-module-attribute-access)

PEPs:
- [PEP 562](https://peps.python.org/pep-0562/) (module `__getattr__`)
- [PEP 328](https://peps.python.org/pep-0328/) and [PEP 366](https://peps.python.org/pep-0366/) (relative imports)
- [PEP 451](https://peps.python.org/pep-0451/) (module specs)
- [PEP 810](https://peps.python.org/pep-0810/) (explicit lazy imports, 3.15)

CPython source (line numbers verified in the local stdlib of each version):
- `Lib/importlib/_bootstrap.py`, `_find_and_load_unlocked`, the `setattr(parent_module, child, module)` line: 3.9.6 l.992, 3.11.15 l.1155, 3.13.9 l.1339, 3.14.9 l.1350.
- `_handle_fromlist`, the `elif not hasattr(module, x)` line: 3.9.6 l.1055, 3.11.15 l.1229, 3.13.9 l.1412, 3.14.9 l.1431.
- `IMPORT_FROM` (`Python/ceval.c`), with the sys.modules fallback from [bpo-17636](https://github.com/python/cpython/issues/61836).

<a id="prior-art"></a>Prior art (full classified list in RESEARCH.md):
- Same phenomenon:
  - Alyssa Coghlan, [Traps for the Unwary in Python's Import System](https://ncoghlan-devs-python-notes.readthedocs.io/en/latest/python_concepts/import_traps.html) (the "submodules are added to the package namespace" trap)
  - [python/cpython#127623](https://github.com/python/cpython/issues/127623) (closed as not planned)
  - [Stack Overflow 17666566](https://stackoverflow.com/questions/17666566)
  - [Stack Overflow 33415379](https://stackoverflow.com/questions/33415379)
  - CPython's `test_rebinding2` ([python/cpython#117860](https://github.com/python/cpython/issues/117860))
- Closely related:
  - [bpo-33547](https://bugs.python.org/issue33547) and [bpo-2210](https://bugs.python.org/issue2210)
  - the [Griffe guidance](https://mkdocstrings.github.io/griffe/guide/users/recommendations/python-code/)
  - [pyright#3532](https://github.com/microsoft/pyright/issues/3532)
  - the [SPEC 1 caveat](https://scientific-python.org/specs/spec-0001/) and [lazy-loader#171](https://github.com/scientific-python/lazy-loader/pull/171)
  - [python/cpython#74210](https://github.com/python/cpython/issues/74210) (bpo-30024)
