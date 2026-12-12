"""Behavioral tests for the import resolution lab.

Import state is global to an interpreter, so no test imports a lab package
in the test process itself. Every behavioral check runs in a FRESH
interpreter started with ``-B -E -s`` (no bytecode files, no PYTHON*
variables, no user site-packages) in the lab directory, the same way the
README tells a reader to run the lab. Source checks only parse files with
``ast``.

The scenarios that reproduce the problem are EXPECTED to fail. Their tests
pass when the scenario fails exactly as documented: exit status 1 and the
documented exception as the last line of stderr.

Run:  python run_tests.py      (or: python -m unittest discover -s tests -t .)
"""

import ast
import os
import re
import subprocess
import sys
import textwrap
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))

PRELUDE = textwrap.dedent(
    """\
    import importlib, sys, types
    def kind(obj):
        if isinstance(obj, types.ModuleType):
            return "module"
        if isinstance(obj, types.FunctionType):
            return "function"
        return type(obj).__name__
    """
)

NOT_CALLABLE = "TypeError: 'module' object is not callable"
NO_TEMPLATE = "AttributeError: 'function' object has no attribute 'TEMPLATE'"


def python(*args, timeout=120):
    """Run the current interpreter in isolated mode in the lab directory."""
    env = {key: value for key, value in os.environ.items() if not key.startswith("PYTHON")}
    return subprocess.run(
        [sys.executable, "-B", "-E", "-s"] + list(args),
        cwd=ROOT, env=env, capture_output=True, text=True, timeout=timeout,
    )


def probe(code):
    """Run ``code`` in a fresh interpreter and return its stdout lines."""
    proc = python("-c", PRELUDE + textwrap.dedent(code))
    if proc.returncode != 0:
        raise AssertionError(f"probe failed (exit {proc.returncode}):\n{proc.stderr}")
    return proc.stdout.splitlines()


def last_line(text):
    lines = text.strip().splitlines()
    return lines[-1] if lines else ""


# ---------------------------------------------------------------------------
# main.py scenarios
# ---------------------------------------------------------------------------

# scenario -> (exit status, last line of stderr or None, fragments expected on stdout)
SCENARIOS = {
    "import-order": (1, NOT_CALLABLE, ["bound: module services.process"]),
    "baseline": (0, None, ["bound: function services.operations.process",
                           "-> 'processed:order-42'"]),
    "late-binding": (1, NOT_CALLABLE, ["-> 'processed:order-42'",
                                       "services.process is now: module services.process"]),
    "discovery": (1, NOT_CALLABLE, ["imported services.process",
                                    "bound: module services.process"]),
    "relative": (1, NOT_CALLABLE, ["services.consumer.process bound: module services.process"]),
    "reverse": (1, NO_TEMPLATE, ["bound: function reports.render.render",
                                 "-> module reports.render"]),
    "lazy": (1, NOT_CALLABLE, ["__getattr__ calls (name, returned type): [('process', 'function')]",
                               "bound: module lazy_services.process"]),
    "compare": (0, None, ["Every cell runs in a fresh interpreter"]),
    "fixed": (0, None, ["bound: function services.operations.process",
                        "-> 'processed:order-42'"]),
    "fixed-layout": (0, None, ["bound: function fixes.services.operations.process",
                               "-> 'processed:order-42'",
                               "name collisions in fixes.services: none"]),
    "diagnostics": (0, None, ["name collisions in services: ['process']",
                              "package attribute is sys.modules entry: True",
                              "`from services import process` bound module services.process"]),
}


