# Exercises: predict, then run

Each exercise asks for a prediction before you run anything. Write the
prediction down. Then run the commands, compare the output with your
prediction, and explain any difference in one or two sentences. The answers
are not in this file.

Do all the exercises before you read README.md or RESEARCH.md, and before
you run `python main.py --list` or the experiment harness (except where a
**Run** step does): they give the answers, also to later exercises. When you
have finished, compare your explanations with the sections and experiments
named under **Compare with**. RESEARCH.md describes each experiment (H-A1
and so on), and `python -B experiments/run_experiments.py --only H-XX` runs
one (replace H-XX with an id from **Compare with**).

Ground rules:

- Each exercise quotes the code that its prediction needs. Open a lab file
  only after you have written your prediction: the docstrings and comments
  in the lab explain the results, also those of later exercises.
- Read an exercise only down to **Run** until you have written your
  prediction. The **Explain** questions refer to the results.
- Run every command from the lab root (the directory that contains
  `main.py`). Use `python3` if your system has no `python` command.
- `-B` stops Python from writing `__pycache__` directories into the lab.
- Every command starts a new interpreter. Nothing carries over from one
  command to the next.
- Exercises that edit files say so. Do them in a copy, so the lab and its
  tests stay intact:

  ```bash
  cp -R . /tmp/import-lab-copy
  ```

  ```bash
  cd /tmp/import-lab-copy
  ```

Helper used below: `type(x).__name__` prints `function`, `module`, `str`,
and so on.

---

## 1. Same statement, different history

The code of the `services` package, without docstrings and comments:

```python
# services/__init__.py
from .operations import process
__all__ = ["process"]

# services/operations.py
def process(item):
    return f"processed:{item}"

# services/process.py
STAGES = ("received", "validated", "processed")

def stage_label(stage):
    return f"{STAGES.index(stage) + 1}/{len(STAGES)} {stage}"
```

**Predict.** For each line, what will `type(process).__name__` be?

| First statement in the process | `from services import process` gives |
|---|---|
| (nothing) | ? |
| `import services.process` | ? |
| `import importlib.util; importlib.util.find_spec("services.process")` | ? |
| `import pkgutil, services; list(pkgutil.iter_modules(services.__path__))` | ? |
| `def load(): import services.process` (defined, never called) | ? |
| the same function, defined and then called | ? |

**Run.**

```bash
python -B -c "from services import process; print(type(process).__name__)"
```

```bash
python -B -c "import services.process; from services import process; print(type(process).__name__)"
```

```bash
python -B -c "import importlib.util; importlib.util.find_spec('services.process'); from services import process; print(type(process).__name__)"
```

```bash
python -B -c "import pkgutil, services; list(pkgutil.iter_modules(services.__path__)); from services import process; print(type(process).__name__)"
```

```bash
python -B -c "
def load():
    import services.process
from services import process
print(type(process).__name__)"
```

```bash
python -B -c "
def load():
    import services.process
load()
from services import process
print(type(process).__name__)"
```

**Explain.** What exactly distinguishes the lines that changed the result
from the lines that did not?

**Compare with:** RESEARCH.md §3 (R1) and H-A1.

---

## 2. The main program

**Predict.** `main.py` imports `consumers.worker` and then runs
`from services import process; process("order-42")`. This is the code of
`consumers/worker.py`:

```python
from services.process import STAGES

def run(item):
    return [f"{item}:{stage}" for stage in STAGES]
```

Does it import anything that is called `process`? Will `python -B main.py`
succeed? If not, which exception, and on which line?

**Run.**

```bash
python -B main.py
```

```bash
python -B main.py --scenario baseline
```

**Explain.** Which statements does the traceback show, and which does it
leave out? Run `python -B main.py --scenario diagnostics` and find the step at which
`services.__dict__['process']` changes.

**Compare with:** README "Root cause" and H-B1.

---

## 3. Early and late references

**Predict** what each of the two `print` calls produces:

```bash
python -B -c "
import services
from services import process
import consumers.worker
print(process('a'))
print(services.process('a'))"
```

**Run** it. Then run `python -B main.py --scenario late-binding`.

**Explain.** Do `process` and `services.process` refer to the same object at
the time of each call? Would `import services` followed only by
`services.process(...)` calls be safer or less safe than
`from services import process`?

**Compare with:** H-E2.

---

