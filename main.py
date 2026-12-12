"""Python import resolution lab: one import statement, two different objects.

``services/__init__.py`` re-exports a function named ``process``. The same
package also contains a submodule named ``process`` (``services/process.py``).
``from services import process`` returns the function or the submodule,
depending only on whether anything in the running process has already
imported the submodule. See README.md.

Run ONE scenario per command. Every command starts a fresh interpreter, so
import state never leaks from one scenario into another:

    python main.py                          # the primary reproduction (fails)
    python main.py --scenario baseline      # the same statement, working
    python main.py --list                   # every scenario
    python main.py --scenario NAME --verbose

The primary reproduction (this file, diagnostics.py, services/, consumers/)
never edits sys.path, sys.modules or the import machinery; tests check it.
The scenarios import inside functions only so that ``--scenario`` can choose
which imports run; module-level imports behave the same way (``--scenario
compare`` runs each statement at module level in its own fresh interpreter).
"""

import argparse
import os
import subprocess
import sys

import diagnostics

ROOT = os.path.dirname(os.path.abspath(__file__))
ITEM = "order-42"
VERBOSE = False


def say(text=""):
    print(text, flush=True)


def step(number, statement, note=""):
    say(f"  {number}. {statement}" + (f"    # {note}" if note else ""))


def verbose_state(label, package_name, name):
    if VERBOSE:
        diagnostics.print_package_state(label, package_name, name)


def verbose_binding(local_name, obj, package_name, attr_name):
    if VERBOSE:
        diagnostics.print_binding(local_name, obj, package_name, attr_name)


# --------------------------------------------------------------------------
# Scenarios
# --------------------------------------------------------------------------

def scenario_baseline():
    """`from services import process` in isolation binds the function."""
    step(1, "from services import process")
    from services import process
    say(f"     bound: {diagnostics.describe(process)}")
    verbose_binding("process", process, "services", "process")
    step(2, f"process({ITEM!r})")
    result = process(ITEM)
    say(f"     -> {result!r}")


def scenario_import_order():
    """PRIMARY REPRODUCTION: an unrelated module imports the submodule first."""
    step(1, "import consumers.worker", "unrelated worker; it reads services.process.STAGES")
    import consumers.worker  # noqa: F401  (imported for its side effect on services)
    verbose_state("after `import consumers.worker`", "services", "process")
    step(2, "from services import process", "the same statement as in --scenario baseline")
    from services import process
    say(f"     bound: {diagnostics.describe(process)}")
    verbose_binding("process", process, "services", "process")
    step(3, f"process({ITEM!r})", f"the caller expects 'processed:{ITEM}'")
    result = process(ITEM)
    say(f"     -> {result!r}")


def scenario_late_binding():
    """A reference bound BEFORE the submodule loads survives; the package attribute does not."""
    step(1, "import services")
    import services
    step(2, "from services import process", "bound while services.process is still the function")
    from services import process
    verbose_binding("process", process, "services", "process")
    step(3, "import consumers.worker", "loaded later, e.g. lazily by a plugin")
    import consumers.worker  # noqa: F401
    verbose_state("after `import consumers.worker`", "services", "process")
    step(4, f"process({ITEM!r})", "the early reference still holds the function")
    say(f"     -> {process(ITEM)!r}")
    step(5, f"services.process({ITEM!r})", "attribute looked up at call time")
    say(f"     services.process is now: {diagnostics.describe(services.process)}")
    result = services.process(ITEM)
    say(f"     -> {result!r}")


def scenario_discovery():
    """Plugin discovery imports every submodule, so nobody names services.process."""
    step(1, "for each submodule of services: importlib.import_module(name)", "plugin discovery")
    import importlib
    import pkgutil

    import services
    for info in pkgutil.iter_modules(services.__path__, prefix="services."):
        importlib.import_module(info.name)
        say(f"     imported {info.name}")
    verbose_state("after discovery", "services", "process")
    step(2, "from services import process")
    from services import process
    say(f"     bound: {diagnostics.describe(process)}")
    step(3, f"process({ITEM!r})")
    result = process(ITEM)
    say(f"     -> {result!r}")


def scenario_relative():
    """A relative import inside the package behaves exactly like the absolute one."""
    step(1, "import consumers.worker")
    import consumers.worker  # noqa: F401
    step(2, "from services.consumer import consume", "services/consumer.py: `from . import process`")
    from services.consumer import consume
    consumer_module = sys.modules["services.consumer"]
    say(f"     services.consumer.process bound: {diagnostics.describe(consumer_module.process)}")
    verbose_binding("process", consumer_module.process, "services", "process")
    step(3, f"consume({ITEM!r})")
    result = consume(ITEM)
    say(f"     -> {result!r}")


