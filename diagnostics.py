"""Runtime introspection helpers for ``main.py``.

This module never imports a lab package. It only inspects objects that the
caller has already imported, plus ``sys.modules``, so importing or using it
cannot change the import state it observes.
"""

import pkgutil
import sys
import types

_MISSING = object()


def kind(obj):
    """Return ``'function'``, ``'module'``, or the type name of ``obj``."""
    if isinstance(obj, types.ModuleType):
        return "module"
    if isinstance(obj, types.FunctionType):
        return "function"
    return type(obj).__name__


def describe(obj):
    """Return a one-line description such as ``function services.operations.process``."""
    if obj is _MISSING:
        return "<missing>"
    if isinstance(obj, types.ModuleType):
        return f"module {obj.__name__}"
    if isinstance(obj, types.FunctionType):
        return f"function {obj.__module__}.{obj.__qualname__}"
    return f"{type(obj).__name__} {obj!r}"


def _identity(obj):
    if obj is _MISSING:
        return "not present"
    return f"id={id(obj):#x}, callable={callable(obj)}"


def print_environment():
    """Print the interpreter and entry-point facts that affect import resolution."""
    main = sys.modules["__main__"]
    print("Interpreter and entry point")
    print(f"  sys.version          : {' '.join(sys.version.split())}")
    print(f"  sys.executable       : {sys.executable}")
    print(f"  __main__.__name__    : {main.__name__!r}")
    print(f"  __main__.__package__ : {getattr(main, '__package__', None)!r}")
    print(f"  __main__.__file__    : {getattr(main, '__file__', None)!r}")
    print(f"  __main__.__spec__    : {getattr(main, '__spec__', None)!r}")
    print("  sys.path             :")
    for index, entry in enumerate(sys.path):
        print(f"    [{index}] {entry!r}")


def print_package_state(label, package_name, name):
    """Compare ``package.<name>`` with ``sys.modules['package.<name>']``."""
    qualified = f"{package_name}.{name}"
    package = sys.modules.get(package_name)
    print(f"State {label}")
    if package is None:
        print(f"  {package_name!r} is not in sys.modules")
        return
    attr = vars(package).get(name, _MISSING)
    entry = sys.modules.get(qualified, _MISSING)
    print(f"  {package_name}.__dict__[{name!r}] -> {describe(attr)} ({_identity(attr)})")
    print(f"  sys.modules[{qualified!r}] -> {describe(entry)} ({_identity(entry)})")
    if attr is not _MISSING and entry is not _MISSING:
        print(f"  package attribute is sys.modules entry: {attr is entry}")
    print(f"  names in {package_name}.__dict__ (dunder names omitted):")
    for key, value in vars(package).items():
        if not (key.startswith("__") and key.endswith("__")):
            print(f"    {key:<12} -> {describe(value)}")


def print_binding(local_name, obj, package_name, attr_name):
    """Describe the object bound to ``local_name`` and how it relates to the package."""
    qualified = f"{package_name}.{attr_name}"
    package = sys.modules.get(package_name)
    attr = vars(package).get(attr_name, _MISSING) if package is not None else _MISSING
    entry = sys.modules.get(qualified, _MISSING)
    print(f"Binding of the local name {local_name!r}")
    print(f"  type({local_name})     : {type(obj).__name__}")
    print(f"  callable({local_name}) : {callable(obj)}")
    print(f"  id({local_name})       : {id(obj):#x}")
    print(f"  {local_name} is {package_name}.{attr_name}: {obj is attr}")
    print(f"  {local_name} is sys.modules[{qualified!r}]: {obj is entry}")
    print(f"  {package_name}.__spec__: {getattr(package, '__spec__', None)!r}")
    if isinstance(obj, types.ModuleType):
        print(f"  {local_name}.__spec__: {obj.__spec__!r}")


def name_collisions(package):
    """Return submodule names that the package namespace binds to another object.

    ``pkgutil.iter_modules`` lists submodules WITHOUT importing them, so this
    check does not change the state it inspects. Run it in a fresh interpreter
    right after importing the package: once a colliding submodule has been
    loaded, the import system has already replaced the attribute and the
    collision is no longer visible in the namespace.
    """
    collisions = []
    for info in pkgutil.iter_modules(package.__path__):
        attr = vars(package).get(info.name, _MISSING)
        if attr is _MISSING:
            continue
        is_that_submodule = (
            isinstance(attr, types.ModuleType)
            and attr.__name__ == f"{package.__name__}.{info.name}"
        )
        if not is_that_submodule:
            collisions.append(info.name)
    return sorted(collisions)