class ScenarioTests(unittest.TestCase):
    """Every scenario ends exactly as documented, including the expected failures."""

    def test_every_scenario_is_covered(self):
        proc = python("main.py", "--list")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        listed = [line.split()[0] for line in proc.stdout.splitlines()
                  if line and not line.startswith(" ")]
        self.assertEqual(sorted(listed), sorted(SCENARIOS))

    def test_scenarios(self):
        for name, (status, error, fragments) in SCENARIOS.items():
            with self.subTest(scenario=name):
                proc = python("main.py", "--scenario", name)
                self.assertEqual(proc.returncode, status, proc.stdout + proc.stderr)
                if error is None:
                    self.assertEqual(proc.stderr, "")
                else:
                    self.assertEqual(last_line(proc.stderr), error)
                for fragment in fragments:
                    self.assertIn(fragment, proc.stdout)

    def test_default_scenario_is_the_primary_reproduction(self):
        proc = python("main.py")
        self.assertEqual(proc.returncode, 1)
        self.assertIn("Scenario 'import-order'", proc.stdout)
        self.assertEqual(last_line(proc.stderr), NOT_CALLABLE)
        # The traceback points at the call, not at an import statement.
        self.assertIn("result = process(ITEM)", proc.stderr)
        self.assertNotIn("ImportError", proc.stderr)

    def test_failing_and_working_runs_execute_the_same_statement(self):
        failing = python("main.py", "--scenario", "import-order").stdout
        working = python("main.py", "--scenario", "baseline").stdout
        statement = "from services import process"
        self.assertIn(statement, failing)
        self.assertIn(statement, working)
        # The printed label proves nothing about the code: check what binds `process`.
        with open(os.path.join(ROOT, "main.py"), encoding="utf-8") as handle:
            tree = ast.parse(handle.read())
        functions = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
        for name in ("scenario_baseline", "scenario_import_order"):
            binders = [ast.unparse(n) for n in ast.walk(functions[name])
                       if (isinstance(n, (ast.Import, ast.ImportFrom))
                           and any((a.asname or a.name) == "process" for a in n.names))
                       or (isinstance(n, ast.Name) and n.id == "process"
                           and isinstance(n.ctx, ast.Store))]
            self.assertEqual(binders, [statement], name)

    def test_relative_import_fails_inside_the_package_module(self):
        proc = python("main.py", "--scenario", "relative")
        self.assertIn(os.path.join("services", "consumer.py"), proc.stderr)
        self.assertIn("return process(item)", proc.stderr)

    def test_verbose_prints_environment_identity_and_namespace(self):
        proc = python("main.py", "--verbose")
        self.assertEqual(proc.returncode, 1)
        out = proc.stdout
        for fragment in [
            "sys.version          : " + " ".join(sys.version.split()),
            "__main__.__name__    : '__main__'",
            "__main__.__package__ : None",
            "__main__.__spec__    : None",
            f"    [0] {ROOT!r}",
            "services.__dict__['process'] -> module services.process",
            "package attribute is sys.modules entry: True",
            "type(process)     : module",
            "callable(process) : False",
            "process is sys.modules['services.process']: True",
            "process.__spec__: ModuleSpec(name='services.process'",
        ]:
            self.assertIn(fragment, out)

    def test_unknown_scenario_is_rejected(self):
        proc = python("main.py", "--scenario", "no-such-scenario")
        self.assertEqual(proc.returncode, 2)
        self.assertIn("invalid choice", proc.stderr)


# ---------------------------------------------------------------------------
# Import forms
# ---------------------------------------------------------------------------

# statement -> (setup-independent code, inspected expression, fresh, after worker)
SERVICES_FORMS = [
    ("import services", "services.process", "function", "module"),
    ("import services.process", "services.process", "module", "module"),
    ("import services.process as process_module", "process_module", "module", "module"),
    ("from services import process", "process", "function", "module"),
    ("from services import *", "process", "function", "module"),
    ("from services.operations import process", "process", "function", "function"),
    ("m = importlib.import_module('services.process')", "m", "module", "module"),
    ("import services.consumer", "services.consumer.process", "function", "module"),
]

REPORTS_FORMS = [
    ("import reports.render as render_module", "render_module", "function"),
    ("import reports.render", "reports.render", "function"),
    ("from reports import render", "render", "function"),
    ("from reports.render import render", "render", "function"),
    ("from reports.render import TEMPLATE", "TEMPLATE", "str"),
    ("m = importlib.import_module('reports.render')", "m", "module"),
    ("import reports", "sys.modules['reports.render']", "module"),
]