def scenario_reverse():
    """The reverse collision: the function wins, so `import pkg.mod as m` binds a function."""
    import importlib

    step(1, "import reports.render as render_module", "looks like a module import")
    import reports.render as render_module
    say(f"     bound: {diagnostics.describe(render_module)}")
    verbose_binding("render_module", render_module, "reports", "render")
    step(2, "importlib.import_module('reports.render')")
    say(f"     -> {diagnostics.describe(importlib.import_module('reports.render'))}")
    step(3, "render_module.TEMPLATE", "the caller expects the module constant '<h1>{}</h1>'")
    template = render_module.TEMPLATE
    say(f"     -> {template!r}")


def scenario_lazy():
    """PEP 562: the first `from lazy_services import process` already binds the module."""
    step(1, "from lazy_services import process", "fresh interpreter, nothing else imported")
    from lazy_services import process
    package = sys.modules["lazy_services"]
    say(f"     __getattr__ calls (name, returned type): {package._getattr_log}")
    say(f"     bound: {diagnostics.describe(process)}")
    verbose_binding("process", process, "lazy_services", "process")
    step(2, f"process({ITEM!r})", f"the caller expects 'lazily processed:{ITEM}'")
    result = process(ITEM)
    say(f"     -> {result!r}")


def scenario_fixed():
    """Fix on the caller side: import the function from the module that defines it."""
    step(1, "import consumers.worker", "the same order as --scenario import-order")
    import consumers.worker  # noqa: F401
    step(2, "from services.operations import process", "the defining module, not the package")
    from services.operations import process
    say(f"     bound: {diagnostics.describe(process)}")
    verbose_binding("process", process, "services", "process")
    step(3, f"process({ITEM!r})")
    result = process(ITEM)
    say(f"     -> {result!r}")


def scenario_fixed_layout():
    """Fix in the package: no public name equals a submodule name (fixes/services)."""
    import fixes.services  # audit before step 1 loads fixes.services.stages
    collisions = diagnostics.name_collisions(fixes.services)
    step(1, "import fixes.consumers.worker", "imports fixes.services.stages (was process.py)")
    import fixes.consumers.worker  # noqa: F401
    step(2, "from fixes.services import process")
    from fixes.services import process
    say(f"     bound: {diagnostics.describe(process)}")
    verbose_binding("process", process, "fixes.services", "process")
    step(3, f"process({ITEM!r})")
    say(f"     -> {process(ITEM)!r}")
    say(f"  name collisions in fixes.services: {collisions or 'none'}")


def scenario_diagnostics():
    """Inspect every step of the primary reproduction without calling the function."""
    diagnostics.print_environment()
    say()
    step(1, "import services")
    import services
    diagnostics.print_package_state("after `import services`", "services", "process")
    say(f"  name collisions in services: {diagnostics.name_collisions(services) or 'none'}")
    say()
    step(2, "import consumers.worker")
    import consumers.worker  # noqa: F401
    diagnostics.print_package_state("after `import consumers.worker`", "services", "process")
    say()
    step(3, "from services import process")
    from services import process
    diagnostics.print_binding("process", process, "services", "process")
    say()
    say("Summary")
    say(f"  `from services import process` bound {diagnostics.describe(process)}")
    say("  because importing services.process replaced the package attribute `process`.")


# --------------------------------------------------------------------------
# compare: every statement in its own fresh interpreter
# --------------------------------------------------------------------------

_PROBE_PRELUDE = (
    "import importlib, sys, types\n"
    "def kind(obj):\n"
    "    if isinstance(obj, types.ModuleType): return 'module'\n"
    "    if isinstance(obj, types.FunctionType): return 'function'\n"
    "    return type(obj).__name__\n"
)

# (statement as written, code that executes it, expression inspected afterwards)
_SERVICES_FORMS = [
    ("import services", "import services", "services.process"),
    ("import services.process", "import services.process", "services.process"),
    ("import services.process as process_module",
     "import services.process as process_module", "process_module"),
    ("from services import process", "from services import process", "process"),
    ("from services import *", "from services import *", "process"),
    ("from services.operations import process",
     "from services.operations import process", "process"),
    ("m = importlib.import_module('services.process')",
     "m = importlib.import_module('services.process')", "m"),
    ("services/consumer.py: from . import process",
     "import services.consumer", "services.consumer.process"),
]
_SERVICES_HISTORIES = [
    ("fresh interpreter", ""),
    ("after `import consumers.worker`", "import consumers.worker"),
]
_REPORTS_FORMS = [
    ("import reports.render as render_module",
     "import reports.render as render_module", "render_module"),
    ("import reports.render", "import reports.render", "reports.render"),
    ("from reports import render", "from reports import render", "render"),
    ("from reports.render import render", "from reports.render import render", "render"),
    ("from reports.render import TEMPLATE", "from reports.render import TEMPLATE", "TEMPLATE"),
    ("m = importlib.import_module('reports.render')",
     "m = importlib.import_module('reports.render')", "m"),
    ("import reports", "import reports", "sys.modules['reports.render']"),
]
_LAZY_ACCESS_TWICE = (
    "import lazy_services\nfirst = lazy_services.process\nsecond = lazy_services.process"
)
_LAZY_FORMS = [
    ("from lazy_services import process", "from lazy_services import process", "process"),
    ("import lazy_services; first = lazy_services.process", _LAZY_ACCESS_TWICE, "first"),
    ("import lazy_services; ...; second = lazy_services.process", _LAZY_ACCESS_TWICE, "second"),
]


