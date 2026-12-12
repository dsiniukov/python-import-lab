"""Reproducible experiments behind RESEARCH.md.

Every step starts a FRESH interpreter (the one running this script) with
``-B -E -s`` (``-B -E`` for the steps that need pytest or requests from the
user site), so no import state leaks between steps. Experiments that need a
different package layout build it in a temporary directory that is deleted
afterwards; nothing in the lab directory is modified.

    python experiments/run_experiments.py               # run everything
    python experiments/run_experiments.py --list        # ids and titles
    python experiments/run_experiments.py --only H-A2,H-C4
    python experiments/run_experiments.py --summary     # one line per experiment
    python experiments/run_experiments.py --check       # exit 1 on any MISMATCH

Each experiment states a prediction, runs, prints the raw output, and checks
the output against the prediction for the running interpreter:

    CONFIRMED     every step was checked and matches the prediction
    MISMATCH      at least one step contradicts the prediction (the prediction
                  or the model behind it is wrong)
    NOT VERIFIED  no step contradicts the prediction, but at least one step
                  could not be checked on this interpreter: no prediction was
                  recorded for this Python version, or a tool the step needs
                  (pytest, requests, pip, curses) is not installed for it.
                  The reason is printed next to the verdict.

Code snippets run with ``python -c``. They can use ``sys``, ``types`` and
``kind(obj)``, which returns ``'function'``, ``'module'`` or the type name.
Absolute paths are shown as ``<LAB>`` (this lab) and ``<TMP>`` (a temporary
directory).
"""

import argparse
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import textwrap

ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
VERSION = sys.version_info[:2]

# Interpreters that were actually run while writing the lab. A prediction that
# differs between versions is only checked on these versions.
OLD = ((3, 9), (3, 11))
NEW = ((3, 13), (3, 14))

PRELUDE = textwrap.dedent(
    """\
    import sys, types
    def kind(obj):
        if isinstance(obj, types.ModuleType):
            return "module"
        if isinstance(obj, types.FunctionType):
            return "function"
        return type(obj).__name__
    """
)


class Run:
    """One fresh-interpreter step: a code snippet (str) or interpreter arguments (list)."""

    def __init__(self, label, source, user_site=False, display=None):
        self.label = label
        self.source = source
        self.user_site = user_site  # drop -s, for tools installed in the user site (pytest)
        self.display = display  # optional filter for the printed transcript (checks see all)


class Experiment:
    def __init__(self, id, title, prediction, runs, check, setup="the lab's own packages",
                 files=None, copy=()):
        self.id = id
        self.title = title
        self.prediction = prediction
        self.runs = runs
        self.check = check  # (results, version) -> list of problems, or NotVerified
        self.setup = setup
        self.files = files or {}  # temporary layout: relative path -> content
        self.copy = copy  # lab files/directories copied into the temporary layout first


# ---------------------------------------------------------------------------
# Checks. ``results`` maps a run label to (exit status, output). A check
# returns a list of problems (empty: the output matches the prediction), or
# NotVerified when a step could not be checked on this interpreter.
# ---------------------------------------------------------------------------

class NotVerified:
    """The result of a check that could not be made; ``reasons`` say why."""

    def __init__(self, *reasons):
        self.reasons = reasons


def expect(label, *fragments, exit_code=None, absent=()):
    def check(results, version):
        status, output = results[label]
        problems = [f"[{label}] missing {item!r}" for item in fragments if item not in output]
        problems += [f"[{label}] unexpected {item!r}" for item in absent if item in output]
        if exit_code is not None and status != exit_code:
            problems.append(f"[{label}] exit status {status}, expected {exit_code}")
        return problems
    return check


def expect_line(label, predicate, description, present=True):
    def check(results, version):
        found = any(predicate(line) for line in results[label][1].splitlines())
        return [] if found == present else [f"[{label}] {description}"]
    return check


def all_of(*checks):
    """Run every check. Any problem means MISMATCH, even if another check was not made."""
    def check(results, version):
        problems, reasons = [], []
        for inner in checks:
            found = inner(results, version)
            if isinstance(found, NotVerified):
                reasons += [reason for reason in found.reasons if reason not in reasons]
            else:
                problems += found
        return NotVerified(*reasons) if reasons and not problems else problems
    return check


def on_versions(*table):
    """``table`` holds (versions, check) pairs; any other version is NOT VERIFIED."""
    def check(results, version):
        for versions, inner in table:
            if version in versions:
                return inner(results, version)
        return NotVerified(f"no prediction recorded for Python {version[0]}.{version[1]}")
    return check


def unless_missing(tool, label, marker, inner):
    """NOT VERIFIED if step ``label`` printed ``marker`` (``tool`` is missing), else ``inner``."""
    def check(results, version):
        if marker in results[label][1]:
            return NotVerified(f"{tool} is not installed for this interpreter")
        return inner(results, version)
    return check


def importtime_line(name):
    return lambda line: line.startswith("import time:") and line.rstrip().endswith(" " + name)


def lab_importtime_only(output):
    """Keep the -X importtime header and the lines for lab packages; count the rest."""
    lab = ("services", "consumers", "reports", "lazy_services", "fixes", "diagnostics")
    kept, omitted = [], 0
    for line in output.splitlines():
        if line.startswith("import time:") and "imported package" not in line:
            name = line.rsplit("|", 1)[-1].strip()
            if name.split(".")[0] not in lab:
                omitted += 1
                continue
        kept.append(line)
    kept.append(f"[{omitted} import-time lines for standard-library modules omitted]")
    return "\n".join(kept)


# ---------------------------------------------------------------------------
# Temporary layouts
# ---------------------------------------------------------------------------

OPERATIONS = 'def process(item):\n    return f"processed:{item}"\n'
STAGES_MODULE = 'STAGES = ("received", "validated", "processed")\n'

LAZY_TEMPLATE = '''\
import importlib

_LAZY_EXPORTS = {{"process": "{target}"}}
_getattr_log = []


def __getattr__(name):
    if name in _LAZY_EXPORTS:
        _getattr_log.append(name)
        module = importlib.import_module(_LAZY_EXPORTS[name], __name__)
        value = getattr(module, name)
{cache}        return value
    raise AttributeError(f"module {{__name__!r}} has no attribute {{name!r}}")
'''