class ImportFormTests(unittest.TestCase):
    """Which object each statement binds, measured one statement per interpreter."""

    def test_services_forms_in_both_histories(self):
        for statement, expression, fresh, after_worker in SERVICES_FORMS:
            for history, setup, expected in [
                ("fresh interpreter", "", fresh),
                ("after import consumers.worker", "import consumers.worker\n", after_worker),
            ]:
                with self.subTest(statement=statement, history=history):
                    lines = probe(f"{setup}{statement}\nprint(kind({expression}))")
                    self.assertEqual(lines, [expected])

    def test_reports_forms(self):
        for statement, expression, expected in REPORTS_FORMS:
            with self.subTest(statement=statement):
                self.assertEqual(probe(f"{statement}\nprint(kind({expression}))"), [expected])

    def test_relative_and_absolute_bind_the_same_object(self):
        for setup in ("", "import consumers.worker\n"):
            with self.subTest(setup=setup or "fresh interpreter"):
                lines = probe(f"""\
                    {setup.strip()}
                    import services.consumer
                    from services import process
                    print(services.consumer.process is process)
                """)
                self.assertEqual(lines, ["True"])

    def test_relative_and_absolute_compile_to_the_same_lookup(self):
        lines = probe("""\
            import dis
            for source in ("from services import process", "from . import process",
                           "import reports.render as render_module"):
                ops = [(i.opname, i.argval) for i in dis.get_instructions(compile(source, "<t>", "exec"))
                       if i.opname.startswith("IMPORT")]
                print(ops)
        """)
        self.assertEqual(lines, [
            "[('IMPORT_NAME', 'services'), ('IMPORT_FROM', 'process')]",
            "[('IMPORT_NAME', ''), ('IMPORT_FROM', 'process')]",
            "[('IMPORT_NAME', 'reports.render'), ('IMPORT_FROM', 'render')]",
        ])

    def test_compare_scenario_prints_the_same_matrix(self):
        proc = python("main.py", "--scenario", "compare", timeout=300)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        parsed = []
        for line in proc.stdout.splitlines():
            cells = re.split(r"\s{2,}", line.strip())
            if len(cells) >= 3 and cells[0] != "statement" and not cells[0].startswith("-"):
                parsed.append((cells[0], cells[1:]))
        rows = dict(parsed)
        # Every row of the three tables: statement -> [inspected, cell, ...].
        label = {"import services.consumer": "services/consumer.py: from . import process"}
        expected = {label.get(s, s): [e, fresh, after] for s, e, fresh, after in SERVICES_FORMS}
        expected.update({s: [e, kind] for s, e, kind in REPORTS_FORMS})
        expected.update({
            "from lazy_services import process": ["process", "module"],
            "import lazy_services; first = lazy_services.process": ["first", "function"],
            "import lazy_services; ...; second = lazy_services.process": ["second", "module"],
        })
        self.assertEqual(len(expected), 18)
        # The list, not the dict, so that a row printed twice fails as well.
        self.assertEqual(sorted(statement for statement, _ in parsed), sorted(expected))
        for statement, cells in expected.items():
            self.assertEqual(rows[statement], cells, statement)


# ---------------------------------------------------------------------------
# Namespace and identity
# ---------------------------------------------------------------------------