def _measure(setup, statement, expression):
    """Run one statement in a fresh interpreter and report what the expression is."""
    code = f"{_PROBE_PRELUDE}{setup}\n{statement}\nprint(kind({expression}))\n"
    proc = subprocess.run(
        [sys.executable, "-B", "-E", "-s", "-c", code],
        cwd=ROOT, capture_output=True, text=True, timeout=60,
    )
    if proc.returncode != 0:
        lines = proc.stderr.strip().splitlines()
        return "error: " + (lines[-1] if lines else f"exit {proc.returncode}")
    return proc.stdout.strip()


def _print_table(title, header, rows):
    widths = [max(len(str(row[i])) for row in [header] + rows) for i in range(len(header))]
    say(title)
    for index, row in enumerate([header] + rows):
        say("  " + "  ".join(str(cell).ljust(width) for cell, width in zip(row, widths)).rstrip())
        if index == 0:
            say("  " + "  ".join("-" * width for width in widths))
    say()


def scenario_compare():
    """Which object each import form exposes, measured in fresh interpreters."""
    say(f"Every cell runs in a fresh interpreter: {sys.executable} -B -E -s -c ...")
    say()
    rows = []
    for label, statement, expression in _SERVICES_FORMS:
        cells = [_measure(setup, statement, expression) for _, setup in _SERVICES_HISTORIES]
        rows.append([label, expression] + cells)
    _print_table(
        "Package `services`: function re-exported in __init__.py + unrelated submodule process.py",
        ["statement", "inspected"] + [name for name, _ in _SERVICES_HISTORIES],
        rows,
    )
    rows = [[label, expression, _measure("", statement, expression)]
            for label, statement, expression in _REPORTS_FORMS]
    _print_table(
        "Package `reports`: __init__.py does `from .render import render`",
        ["statement", "inspected", "fresh interpreter"],
        rows,
    )
    rows = [[label, expression, _measure("", statement, expression)]
            for label, statement, expression in _LAZY_FORMS]
    _print_table(
        "Package `lazy_services`: PEP 562 __getattr__ imports the same-named submodule",
        ["statement", "inspected", "fresh interpreter"],
        rows,
    )


# --------------------------------------------------------------------------
# Command line
# --------------------------------------------------------------------------

# name -> (function, outcome documented in README.md)
SCENARIOS = {
    "import-order": (scenario_import_order, "fails: TypeError (primary reproduction, default)"),
    "baseline": (scenario_baseline, "works"),
    "late-binding": (scenario_late_binding, "fails: TypeError at the call-time lookup"),
    "discovery": (scenario_discovery, "fails: TypeError"),
    "relative": (scenario_relative, "fails: TypeError inside services/consumer.py"),
    "reverse": (scenario_reverse, "fails: AttributeError"),
    "lazy": (scenario_lazy, "fails: TypeError"),
    "compare": (scenario_compare, "works: prints the import-form tables"),
    "fixed": (scenario_fixed, "works"),
    "fixed-layout": (scenario_fixed_layout, "works"),
    "diagnostics": (scenario_diagnostics, "works: prints runtime state"),
}
DEFAULT_SCENARIO = "import-order"


def parse_args(argv):
    parser = argparse.ArgumentParser(
        description="Reproduce an import-order-dependent package attribute.",
    )
    parser.add_argument("--scenario", choices=list(SCENARIOS), default=DEFAULT_SCENARIO,
                        help=f"scenario to run (default: {DEFAULT_SCENARIO})")
    parser.add_argument("--verbose", "-v", action="store_true",
                        help="print runtime state (types, ids, package namespace, sys.modules)")
    parser.add_argument("--list", action="store_true", help="list the scenarios and exit")
    return parser.parse_args(argv)


def main(argv=None):
    global VERBOSE
    args = parse_args(argv)
    if args.list:
        width = max(len(name) for name in SCENARIOS)
        for name, (function, outcome) in SCENARIOS.items():
            say(f"{name:<{width}}  {function.__doc__}")
            say(f"{'':<{width}}  -> {outcome}")
        return
    VERBOSE = args.verbose
    function, outcome = SCENARIOS[args.scenario]
    say(f"Scenario {args.scenario!r}: {function.__doc__}")
    say(f"Documented outcome: {outcome}")
    if VERBOSE and args.scenario != "diagnostics":
        diagnostics.print_environment()
    function()


if __name__ == "__main__":
    main()