def lazy_init(target, cache=False):
    cache_line = "        globals()[name] = value  # cache the resolved value\n" if cache else ""
    return LAZY_TEMPLATE.format(target=target, cache=cache_line)


PROBE = '''\
import traceback  # TEMPORARY probe: report every frame that led to this load

for _frame in traceback.extract_stack()[:-1]:
    if not _frame.filename.startswith("<frozen"):
        print(f"[probe] {_frame.filename}:{_frame.lineno}: {_frame.line}")

'''

OBSERVERS = '''\
import os, runpy, sys, traceback

def report(source):
    print(f"{source}: services.process is being loaded")
    here = os.getcwd()
    for frame in traceback.extract_stack()[:-2]:
        path = os.path.abspath(frame.filename)
        if not frame.filename.startswith("<") and path.startswith(here):
            print(f"    {os.path.relpath(path)}:{frame.lineno}: {frame.line}")

class LoadObserver:
    """A meta path finder that only observes: it never returns a spec."""
    def find_spec(self, name, path=None, target=None):
        if name == "services.process":
            report("meta_path observer")
        return None

def audit(event, args):
    if event == "import" and args[0] == "services.process":
        report("audit hook")

sys.meta_path.insert(0, LoadObserver())
sys.addaudithook(audit)
sys.argv = ["main.py", "--scenario", "{scenario}"]
runpy.run_path("main.py", run_name="__main__")
'''


def observers(scenario):
    return OBSERVERS.replace("{scenario}", scenario)


# ---------------------------------------------------------------------------
# Experiments. The ids are the hypothesis ids used in RESEARCH.md.
# ---------------------------------------------------------------------------