class NamespaceIdentityTests(unittest.TestCase):

    def test_attribute_changes_and_namespace_keeps_its_keys(self):
        lines = probe("""\
            import services
            import services.operations as operations
            before = dict(vars(services))
            print(services.process is operations.process, 'services.process' in sys.modules)
            import consumers.worker
            after = dict(vars(services))
            print(services.process is sys.modules['services.process'])
            print(sorted(k for k in after if before.get(k, None) is not after[k]))
            print(sorted(set(after) - set(before)), sorted(set(before) - set(after)))
        """)
        self.assertEqual(lines, ["True False", "True", "['process']", "[] []"])

    def test_identity_of_function_and_module(self):
        lines = probe("""\
            from services import process as early
            import services.operations
            print(callable(early), early is services.operations.process, id(early) == id(services.operations.process))
            import consumers.worker
            from services import process as late
            print(callable(late), late is sys.modules['services.process'], late is early)
        """)
        self.assertEqual(lines, ["True True True", "False True False"])

    def test_earlier_references_survive_and_call_time_lookups_change(self):
        lines = probe("""\
            import services
            from services import process
            import consumers.worker
            print(process('a'))
            try:
                services.process('a')
            except TypeError as exc:
                print('TypeError:', exc)
        """)
        self.assertEqual(lines, ["processed:a", "TypeError: 'module' object is not callable"])

    def test_repeated_imports_never_restore_the_function(self):
        lines = probe("""\
            import consumers.worker
            for _ in range(3):
                import services.process
                from services import process
                print(kind(process))
        """)
        self.assertEqual(lines, ["module"] * 3)

    def test_reload_restores_the_function_and_splits_the_identities(self):
        lines = probe("""\
            import consumers.worker, services
            importlib.reload(services)
            print(kind(services.process), kind(sys.modules['services.process']))
            import services.process as m
            print(kind(m))
        """)
        self.assertEqual(lines, ["function module", "function"])

    def test_reverse_collision_attribute_and_sys_modules_disagree(self):
        lines = probe("""\
            import reports
            print(kind(reports.render), kind(sys.modules['reports.render']),
                  reports.render is sys.modules['reports.render'])
        """)
        self.assertEqual(lines, ["function module False"])

    def test_function_inside_package_init_is_unaffected_by_unrelated_imports(self):
        # Importing the package, consumers (the package) or services.operations
        # never loads services.process, so the function stays in place.
        lines = probe("""\
            import consumers, services, services.operations, services.consumer
            print(kind(services.process), 'services.process' in sys.modules)
        """)
        self.assertEqual(lines, ["function False"])


# ---------------------------------------------------------------------------
# PEP 562 lazy exports
# ---------------------------------------------------------------------------

class LazyExportTests(unittest.TestCase):

    def test_first_from_import_binds_the_module(self):
        lines = probe("""\
            from lazy_services import process
            print(kind(process), sys.modules['lazy_services']._getattr_log)
        """)
        self.assertEqual(lines, ["module [('process', 'function')]"])

    def test_attribute_access_returns_function_then_module(self):
        lines = probe("""\
            import lazy_services
            print(kind(lazy_services.process), kind(lazy_services.process))
        """)
        self.assertEqual(lines, ["function module"])


# ---------------------------------------------------------------------------
# Fixes and the collision audit
# ---------------------------------------------------------------------------

class FixTests(unittest.TestCase):

    def test_defining_module_import_works_in_every_order(self):
        for setup in ("", "import consumers.worker\n", "import importlib, pkgutil, services\n"
                      "[importlib.import_module(m.name) for m in "
                      "pkgutil.iter_modules(services.__path__, 'services.')]\n"):
            with self.subTest(setup=setup.splitlines()[0] if setup else "fresh interpreter"):
                lines = probe(f"{setup}from services.operations import process\nprint(process('a'))")
                self.assertEqual(lines, ["processed:a"])

    def test_renamed_submodule_layout_works_in_every_order(self):
        for setup in ("", "import fixes.consumers.worker\n", "import fixes.services.stages\n"):
            with self.subTest(setup=setup.strip() or "fresh interpreter"):
                lines = probe(f"""\
                    {setup.strip()}
                    from fixes.services import process
                    import fixes.services
                    print(process('a'), fixes.services.process is process)
                """)
                self.assertEqual(lines, ["processed:a True"])

    def test_renamed_layout_keeps_the_worker_working(self):
        self.assertEqual(
            probe("import fixes.consumers.worker as w\nprint(w.run('a'))"),
            ["['a:received', 'a:validated', 'a:processed']"],
        )

    def test_collision_audit(self):
        lines = probe("""\
            import diagnostics
            import services, reports, lazy_services, fixes.services
            for package in (services, reports, lazy_services, fixes.services):
                print(package.__name__, diagnostics.name_collisions(package))
        """)
        self.assertEqual(lines, [
            "services ['process']",
            "reports ['render']",
            # A lazy export is not in the namespace yet, so the audit cannot see it.
            "lazy_services []",
            "fixes.services []",
        ])

    def test_collision_audit_needs_a_fresh_interpreter(self):
        # After the flip the attribute IS the submodule, so the collision is invisible.
        lines = probe("""\
            import diagnostics, services, consumers.worker
            print(diagnostics.name_collisions(services))
        """)
        self.assertEqual(lines, ["[]"])