## 4. Absolute or relative?

`services/consumer.py` reaches the package API with a relative import. Its
code:

```python
from . import process

def consume(item):
    return process(item)
```

**Predict.** Does `consume("a")` from `services.consumer` work after
`import consumers.worker`? Would changing `from . import process` to
`from services import process` change the result?

**Run.**

```bash
python -B -c "
import consumers.worker
import services.consumer
from services import process
print(type(services.consumer.process).__name__, services.consumer.process is process)"
```

```bash
python -B -c "import dis; dis.dis(compile('from . import process', '<x>', 'exec')); dis.dis(compile('from services import process', '<x>', 'exec'))"
```

Then, in your copy, change `services/consumer.py` to the absolute form and
run `python -B main.py --scenario relative` before and after the change.

**Predict, then run in your copy:** put `from .services import process` at
the top of a new file `entry.py` in the lab root, and run
`python -B entry.py`.

**Predict, then run in your copy:** put `from ..services import process` in
a new file `consumers/rel_api.py`, and run
`python -B -c "import consumers.rel_api"`.

**Explain.** What can a relative import change, and what can it not?

**Compare with:** H-D1, H-D2, H-D3, H-D4.

---

## 5. The reverse shape

The code of the `reports` package:

```python
# reports/__init__.py
from .render import render
__all__ = ["render"]

# reports/render.py
TEMPLATE = "<h1>{}</h1>"

def render(title):
    return TEMPLATE.format(title)
```

**Predict** the output of each command:

```bash
python -B -c "import reports.render as m; print(type(m).__name__)"
```

```bash
python -B -c "import importlib; print(type(importlib.import_module('reports.render')).__name__)"
```

```bash
python -B -c "import reports, sys; print(reports.render is sys.modules['reports.render'])"
```

**Run** them, then `python -B main.py --scenario reverse`.

**Explain.** The Language Reference says that in `import a.b as c` the name
`c` is bound "directly to the imported module". Is that what happened? Which
lookup does Python actually perform? (Hint: disassemble the statement.)

**Compare with:** H-A3, H-D2, H-E1, RESEARCH.md §9.

---

## 6. Does importing again help?

**Predict** each printed line:

```bash
python -B -c "
import importlib, sys
import consumers.worker, services
import services.process
print(1, type(services.process).__name__)
importlib.reload(services)
print(2, type(services.process).__name__)
import services.process as m
print(3, type(m).__name__)
print(4, services.process is sys.modules['services.process'])"
```

**Run** it.

**Explain** each printed line. Is `reload` an acceptable fix in application
code?

**Compare with:** H-E3, and R1 in RESEARCH.md §3 ("once per load").

---

## 7. `__all__`

**Predict.** Suppose `services/__init__.py` set `__all__ = []` instead of
`__all__ = ["process"]`. Would `from services import process` still work in
a fresh interpreter? Would `from services import *` still bind `process`?

**Run.** In your copy, change `__all__ = ["process"]` in
`services/__init__.py` to `__all__ = []`, then run:

```bash
python -B -c "from services import process; print(type(process).__name__)"
```

```bash
python -B -c "
ns = {}
exec('from services import *', ns)
print(sorted(k for k in ns if not k.startswith('__')))"
```

**Explain.** What is `__all__` for?

**Compare with:** H-C3, H-A4.

---

## 8. A lazy export

The code of `lazy_services`, which exports `process` lazily with a PEP 562
module `__getattr__`. `_getattr_log` records every call of `__getattr__`.

```python
# lazy_services/__init__.py
import importlib

__all__ = ["process"]
_LAZY_EXPORTS = {"process": ".process"}
_getattr_log = []

def __getattr__(name):
    if name in _LAZY_EXPORTS:
        module = importlib.import_module(_LAZY_EXPORTS[name], __name__)
        value = getattr(module, name)
        _getattr_log.append((name, type(value).__name__))
        return value
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

def __dir__():
    return sorted(set(globals()) | set(_LAZY_EXPORTS))

# lazy_services/process.py
def process(item):
    return f"lazily processed:{item}"
```

**Predict.** In a fresh interpreter, what does
`from lazy_services import process` bind, and how many times is
`__getattr__` called?

**Run.**

```bash
python -B -c "
import sys
from lazy_services import process
print(type(process).__name__, sys.modules['lazy_services']._getattr_log)"
```