EXPERIMENTS = [
    # -- A: a package attribute and a submodule with the same name -------------
    Experiment(
        "H-A1",
        "Any first load of services.process flips `from services import process`",
        "Function in a fresh interpreter and after find_spec / iter_modules (they do not load "
        "the submodule); module after every mechanism that loads it.",
        [
            Run("fresh interpreter", "from services import process\nprint(kind(process))"),
            Run("after `import services.process`",
                "import services.process\nfrom services import process\nprint(kind(process))"),
            Run("after `from services.process import STAGES`",
                "from services.process import STAGES\nfrom services import process\n"
                "print(kind(process))"),
            Run("after importlib.import_module",
                "import importlib\nimportlib.import_module('services.process')\n"
                "from services import process\nprint(kind(process))"),
            Run("after __import__",
                "__import__('services.process')\nfrom services import process\nprint(kind(process))"),
            Run("after a function-local import",
                "def helper():\n    import services.process\nhelper()\n"
                "from services import process\nprint(kind(process))"),
            Run("after importlib.util.find_spec",
                "import importlib.util\nimportlib.util.find_spec('services.process')\n"
                "from services import process\nprint(kind(process))"),
            Run("after pkgutil.iter_modules",
                "import pkgutil, services\nlist(pkgutil.iter_modules(services.__path__))\n"
                "from services import process\nprint(kind(process))"),
        ],
        all_of(
            expect("fresh interpreter", "function"),
            # A traceback says "in <module>", so these also need a clean exit.
            expect("after `import services.process`", "module", exit_code=0),
            expect("after `from services.process import STAGES`", "module", exit_code=0),
            expect("after importlib.import_module", "module", exit_code=0),
            expect("after __import__", "module", exit_code=0),
            expect("after a function-local import", "module", exit_code=0),
            expect("after importlib.util.find_spec", "function"),
            expect("after pkgutil.iter_modules", "function"),
        ),
    ),
    Experiment(
        "H-A2",
        "Loading the submodule in __init__.py BEFORE the re-export pins the function",
        "`from pinned import process` is a function in every order, but "
        "`import pinned.process as m` is then ALSO the function, so m.STAGES fails.",
        [
            Run("fresh interpreter", "from pinned import process\nprint(kind(process))"),
            Run("after `import pinned.process`",
                "import pinned.process\nfrom pinned import process\nprint(kind(process))"),
            Run("import pinned.process as m",
                "import pinned.process as m\nprint(kind(m))\n"
                "try:\n    m.STAGES\nexcept AttributeError as exc:\n    print('AttributeError:', exc)"),
            Run("from pinned.process import STAGES",
                "from pinned.process import STAGES\nprint(STAGES)"),
        ],
        all_of(
            expect("fresh interpreter", "function"),
            expect("after `import pinned.process`", "function"),
            expect("import pinned.process as m",
                   "function\nAttributeError: 'function' object has no attribute 'STAGES'"),
            expect("from pinned.process import STAGES", "('received', 'validated', 'processed')"),
        ),
        setup="pinned/__init__.py: `from . import process as _process_module` "
              "then `from .operations import process`",
        files={
            "pinned/__init__.py": "from . import process as _process_module  # loads the submodule\n"
                                  "from .operations import process  # then rebinds the name\n",
            "pinned/operations.py": OPERATIONS,
            "pinned/process.py": STAGES_MODULE,
        },
    ),
    Experiment(
        "H-A3",
        "The reverse shape: `import reports.render as render_module` binds a function",
        "reports/__init__.py runs `from .render import render`, so the function replaces the "
        "submodule attribute for good: the module-looking import binds the function.",
        [Run("python main.py --scenario reverse", ["main.py", "--scenario", "reverse"])],
        expect("python main.py --scenario reverse",
               "bound: function reports.render.render",
               "-> module reports.render",
               "AttributeError: 'function' object has no attribute 'TEMPLATE'",
               exit_code=1),
    ),
    Experiment(
        "H-A4",
        "A star import imports the __all__ names that are missing, and only those",
        "starpkg (__all__ lists an unbound submodule): the star import loads and binds the "
        "submodule. services: `process` is bound, so the submodule is NOT loaded. "
        "lazy_services: the existence check calls __getattr__, which loads the submodule, "
        "so the star import binds the module.",
        [
            Run("from starpkg import *",
                "from starpkg import *\nprint(kind(helpers), 'starpkg.helpers' in sys.modules)"),
            Run("from services import *",
                "from services import *\nprint(kind(process), 'services.process' in sys.modules)"),
            Run("from lazy_services import *",
                "from lazy_services import *\nprint(kind(process))\n"
                "print('__getattr__ calls:', sys.modules['lazy_services']._getattr_log)"),
        ],
        all_of(
            expect("from starpkg import *", "module True"),
            expect("from services import *", "function False"),
            expect("from lazy_services import *",
                   "module\n__getattr__ calls: [('process', 'function')]"),
        ),
        setup="starpkg/__init__.py: `__all__ = ['helpers']` with starpkg/helpers.py; "
              "plus the lab's services and lazy_services",
        files={"starpkg/__init__.py": "__all__ = ['helpers']\n", "starpkg/helpers.py": "VALUE = 1\n"},
        copy=("services", "lazy_services"),
    ),
    Experiment(
        "H-A5",
        "The error message never mentions the submodule or the package attribute",
        "Calling services.process (a submodule) gives exactly \"'module' object is not callable\" "
        "on every version. 3.13+ adds a 'Did you mean' hint when a TOP-LEVEL module is called "
        "and has a same-named attribute; a submodule never gets it.",
        [
            Run("submodule services.process",
                "import consumers.worker\nfrom services import process\n"
                "try:\n    process('x')\nexcept TypeError as exc:\n    print(exc)"),
            Run("top-level module pprint",
                "import pprint\ntry:\n    pprint('x')\nexcept TypeError as exc:\n    print(exc)"),
        ],
        all_of(
            expect("submodule services.process", "'module' object is not callable",
                   absent=("Did you mean",)),
            on_versions(
                (NEW, expect("top-level module pprint",
                             "'module' object is not callable. Did you mean: 'pprint.pprint(...)'?")),
                (OLD, expect("top-level module pprint", "'module' object is not callable",
                             absent=("Did you mean",))),
            ),
        ),
        setup="the lab's services package and the stdlib module pprint",
    ),
    Experiment(
        "H-A6",
        "Real code has both shapes: curses.has_key, pip._internal.main (A1); unittest.main, "
        "requests.__version__ (A3)",
        "curses.has_key and pip._internal.main change from a callable to a module once their "
        "same-named submodules are imported; `import unittest.main as m` binds a class and "
        "`import requests.__version__ as v` binds a str.",
        [
            Run("curses.has_key",
                "try:\n    from curses import has_key as before\nexcept ImportError:\n"
                "    print('curses is not available on this platform')\nelse:\n"
                "    import curses.has_key\n    from curses import has_key as after\n"
                "    print(kind(before), '->', kind(after))"),
            Run("pip._internal.main",
                "try:\n    import pip\n    from pip._internal import main as before\n"
                "except ImportError:\n    print('pip is not installed for this interpreter')\n"
                "else:\n    import pip._internal.main\n"
                "    from pip._internal import main as after\n"
                "    print('pip', pip.__version__ + ':', kind(before), '->', kind(after))"),
            Run("unittest.main",
                "import importlib\nimport unittest.main as m\n"
                "print('import unittest.main as m ->', kind(m), m.__name__)\n"
                "print('importlib.import_module ->', "
                "kind(importlib.import_module('unittest.main')))"),
            Run("requests.__version__ (third party)",
                "try:\n    import requests\nexcept ImportError:\n"
                "    print('requests is not installed for this interpreter')\nelse:\n"
                "    import importlib\n    import requests.__version__ as v\n"
                "    print('requests', requests.__version__ + ':', "
                "'import requests.__version__ as v ->', kind(v), '| import_module ->', "
                "kind(importlib.import_module('requests.__version__')))",
                user_site=True),
        ],
        all_of(
            unless_missing("curses", "curses.has_key", "curses is not available",
                           expect("curses.has_key", "builtin_function_or_method -> module")),
            unless_missing("pip", "pip._internal.main", "pip is not installed",
                           expect("pip._internal.main", ": function -> module")),
            expect("unittest.main", "import unittest.main as m -> type TestProgram",
                   "importlib.import_module -> module"),
            unless_missing("requests", "requests.__version__ (third party)",
                           "requests is not installed",
                           expect("requests.__version__ (third party)",
                                  "import requests.__version__ as v -> str | "
                                  "import_module -> module")),
        ),
        setup="the standard library, plus pip and requests where installed",
    ),
    # -- B: when does the order change, and how to find out who changed it -----
    Experiment(
        "H-B1",
        "The primary reproduction: the same statement, two outcomes",
        "`python main.py` (worker imported first) fails with TypeError; "
        "`python main.py --scenario baseline` works.",
        [
            Run("python main.py", ["main.py"]),
            Run("python main.py --scenario baseline", ["main.py", "--scenario", "baseline"]),
        ],
        all_of(
            expect("python main.py", "bound: module services.process",
                   "TypeError: 'module' object is not callable", exit_code=1),
            expect("python main.py --scenario baseline",
                   "bound: function services.operations.process",
                   "-> 'processed:order-42'", exit_code=0),
        ),
    ),
    Experiment(
        "H-B2",
        "Plugin discovery triggers it without naming services.process anywhere",
        "pkgutil.iter_modules + importlib.import_module loads every submodule, so the later "
        "from-import binds the module.",
        [Run("python main.py --scenario discovery", ["main.py", "--scenario", "discovery"])],
        expect("python main.py --scenario discovery", "imported services.process",
               "bound: module services.process", "TypeError: 'module' object is not callable",
               exit_code=1),
    ),
    Experiment(
        "H-B3",
        "Test collection: a check passes alone and fails in the full run",
        "unittest and pytest import every listed test module before running any test, so the "
        "API check fails whenever the worker check is collected, in either order. "
        "`pytest --doctest-modules` imports every module of a package, which is enough.",
        [
            Run("unittest: check_api alone", ["-m", "unittest", "suite_demo.check_api"]),
            Run("unittest: check_api check_worker",
                ["-m", "unittest", "suite_demo.check_api", "suite_demo.check_worker"]),
            Run("unittest: check_worker check_api",
                ["-m", "unittest", "suite_demo.check_worker", "suite_demo.check_api"]),
            Run("unittest discover",
                ["-m", "unittest", "discover", "-s", "suite_demo", "-t", ".", "-p", "check_*.py"]),
            Run("pytest: check_api alone",
                ["-m", "pytest", "-q", "-p", "no:cacheprovider", "suite_demo/check_api.py"],
                user_site=True),
            Run("pytest: both files",
                ["-m", "pytest", "-q", "-p", "no:cacheprovider",
                 "suite_demo/check_api.py", "suite_demo/check_worker.py"],
                user_site=True),
            Run("pytest --doctest-modules services + check_api",
                ["-m", "pytest", "-q", "-p", "no:cacheprovider", "--doctest-modules",
                 "suite_demo/check_api.py", "services"],
                user_site=True),
        ],
        all_of(
            expect("unittest: check_api alone", "Ran 1 test", "\nOK", exit_code=0),
            expect("unittest: check_api check_worker",
                   "TypeError: 'module' object is not callable", "FAILED (errors=1)", exit_code=1),
            expect("unittest: check_worker check_api",
                   "TypeError: 'module' object is not callable", "FAILED (errors=1)", exit_code=1),
            expect("unittest discover", "Ran 2 tests", "FAILED (errors=1)", exit_code=1),
            unless_missing("pytest", "pytest: check_api alone", "No module named pytest",
                           expect("pytest: check_api alone", "1 passed", exit_code=0)),
            unless_missing("pytest", "pytest: both files", "No module named pytest",
                           expect("pytest: both files", "1 failed, 1 passed", exit_code=1)),
            # services contains no doctests: collecting its modules is enough.
            unless_missing("pytest", "pytest --doctest-modules services + check_api",
                           "No module named pytest",
                           expect("pytest --doctest-modules services + check_api",
                                  "1 failed in", exit_code=1)),
        ),
        setup="the lab's suite_demo package (pytest steps run only if pytest is installed)",
    ),
    Experiment(
        "H-B4",
        "unittest.mock.patch resolves dotted targets differently across versions",
        "3.9 walks attributes: the patch fails on the function and nothing flips. 3.11+ uses "
        "pkgutil.resolve_name: the patch works but loads the submodule, so `process` is a "
        "module after the patch has been undone.",
        [
            Run("patch('services.process.STAGES')",
                "from unittest import mock\n"
                "try:\n    with mock.patch('services.process.STAGES', ('patched',)):\n"
                "        print('patch applied')\n"
                "except AttributeError:\n    print('patch failed: AttributeError')\n"
                "from services import process\n"
                "print('afterwards `from services import process` ->', kind(process))"),
        ],
        on_versions(
            (((3, 11),) + NEW, expect("patch('services.process.STAGES')", "patch applied",
                                      "afterwards `from services import process` -> module")),
            (((3, 9),), expect("patch('services.process.STAGES')", "patch failed: AttributeError",
                               "afterwards `from services import process` -> function")),
        ),
    ),
    Experiment(
        "H-B5",
        "logging.config's resolver fails once, flips the package, then succeeds",
        "Attempt 1 walks attributes, meets the function, then imports "
        "'services.process.STAGES' as a module; that import fails AFTER loading "
        "services.process. Attempt 2 finds the module attribute and succeeds.",
        [
            Run("BaseConfigurator.resolve twice",
                "import logging.config\nconfigurator = logging.config.BaseConfigurator({})\n"
                "for attempt in (1, 2):\n"
                "    try:\n"
                "        value = configurator.resolve('services.process.STAGES')\n"
                "        print(f'attempt {attempt}: {value!r}')\n"
                "    except ValueError as exc:\n"
                "        print(f'attempt {attempt}: ValueError: {exc}')"),
        ],
        expect("BaseConfigurator.resolve twice",
               "attempt 1: ValueError: Cannot resolve 'services.process.STAGES': "
               "No module named 'services.process.STAGES'; 'services.process' is not a package",
               "attempt 2: ('received', 'validated', 'processed')"),
    ),
    Experiment(
        "H-B6",
        "Finding the trigger: a temporary probe at the top of the submodule",
        "Printing the stack while the submodule executes names the import that loaded it, "
        "for statement imports and importlib.import_module alike.",
        [
            Run("python main.py", ["main.py"]),
            Run("python main.py --scenario discovery", ["main.py", "--scenario", "discovery"]),
        ],
        all_of(
            expect("python main.py", "import consumers.worker",
                   os.path.join("consumers", "worker.py"), "from services.process import STAGES"),
            expect("python main.py --scenario discovery", "importlib.import_module(info.name)"),
        ),
        setup="a copy of the lab with the probe added to the top of services/process.py",
        copy=("main.py", "diagnostics.py", "services", "consumers", "reports", "lazy_services",
              "fixes"),
        files={"services/process.py": PROBE + STAGES_MODULE},
    ),
    Experiment(
        "H-B7",
        "Finding the trigger without editing files: what -X importtime and audit hooks miss",
        "-X importtime and the 'import' audit event report loads made by import statements, but "
        "not loads made with importlib.import_module (the discovery scenario). A sys.meta_path "
        "observer sees both.",
        [
            Run("-X importtime main.py", ["-X", "importtime", "main.py"],
                display=lab_importtime_only),
            Run("-X importtime main.py --scenario discovery",
                ["-X", "importtime", "main.py", "--scenario", "discovery"],
                display=lab_importtime_only),
            Run("observers + main.py", observers("import-order")),
            Run("observers + main.py --scenario discovery", observers("discovery")),
        ],
        all_of(
            expect_line("-X importtime main.py", importtime_line("services.process"),
                        "no importtime line for services.process"),
            expect_line("-X importtime main.py --scenario discovery",
                        importtime_line("services.operations"),
                        "no importtime line for services.operations"),
            expect_line("-X importtime main.py --scenario discovery",
                        importtime_line("services.process"),
                        "unexpected importtime line for services.process", present=False),
            expect("observers + main.py", "audit hook: services.process is being loaded",
                   "meta_path observer: services.process is being loaded",
                   os.path.join("consumers", "worker.py") + ":"),
            expect("observers + main.py --scenario discovery",
                   "meta_path observer: services.process is being loaded",
                   "importlib.import_module(info.name)",
                   absent=("audit hook:",)),
        ),
    ),
    # -- C: PEP 562 lazy exports ------------------------------------------------
    Experiment(
        "H-C1",
        "A lazy export from a DIFFERENTLY named module is order-dependent too",
        "Fresh: function, and __getattr__ runs twice for one from-import (the existence check "
        "and the binding each look the name up). After `import lazy_other.process`: module, "
        "and __getattr__ is never called. importlib.import_module('lazy_other.process') "
        "returns the submodule, which is then the package attribute; __getattr__ is never "
        "called.",
        [
            Run("fresh interpreter",
                "from lazy_other import process\nprint(kind(process))\n"
                "print('__getattr__ calls:', sys.modules['lazy_other']._getattr_log)"),
            Run("after `import lazy_other.process`",
                "import lazy_other.process\nfrom lazy_other import process\nprint(kind(process))\n"
                "print('__getattr__ calls:', sys.modules['lazy_other']._getattr_log)"),
            Run("importlib.import_module",
                "import importlib\nm = importlib.import_module('lazy_other.process')\n"
                "import lazy_other\nprint(kind(m), lazy_other.process is m)\n"
                "print('__getattr__ calls:', lazy_other._getattr_log)"),
        ],
        all_of(
            expect("fresh interpreter", "function\n__getattr__ calls: ['process', 'process']"),
            expect("after `import lazy_other.process`", "module\n__getattr__ calls: []"),
            expect("importlib.import_module", "module True\n__getattr__ calls: []", exit_code=0),
        ),
        setup="lazy_other/__init__.py: PEP 562 __getattr__ maps process -> .operations; "
              "unrelated lazy_other/process.py",
        files={
            "lazy_other/__init__.py": lazy_init(".operations"),
            "lazy_other/operations.py": OPERATIONS,
            "lazy_other/process.py": STAGES_MODULE,
        },
    ),
    Experiment(
        "H-C2",
        "A lazy export from a SAME-named submodule binds the module on the first from-import",
        "__getattr__ is called once and returns the function, but the import inside it binds "
        "the submodule as the package attribute, and the from-import then reads that attribute. "
        "importlib.import_module('lazy_services.process') returns the submodule and never "
        "calls __getattr__.",
        [
            Run("fresh interpreter",
                "from lazy_services import process\nprint(kind(process))\n"
                "print('__getattr__ calls:', sys.modules['lazy_services']._getattr_log)"),
            Run("attribute access twice",
                "import lazy_services\nprint(kind(lazy_services.process), "
                "kind(lazy_services.process))"),
            Run("importlib.import_module",
                "import importlib\nm = importlib.import_module('lazy_services.process')\n"
                "import lazy_services\nprint(kind(m), lazy_services.process is m)\n"
                "print('__getattr__ calls:', lazy_services._getattr_log)"),
        ],
        all_of(
            expect("fresh interpreter", "module\n__getattr__ calls: [('process', 'function')]"),
            expect("attribute access twice", "function module"),
            expect("importlib.import_module", "module True\n__getattr__ calls: []", exit_code=0),
        ),
    ),
    Experiment(
        "H-C3",
        "__all__ does not control explicit imports",
        "With __all__ = [], `from noall import process` still works; only the star import is "
        "affected (it binds nothing).",
        [
            Run("explicit and star import",
                "from noall import process\nprint('explicit:', kind(process))\n"
                "namespace = {}\nexec('from noall import *', namespace)\n"
                "print('star bound:', sorted(k for k in namespace if not k.startswith('__')))"),
        ],
        expect("explicit and star import", "explicit: function", "star bound: []"),
        setup="noall/__init__.py re-exports process and sets __all__ = []",
        files={
            "noall/__init__.py": "from .operations import process\n\n__all__ = []\n",
            "noall/operations.py": OPERATIONS,
        },
    ),
    Experiment(
        "H-C4",
        "Caching the lazy value fixes the first import but not the import order",
        "Fresh: function. If the submodule is imported first, __getattr__ never runs: module. "
        "If the cache is filled first, `import lazy_cached.process as m` binds the function. "
        "importlib.import_module('lazy_cached.process') returns the submodule and never calls "
        "__getattr__.",
        [
            Run("fresh interpreter", "from lazy_cached import process\nprint(kind(process))"),
            Run("submodule imported first",
                "import lazy_cached.process\nfrom lazy_cached import process\nprint(kind(process))"),
            Run("cache filled first, then import-as",
                "from lazy_cached import process\nimport lazy_cached.process as m\nprint(kind(m))"),
            Run("importlib.import_module",
                "import importlib\nm = importlib.import_module('lazy_cached.process')\n"
                "import lazy_cached\nprint(kind(m), lazy_cached.process is m)\n"
                "print('__getattr__ calls:', lazy_cached._getattr_log)"),
        ],
        all_of(
            expect("fresh interpreter", "function"),
            expect("submodule imported first", "module", exit_code=0),
            expect("cache filled first, then import-as", "function"),
            expect("importlib.import_module", "module True\n__getattr__ calls: []", exit_code=0),
        ),
        setup="lazy_cached/__init__.py: __getattr__ maps process -> .process and caches it",
        files={
            "lazy_cached/__init__.py": lazy_init(".process", cache=True),
            "lazy_cached/process.py": OPERATIONS,
        },
    ),
    # -- D: relative versus absolute --------------------------------------------
    Experiment(
        "H-D1",
        "A relative import binds the very same object as its absolute twin",
        "`from . import process` in services/consumer.py and `from services import process` "
        "bind the identical object, in both histories.",
        [
            Run("fresh interpreter",
                "import services.consumer\nfrom services import process\n"
                "print(kind(process), services.consumer.process is process)"),
            Run("after `import consumers.worker`",
                "import consumers.worker\nimport services.consumer\nfrom services import process\n"
                "print(kind(process), services.consumer.process is process)"),
            Run("python main.py --scenario relative", ["main.py", "--scenario", "relative"]),
        ],
        all_of(
            expect("fresh interpreter", "function True"),
            expect("after `import consumers.worker`", "module True"),
            # main.py prints "services/consumer.py" itself; the traceback frame proves it.
            expect("python main.py --scenario relative",
                   os.path.join("services", "consumer.py") + '", line',
                   "    return process(item)",
                   "TypeError: 'module' object is not callable", exit_code=1),
        ),
    ),
    Experiment(
        "H-D2",
        "`import a.b as c` compiles to IMPORT_NAME + IMPORT_FROM (an attribute lookup)",
        "Bytecode shows IMPORT_NAME 'reports.render' followed by IMPORT_FROM 'render'; the "
        "absolute and relative from-imports differ only in the IMPORT_NAME operand (and level).",
        [
            Run("bytecode",
                "import dis\n"
                "for source in ('import reports.render as render_module',\n"
                "               'from services import process',\n"
                "               'from . import process'):\n"
                "    code = compile(source, '<lab>', 'exec')\n"
                "    ops = [(i.opname, i.argval) for i in dis.get_instructions(code)\n"
                "           if i.opname.startswith('IMPORT')]\n"
                "    print(f'{source:<42} {ops}')"),
        ],
        expect("bytecode",
               "import reports.render as render_module     "
               "[('IMPORT_NAME', 'reports.render'), ('IMPORT_FROM', 'render')]",
               "from services import process               "
               "[('IMPORT_NAME', 'services'), ('IMPORT_FROM', 'process')]",
               "from . import process                      "
               "[('IMPORT_NAME', ''), ('IMPORT_FROM', 'process')]"),
        setup="no files; compiles three statements",
    ),
    Experiment(
        "H-D3",
        "A relative import in the root main.py fails before the real problem is reached",
        "A top-level file run as a script (or with -m) has no parent package, so "
        "`from .services import process` raises ImportError (an excluded, well-known case).",
        [
            Run("python entry.py", ["entry.py"]),
            Run("python -m entry", ["-m", "entry"]),
        ],
        all_of(
            expect("python entry.py",
                   "ImportError: attempted relative import with no known parent package",
                   exit_code=1),
            expect("python -m entry",
                   "ImportError: attempted relative import with no known parent package",
                   exit_code=1),
        ),
        setup="entry.py containing only `from .services import process`",
        files={"entry.py": "from .services import process\n"},
    ),
    Experiment(
        "H-D4",
        "Every relative form inside the package binds what its absolute twin binds",
        "Each relative statement, run in a module of the services package, binds the same "
        "object as its absolute twin in both histories. `import .process` is not valid syntax: "
        "relative imports exist only in the from-form. From the sibling top-level package "
        "consumers, `from ..services import process` and `from ..services.process import "
        "STAGES` raise ImportError: attempted relative import beyond top-level package.",
        [
            Run(f"{relative} | {history}",
                f"{setup}import services.{module} as rel\n{absolute}\n"
                f"print(kind(rel.{name}), kind({name}), rel.{name} is {name})")
            for module, relative, absolute, name in [
                ("rel_package", "from . import process", "from services import process",
                 "process"),
                ("rel_operations", "from .operations import process",
                 "from services.operations import process", "process"),
                ("rel_submodule", "from .process import STAGES",
                 "from services.process import STAGES", "STAGES"),
                ("rel_module", "from . import operations", "from services import operations",
                 "operations"),
            ]
            for history, setup in [("fresh", ""), ("after worker", "import consumers.worker\n")]
        ] + [
            Run("import .process",
                "try:\n    compile('import .process', '<lab>', 'exec')\n"
                "except SyntaxError as exc:\n    print('SyntaxError:', exc.msg)"),
            Run("consumers/rel_api.py: from ..services import process",
                "import consumers.rel_api"),
            Run("consumers/rel_worker.py: from ..services.process import STAGES",
                "import consumers.rel_worker"),
        ],
        all_of(
            expect("from . import process | fresh", "function function True"),
            expect("from . import process | after worker", "module module True"),
            expect("from .operations import process | fresh", "function function True"),
            expect("from .operations import process | after worker", "function function True"),
            expect("from .process import STAGES | fresh", "tuple tuple True"),
            expect("from .process import STAGES | after worker", "tuple tuple True"),
            expect("from . import operations | fresh", "module module True"),
            expect("from . import operations | after worker", "module module True"),
            expect("import .process", "SyntaxError: invalid syntax"),
            expect("consumers/rel_api.py: from ..services import process",
                   "ImportError: attempted relative import beyond top-level package",
                   exit_code=1),
            expect("consumers/rel_worker.py: from ..services.process import STAGES",
                   "ImportError: attempted relative import beyond top-level package",
                   exit_code=1),
        ),
        setup="a copy of services/ and consumers/ plus four one-line modules in services/ and "
              "two in consumers/, each holding one relative import",
        copy=("services", "consumers"),
        files={
            "services/rel_package.py": "from . import process\n",
            "services/rel_operations.py": "from .operations import process\n",
            "services/rel_submodule.py": "from .process import STAGES\n",
            "services/rel_module.py": "from . import operations\n",
            "consumers/rel_api.py": "from ..services import process\n",
            "consumers/rel_worker.py": "from ..services.process import STAGES\n",
        },
    ),
    # -- E: identity: package attribute, sys.modules, references ----------------
    Experiment(
        "H-E1",
        "The package attribute and sys.modules can disagree",
        "services: fresh, the attribute is the function and no 'services.process' entry exists; "
        "after the flip both are the same module. reports: the attribute is the function and "
        "sys.modules['reports.render'] is the module, permanently.",
        [
            Run("identities",
                "import services\n"
                "print('services fresh:', kind(services.process), "
                "'| sys.modules entry exists:', 'services.process' in sys.modules)\n"
                "import consumers.worker\n"
                "print('services after worker: attribute is sys.modules entry:', "
                "services.process is sys.modules['services.process'])\n"
                "import reports\n"
                "print('reports:', kind(reports.render), '| sys.modules entry:', "
                "kind(sys.modules['reports.render']), '| same object:', "
                "reports.render is sys.modules['reports.render'])"),
        ],
        expect("identities",
               "services fresh: function | sys.modules entry exists: False",
               "services after worker: attribute is sys.modules entry: True",
               "reports: function | sys.modules entry: module | same object: False"),
    ),
    Experiment(
        "H-E2",
        "References bound before the flip keep the function; call-time lookups do not",
        "`process` bound early still works after the worker loads; `services.process(...)` "
        "evaluated afterwards calls the module.",
        [Run("python main.py --scenario late-binding", ["main.py", "--scenario", "late-binding"])],
        expect("python main.py --scenario late-binding",
               "-> 'processed:order-42'", "services.process is now: module services.process",
               "TypeError: 'module' object is not callable", exit_code=1),
    ),
    Experiment(
        "H-E3",
        "Repeated imports keep the changed attribute; reload(services) restores the function",
        "A second import of a cached submodule never rebinds the parent. Reloading the package "
        "re-runs __init__.py and restores the function, which leaves the reverse shape behind.",
        [
            Run("sequence",
                "import importlib\nimport consumers.worker\nimport services\n"
                "print('after worker:', kind(services.process))\n"
                "import services.process\n"
                "print('after a second import services.process:', kind(services.process))\n"
                "importlib.reload(services)\n"
                "print('after importlib.reload(services):', kind(services.process))\n"
                "import services.process as m\n"
                "print('then import services.process as m:', kind(m))\n"
                "print('attribute is sys.modules entry:', "
                "services.process is sys.modules['services.process'])"),
        ],
        expect("sequence",
               "after worker: module",
               "after a second import services.process: module",
               "after importlib.reload(services): function",
               "then import services.process as m: function",
               "attribute is sys.modules entry: False"),
    ),
    Experiment(
        "H-E4",
        "Dotted-path resolvers disagree about 'reports.render'",
        "Attribute walkers return the function, import-based resolvers the module. "
        "pydoc.locate returns the function on 3.9/3.11 and the module on 3.13/3.14. On every "
        "version pydoc.locate('services.process') imports the submodule, so it is itself a "
        "trigger: a later `from services import process` binds the module.",
        [
            Run("resolvers",
                "import importlib, logging.config, operator, pkgutil, pydoc\nimport reports\n"
                "print('operator.attrgetter:', kind(operator.attrgetter('render')(reports)))\n"
                "print('importlib.import_module:', "
                "kind(importlib.import_module('reports.render')))\n"
                "print('pkgutil.resolve_name(reports.render):', "
                "kind(pkgutil.resolve_name('reports.render')))\n"
                "print('pkgutil.resolve_name(reports:render):', "
                "kind(pkgutil.resolve_name('reports:render')))\n"
                "print('pkgutil.resolve_name(reports.render.TEMPLATE):', "
                "pkgutil.resolve_name('reports.render.TEMPLATE'))\n"
                "try:\n"
                "    logging.config.BaseConfigurator({}).resolve('reports.render.TEMPLATE')\n"
                "except ValueError:\n"
                "    print('logging.config resolve(reports.render.TEMPLATE): ValueError')\n"
                "print('pydoc.locate:', kind(pydoc.locate('reports.render')))"),
            Run("pydoc.locate as a trigger",
                "import pydoc\nlocated = pydoc.locate('services.process')\n"
                "from services import process\n"
                "print('pydoc.locate(services.process) ->', kind(located), "
                "'| then from services import process ->', kind(process))"),
        ],
        all_of(
            expect("resolvers",
                   "operator.attrgetter: function", "importlib.import_module: module",
                   "pkgutil.resolve_name(reports.render): module",
                   "pkgutil.resolve_name(reports:render): function",
                   "pkgutil.resolve_name(reports.render.TEMPLATE): <h1>{}</h1>",
                   "logging.config resolve(reports.render.TEMPLATE): ValueError"),
            expect("pydoc.locate as a trigger", "pydoc.locate(services.process) -> module | "
                   "then from services import process -> module", exit_code=0),
            on_versions(
                (NEW, expect("resolvers", "pydoc.locate: module")),
                (OLD, expect("resolvers", "pydoc.locate: function")),
            ),
        ),
    ),
    Experiment(
        "H-E5",
        "The parent binding happens once per LOAD: evicting the submodule allows a second one",
        "Inside mock.patch.dict(sys.modules) the worker import flips the attribute. After the "
        "block the attribute holds a module that is no longer in sys.modules; the next import "
        "loads a NEW module object and rebinds the attribute again.",
        [
            Run("patch.dict(sys.modules) test idiom",
                "from unittest import mock\nimport services\n"
                "with mock.patch.dict(sys.modules):\n    import consumers.worker\n"
                "orphan = services.process\n"
                "print('after the block:', kind(orphan), '| in sys.modules:', "
                "'services.process' in sys.modules)\n"
                "import services.process\n"
                "print('next import -> a new module object:', services.process is not orphan)"),
        ],
        expect("patch.dict(sys.modules) test idiom",
               "after the block: module | in sys.modules: False",
               "next import -> a new module object: True"),
        setup="the lab's services package and a common test-isolation idiom",
    ),
    Experiment(
        "H-E6",
        "A function defined in __init__.py stops being picklable after the flip",
        "pickle saves a function by module and qualified name and checks that the name still "
        "resolves to the same object. After the flip jobs.process is the submodule, so pickling "
        "fails, and so does sending the early reference to a spawn-context multiprocessing "
        "pool, which ran it before the flip.",
        [
            Run("pickle before and after",
                "import pickle\nimport jobs\nfunction = jobs.process\n"
                "print('before:', pickle.loads(pickle.dumps(function)) is function)\n"
                "import jobs.process\n"
                "try:\n    pickle.dumps(function)\n    print('after: pickled')\n"
                "except pickle.PicklingError as exc:\n    print('after: PicklingError:', exc)"),
            # With -c the spawned workers never re-run this code, so no __main__ guard is
            # needed; get(timeout=60) and the step timeout keep a broken pool from hanging.
            Run("spawn pool before and after",
                "import multiprocessing, pickle\nimport jobs\nfunction = jobs.process\n"
                "with multiprocessing.get_context('spawn').Pool(1) as pool:\n"
                "    print('before:', pool.map_async(function, ['a']).get(timeout=60))\n"
                "    import jobs.process\n"
                "    try:\n"
                "        print('after:', pool.map_async(function, ['a']).get(timeout=60))\n"
                "    except pickle.PicklingError as exc:\n"
                "        print('after: PicklingError:', exc)"),
        ],
        all_of(
            expect("pickle before and after", "before: True", "after: PicklingError:",
                   "not the same object as jobs.process"),
            expect("spawn pool before and after", "before: ['job:a']", "after: PicklingError:",
                   "not the same object as jobs.process", exit_code=0),
        ),
        setup="jobs/__init__.py defines process(); jobs/process.py exists",
        files={
            "jobs/__init__.py": 'def process(item):\n    return f"job:{item}"\n',
            "jobs/process.py": "RETRIES = 3\n",
        },
    ),
    Experiment(
        "H-E7",
        "Secondary candidate: the same file executed twice (__main__ and its own name)",
        "`python app_main.py` where plugin.py does `import app_main` runs the file twice; the "
        "two module objects have separate state. (This needs a cycle, so it is not the primary.)",
        [Run("python app_main.py", ["app_main.py"])],
        expect("python app_main.py",
               "executing app_main.py as '__main__'",
               "executing app_main.py as 'app_main'",
               "__main__ REGISTRY: []",
               "app_main REGISTRY: ['plugin']",
               "same module object: False"),
        setup="app_main.py imports plugin.py, which imports app_main",
        files={
            "app_main.py": textwrap.dedent(
                """\
                import sys

                REGISTRY = []
                print(f"executing app_main.py as {__name__!r}")
                import plugin  # noqa: E402

                if __name__ == "__main__":
                    print("__main__ REGISTRY:", REGISTRY)
                    print("app_main REGISTRY:", sys.modules["app_main"].REGISTRY)
                    print("same module object:", sys.modules["__main__"] is sys.modules["app_main"])
                """
            ),
            "plugin.py": "import app_main\n\napp_main.REGISTRY.append('plugin')\n",
        },
    ),
]