# ---------------------------------------------------------------------------
# Realistic triggers: test collection
# ---------------------------------------------------------------------------

class TestCollectionTests(unittest.TestCase):

    def test_api_check_passes_alone(self):
        proc = python("-m", "unittest", "suite_demo.check_api")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(last_line(proc.stderr), "OK")

    def test_api_check_fails_when_the_worker_check_is_collected(self):
        for order in (["suite_demo.check_api", "suite_demo.check_worker"],
                      ["suite_demo.check_worker", "suite_demo.check_api"]):
            with self.subTest(order=order):
                proc = python("-m", "unittest", *order)
                self.assertEqual(proc.returncode, 1)
                self.assertIn(NOT_CALLABLE, proc.stderr)
                self.assertEqual(last_line(proc.stderr), "FAILED (errors=1)")


# ---------------------------------------------------------------------------
# The lab itself
# ---------------------------------------------------------------------------

PRIMARY_SOURCES = [
    "main.py", "diagnostics.py",
    "services/__init__.py", "services/operations.py", "services/process.py",
    "services/consumer.py", "consumers/__init__.py", "consumers/worker.py",
]

IMPORT_STATE = ("sys.path", "sys.modules", "sys.meta_path", "sys.path_hooks",
                 "sys.path_importer_cache")
PROTECTED = IMPORT_STATE + ("builtins.", "__builtins__")
READ_ONLY_METHODS = {"get", "copy", "index", "count", "keys", "items", "values"}
# Calls that only read the import state passed to them.
READ_ONLY_CALLS = {"enumerate", "len", "list", "sorted", "reversed", "iter", "dict", "set",
                   "tuple", "repr", "str", "print"}
FORBIDDEN_CALLS = {"setattr", "delattr", "importlib.reload", "sys.addaudithook"}
NAMESPACE_WRITERS = {"update", "setdefault", "pop", "popitem", "clear", "__setitem__",
                     "__delitem__"}
CANONICAL_ONLY = {"sys", "importlib", "builtins"}
MOCK_MODULES = {"mock", "unittest.mock"}
MODULE_LOOKUPS = {"sys.modules.get", "importlib.import_module", "__import__"}


def _flat(targets):
    for target in targets:
        if isinstance(target, (ast.Tuple, ast.List)):
            yield from _flat(target.elts)
        elif isinstance(target, ast.Starred):
            yield from _flat([target.value])
        else:
            yield target


def _written(node):
    """The targets that an assignment or ``del`` statement writes to."""
    if isinstance(node, (ast.Assign, ast.Delete)):
        return list(_flat(node.targets))
    if isinstance(node, (ast.AugAssign, ast.AnnAssign)):
        return list(_flat([node.target]))
    return []


def _root(node):
    """The name at the root of ``a.b[c].d`` or ``f(x).y``."""
    while isinstance(node, (ast.Attribute, ast.Subscript, ast.Call)):
        node = node.func if isinstance(node, ast.Call) else node.value
    return node.id if isinstance(node, ast.Name) else None