```bash
python -B -c "
import lazy_services
print(type(lazy_services.process).__name__, type(lazy_services.process).__name__)"
```

**Explain.** Compare what `__getattr__` returned with what the statement
bound. How many attribute lookups does one `from package import name`
perform?

**Compare with:** H-C1, H-C2, H-C4.

---

## 9. Tests alone and together

The code of the two test files:

```python
# suite_demo/check_api.py
import unittest

import services

class PublicApiCheck(unittest.TestCase):
    def test_process_through_package_attribute(self):
        self.assertEqual(services.process("order-42"), "processed:order-42")

# suite_demo/check_worker.py
import unittest

import consumers.worker

class WorkerCheck(unittest.TestCase):
    def test_lifecycle_trail(self):
        self.assertEqual(
            consumers.worker.run("order-42"),
            ["order-42:received", "order-42:validated", "order-42:processed"],
        )
```

**Predict** the result of each command (OK or FAILED):

```bash
python -B -m unittest suite_demo.check_api
```

```bash
python -B -m unittest suite_demo.check_api suite_demo.check_worker
```

```bash
python -B -m unittest suite_demo.check_worker suite_demo.check_api
```

**Run** them.

**Explain.** Compare the second and third commands. What does a test runner
do before it runs the first test?

**Compare with:** H-B3.

---

## 10. Tools that resolve dotted names

**Predict** what each prints on your Python version:

```bash
python -B -c "
from unittest import mock
try:
    with mock.patch('services.process.STAGES', ('patched',)):
        print('patch applied')
except AttributeError:
    print('patch failed')
from services import process
print(type(process).__name__)"
```

```bash
python -B -c "import pydoc; print(type(pydoc.locate('reports.render')).__name__)"
```

```bash
python -B -c "import pydoc; pydoc.locate('services.process'); from services import process; print(type(process).__name__)"
```

**Run** them, and if you have several Python versions, run them with each.

**Explain.** Which of these tools read attributes and which import modules?
Which of them changed the program's state as a side effect?

**Compare with:** H-B4, H-E4.

---

## 11. Find the culprit

Pretend you do not know which module loads `services.process`. The
discovery scenario loads every submodule of `services` the way a plugin
system does:

```python
for info in pkgutil.iter_modules(services.__path__, prefix="services."):
    importlib.import_module(info.name)
```

**Predict.** Which of these tools will name the line that loads it in
`python -B main.py --scenario discovery`?

1. `python -B -X importtime main.py --scenario discovery`
2. An audit hook: `sys.addaudithook` reacting to the `"import"` event
3. A `sys.meta_path` finder whose `find_spec` prints the stack and returns `None`
4. A temporary stack print at the top of `services/process.py` (in your copy)

**Run** at least 1 and 4. The harness runs all four:

```bash
python -B experiments/run_experiments.py --only H-B6,H-B7
```

**Explain** why some tools see the load and others do not.

**Compare with:** H-B6, H-B7.

---

## 12. Choose a fix

**Predict**, for each change below, whether `python -B main.py` passes
**and** whether
`python -B -m unittest suite_demo.check_api suite_demo.check_worker` passes:

| Change | `main.py` | suite_demo |
|---|---|---|
| a. In `main.py`, move `from services import process` above `import consumers.worker` | ? | ? |
| b. In `main.py`, use `from services.operations import process` | ? | ? |
| c. Rename `services/process.py` to `services/stages.py` and update `consumers/worker.py` | ? | ? |
| d. In `services/__init__.py`, add `from . import process as _stages` before the re-export | ? | ? |

For change d, also predict `python -B -c "import services.process as m; print(m.STAGES)"`.

**Run** the commands in your copy. Make one change at a time and undo it
before the next. `main.py` imports inside a scenario function: for changes a
and b, edit `scenario_import_order`.

**Explain.** Which changes remove the cause, and which only move it?

**Compare with:** README "Fixes", H-A2, `fixes/`.

---

## 13. In the wild

**Predict**, then run:

```bash
python -B -c "import unittest.main as m; print(type(m).__name__, m.__name__)"
```

```bash
python -B -c "
from curses import has_key as before
import curses.has_key
from curses import has_key as after
print(type(before).__name__, type(after).__name__)"
```

(`curses` is not available on Windows.)

**Explain** which of the two lab shapes each one follows.

**Compare with:** H-A6.