# ---------------------------------------------------------------------------
# Runner
# ---------------------------------------------------------------------------

def _clean_env():
    return {key: value for key, value in os.environ.items() if not key.startswith("PYTHON")}


def _execute(run, cwd):
    flags = ["-B", "-E"] if run.user_site else ["-B", "-E", "-s"]
    if isinstance(run.source, str):
        argv = ["-c", PRELUDE + run.source]
    else:
        argv = list(run.source)
    proc = subprocess.run(
        [sys.executable] + flags + argv,
        cwd=cwd, env=_clean_env(), capture_output=True, text=True, timeout=180,
    )
    return proc.returncode, (proc.stdout + proc.stderr).rstrip("\n")


def _materialize(experiment, directory):
    for name in experiment.copy:
        source = os.path.join(ROOT, name)
        target = os.path.join(directory, name)
        if os.path.isdir(source):
            shutil.copytree(source, target, ignore=shutil.ignore_patterns("__pycache__"))
        else:
            shutil.copy2(source, target)
    for relative, content in experiment.files.items():
        path = os.path.join(directory, relative)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)


def run_experiment(experiment):
    """Run every step in a fresh interpreter; return (verdict, problems, reasons, transcript)."""
    transcript = []
    with tempfile.TemporaryDirectory(prefix="import-lab-") as temp:
        temp = os.path.realpath(temp)
        isolated = bool(experiment.files or experiment.copy)
        if isolated:
            _materialize(experiment, temp)
        cwd = temp if isolated else ROOT
        for run in experiment.runs:
            status, output = _execute(run, cwd)
            output = output.replace(temp, "<TMP>").replace(ROOT, "<LAB>")
            transcript.append((run, status, output))
    results = {run.label: (status, output) for run, status, output in transcript}
    outcome = experiment.check(results, VERSION)
    if isinstance(outcome, NotVerified):
        return "NOT VERIFIED", [], list(outcome.reasons), transcript
    return ("MISMATCH" if outcome else "CONFIRMED"), outcome, [], transcript