def _reaches_import_state(node):
    """True for ``sys``, ``sys.path``, ``sys.modules.pop``, ``setattr`` and the like."""
    text = ast.unparse(node)
    return isinstance(node, (ast.Name, ast.Attribute)) and (
        text in (CANONICAL_ONLY | FORBIDDEN_CALLS)
        or any(text == name or text.startswith(name + ".") for name in IMPORT_STATE))


def _is_module_lookup(node):
    """True for ``sys.modules[...]``, ``sys.modules.get(...)`` and ``import_module(...)``."""
    if isinstance(node, ast.Subscript):
        return ast.unparse(node.value) == "sys.modules"
    return isinstance(node, ast.Call) and ast.unparse(node.func) in MODULE_LOOKUPS


def _is_namespace(node):
    """True for ``vars(...)``, ``globals()`` and ``X.__dict__``."""
    if isinstance(node, ast.Call):
        return ast.unparse(node.func) in ("vars", "globals")
    return isinstance(node, ast.Attribute) and node.attr == "__dict__"


def _is_str_join(func):
    """True for ``"...".join``."""
    return (isinstance(func, ast.Attribute) and func.attr == "join"
            and isinstance(func.value, ast.Constant) and isinstance(func.value.value, str))


def _only_read(node, parents):
    """True if the import state ``node`` (``sys.path`` etc.) is only read where it is used."""
    parent = parents.get(node)
    if isinstance(parent, ast.Attribute):  # a method: read-only, or called (checked as a call)
        call = parents.get(parent)
        return parent.attr in READ_ONLY_METHODS or (isinstance(call, ast.Call)
                                                     and call.func is parent)
    if isinstance(parent, ast.Starred):  # print(*sys.path)
        node, parent = parent, parents.get(parent)
    while isinstance(parent, ast.BoolOp):  # read only if the whole and/or is a truth test
        node, parent = parent, parents.get(parent)
    return (isinstance(parent, (ast.Compare, ast.FormattedValue))  # `in`, ``==``, f"{sys.path}"
            or (isinstance(parent, ast.UnaryOp) and isinstance(parent.op, ast.Not))
            or (isinstance(parent, (ast.If, ast.While, ast.IfExp, ast.Assert))
                and parent.test is node)
            or (isinstance(parent, ast.Subscript) and parent.value is node)  # an item
            or (isinstance(parent, (ast.For, ast.comprehension)) and parent.iter is node)
            or (isinstance(parent, ast.Call) and node in parent.args
                and (ast.unparse(parent.func) in READ_ONLY_CALLS or _is_str_join(parent.func))))