def _block(title, lines):
    lines = lines or ["(none)"]
    return "\n".join(f"    {title if i == 0 else '':<7}| {line}" for i, line in enumerate(lines))


def format_step(run, status, output):
    if isinstance(run.source, str):
        shown = _block("code", run.source.splitlines())
    else:
        prefix = "python -B -E " if run.user_site else "python -B -E -s "
        shown = _block("command", [prefix + " ".join(shlex.quote(arg) for arg in run.source)])
    if run.display is not None:
        output = run.display(output)
    return f"--- [{run.label}] exit={status}\n{shown}\n{_block('output', output.splitlines())}"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--list", action="store_true", help="list experiment ids and exit")
    parser.add_argument("--only", help="comma-separated experiment ids to run")
    parser.add_argument("--check", action="store_true",
                        help="exit with status 1 if any experiment contradicts its prediction")
    parser.add_argument("--summary", action="store_true",
                        help="print one line per experiment instead of the full transcript")
    args = parser.parse_args(argv)
    selected = EXPERIMENTS
    if args.only is not None:
        wanted = {item.strip() for item in args.only.split(",") if item.strip()}
        if not wanted:
            parser.error("--only needs at least one experiment id")
        unknown = wanted - {experiment.id for experiment in EXPERIMENTS}
        if unknown:
            parser.error(f"unknown experiment ids: {sorted(unknown)}")
        selected = [experiment for experiment in EXPERIMENTS if experiment.id in wanted]
    if args.list:
        for experiment in selected:
            print(f"{experiment.id:<6} {experiment.title}")
        return 0
    print(f"Interpreter: {sys.executable}")
    print(f"Version    : {' '.join(sys.version.split())}\n")
    counts = {"CONFIRMED": 0, "MISMATCH": 0, "NOT VERIFIED": 0}
    for experiment in selected:
        verdict, problems, reasons, transcript = run_experiment(experiment)
        counts[verdict] += 1
        note = f" ({'; '.join(reasons)})" if reasons else ""
        if args.summary:
            print(f"{verdict:<12} {experiment.id:<6} {experiment.title}{note}")
            for problem in problems:
                print(f"{'':<19}- {problem}")
            continue
        print(f"=== {experiment.id}: {experiment.title}")
        print(f"setup      : {experiment.setup}")
        print(f"prediction : {experiment.prediction}")
        for run, status, output in transcript:
            print(format_step(run, status, output))
        print(f"verdict    : {verdict}{note}")
        for problem in problems:
            print(f"             - {problem}")
        print()
    print(f"\n{len(selected)} experiments: " + ", ".join(f"{n} {k}" for k, n in counts.items()))
    return 1 if (args.check and counts["MISMATCH"]) else 0


if __name__ == "__main__":
    sys.exit(main())