def import_system_writes(source):
    """Return code (not comments or docstrings) that changes import machinery state.

    Indirect spellings are rejected, not followed: ``from sys import path``,
    ``import sys as s``, ``os.sys``, aliases such as ``p = sys.path`` or
    ``ns = vars(module)``, and any use of ``sys.path``, ``sys.modules`` and
    the like that hands them on instead of reading them, such as
    ``f(sys.modules)`` or ``map(sys.path.append, ...)``. Reading means an item
    lookup, a read-only method, a comparison, ``not``, a truth test,
    iteration, an f-string field, or an argument of ``str.join`` or of a call
    in ``READ_ONLY_CALLS``. ``unittest.mock`` is rejected outright. The
    canonical spellings that remain are checked: calls that change
    ``sys.path`` or other import state; ``setattr``, ``delattr``,
    ``__setattr__``, ``__delattr__``, ``importlib.reload`` and audit hooks;
    writes through ``vars()``, ``globals()`` or ``__dict__``; and stores into
    import state, ``builtins``, or attributes and items of modules (names
    bound by an import, a ``sys.modules`` lookup or ``importlib.import_module``).

    This catches the usual spellings, not every possible one: a static scan
    cannot follow dynamic spellings such as ``getattr(sys, "path")`` or
    ``exec``. test_scenarios_leave_the_import_system_unchanged checks the
    state at run time instead.
    """
    tree = ast.parse(source)
    parents = {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
    modules = {"vars", "globals"}
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update((alias.asname or alias.name).split(".")[0] for alias in node.names)
            if any((alias.asname and alias.name.split(".")[0] in CANONICAL_ONLY)
                   or alias.name in MOCK_MODULES for alias in node.names):
                found.append(ast.unparse(node))
        elif isinstance(node, ast.ImportFrom):
            modules.update(alias.asname or alias.name for alias in node.names)
            if node.module in CANONICAL_ONLY | MOCK_MODULES or (
                    node.module == "unittest" and any(a.name == "mock" for a in node.names)):
                found.append(ast.unparse(node))
        elif isinstance(node, (ast.Assign, ast.AnnAssign)) and node.value is not None:
            if _reaches_import_state(node.value) or _is_namespace(node.value):
                found.append(ast.unparse(node))
            if _is_module_lookup(node.value):
                modules.update(t.id for t in _written(node) if isinstance(t, ast.Name))
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            func = ast.unparse(node.func)
            owner, _, method = func.rpartition(".")
            if (func in FORBIDDEN_CALLS
                    or (owner in IMPORT_STATE and method not in READ_ONLY_METHODS)
                    or method in ("__setattr__", "__delattr__")
                    or (isinstance(node.func, ast.Attribute) and method in NAMESPACE_WRITERS
                        and _is_namespace(node.func.value))):
                found.append(ast.unparse(node))
        elif isinstance(node, ast.Attribute):
            if node.attr in ("mock", "sys"):  # unittest.mock, os.sys
                found.append(ast.unparse(node))
            elif ast.unparse(node) in IMPORT_STATE and not _only_read(node, parents):
                found.append(ast.unparse(parents[node]))
        for target in _written(node):
            if (not isinstance(target, ast.Name) and _root(target) in modules) \
                    or (isinstance(target, ast.Subscript) and _is_namespace(target.value)) \
                    or ast.unparse(target).startswith(PROTECTED):
                found.append(ast.unparse(node))
    return sorted(set(found))


class LabIntegrityTests(unittest.TestCase):

    def test_primary_reproduction_does_not_touch_the_import_system(self):
        for relative in PRIMARY_SOURCES:
            with self.subTest(file=relative):
                with open(os.path.join(ROOT, relative), encoding="utf-8") as handle:
                    self.assertEqual(import_system_writes(handle.read()), [])

    def test_import_system_scanner_detects_writes(self):
        sample = "import sys\nsys.path.insert(0, 'x')\nsys.modules['a'] = None\nsetattr(m, 'a', 1)\n"
        self.assertEqual(len(import_system_writes(sample)), 3)
        for sample in [
            "from sys import path\npath.insert(0, 'x')",
            "import sys as s\ns.modules['services.process'] = None",
            "import sys\nsys.meta_path.extend([object()])",
            "import sys\nsys.meta_path.pop(0)",
            "import sys\nsys.path_importer_cache.clear()",
            "import sys\nsys.modules.__setitem__('x', None)",
            "import sys\nsys.path[:] = []",
            "import services, sys\nservices.process = sys.modules['services.process']",
            "import services\nvars(services)['process'] = 1",
            "from importlib import reload\nimport services\nreload(services)",
            "import sys\npath = sys.path\npath.insert(0, 'x')",
            "import sys\npackage = sys.modules['services']\npackage.process = 1",
            "import sys\npath, modules = sys.path, sys.modules\npath.insert(0, 'x')",
            "import services\nvars(services).update(process=1)",
            "import services\nservices.__dict__.update(process=1)",
            "import services\nservices.__setattr__('process', 1)",
            "from unittest import mock\nimport sys\nmock.patch.dict(sys.modules, {'x': 1}).start()",
            "import services, unittest\nunittest.mock.patch.object(services, 'process', 1)",
            "import os\nsys = os.sys\nsys.modules['services.process'] = None",
            "def configure(sys):\n    sys.path[:] = []",
            "import sys\nlist(map(sys.path.append, ['/x']))",
            "import sys, functools\nfunctools.partial(sys.path.insert, 0)('/x')",
            "def restore(package, name, value):\n    package.__dict__[name] = value",
            "import sys\nnamespace = vars(sys.modules['services'])\nnamespace['process'] = 1",
            "import os\nos.sys.path.insert(0, '/x')",
            "from unittest import mock\nimport services\nmock.patch.object(services, 'process', 1)",
            "from unittest.mock import patch\nimport services\npatch.object(services, 'process', 1)",
            "import sys\npath = sys.path or []\npath.append('/x')",
        ]:
            with self.subTest(sample=sample):
                self.assertTrue(import_system_writes(sample))
        for sample in [  # reading import state is allowed
            "import sys\nentry = sys.modules['services']",
            "import sys\nloaded = 'services.process' in sys.modules",
            "import sys\nfor index, entry in enumerate(sys.path):\n    print(index, entry)",
            "import sys\nnames = sorted(name for name in sys.modules if name.startswith('s'))",
            "import sys\nmodule = sys.modules.get('services')",
            "import sys\nprint(f'{sys.path!r}', *sys.path, '\\n'.join(sys.path))",
            "import sys\nempty = not sys.path_hooks\nfor entry in reversed(sys.path):\n    pass",
            "import services\nvalue = vars(services).get('process')",
            "import sys\nif sys.path and 'services' in sys.modules:\n    pass",
        ]:
            with self.subTest(sample=sample):
                self.assertEqual(import_system_writes(sample), [])

    def test_scenarios_leave_the_import_system_unchanged(self):
        # The scan above cannot follow dynamic spellings, so also compare the
        # import machinery before ``import main`` with its state after a scenario.
        for name, (_, last_line_of_stderr, _) in SCENARIOS.items():
            expected = last_line_of_stderr.split(":")[0] if last_line_of_stderr else "nothing"
            with self.subTest(scenario=name):
                lines = probe(f"""\
                    import builtins, contextlib, io, os
                    def machinery():
                        return (list(sys.path), list(sys.meta_path), list(sys.path_hooks),
                                builtins.__import__)
                    def in_lab(key, module):
                        top = os.path.join(os.getcwd(), key.split(".")[0])
                        return (os.path.exists(top) or os.path.exists(top + ".py")
                                or (getattr(module, "__file__", None) or "").startswith(os.getcwd()))
                    before, modules = machinery(), dict(sys.modules)
                    import main
                    raised = "nothing"
                    with contextlib.redirect_stdout(io.StringIO()), \\
                            contextlib.redirect_stderr(io.StringIO()):
                        try:
                            main.main(["--scenario", {name!r}])
                        except Exception as error:
                            raised = type(error).__name__
                    print(raised)
                    # New entries of the lab must be modules imported under their own names
                    # (the stdlib registers a few aliases itself, e.g. importlib._bootstrap).
                    print(machinery() == before,
                          all(sys.modules.get(key) is value for key, value in modules.items()),
                          all(getattr(getattr(value, "__spec__", None), "name", None) == key
                              for key, value in sys.modules.items()
                              if key not in modules and in_lab(key, value)))
                """)
                self.assertEqual(lines, [expected, "True True True"])

    def test_there_is_no_import_cycle(self):
        # services never imports consumers; consumers/worker.py imports services.
        for relative in ("services/__init__.py", "services/operations.py",
                         "services/process.py", "services/consumer.py"):
            with self.subTest(file=relative):
                with open(os.path.join(ROOT, relative), encoding="utf-8") as handle:
                    tree = ast.parse(handle.read())
                imported = [ast.unparse(node) for node in ast.walk(tree)
                            if isinstance(node, (ast.Import, ast.ImportFrom))]
                self.assertFalse([line for line in imported if "consumers" in line], imported)

    def test_experiment_harness_confirms_every_prediction(self):
        proc = python("experiments/run_experiments.py", "--check", "--summary", timeout=600)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn(" 0 MISMATCH", proc.stdout)
        self.assertNotIn("\nMISMATCH", proc.stdout)


if __name__ == "__main__":
    unittest.main()
