"""Public API of ``lazy_services``, exported lazily with PEP 562.

``process`` is not imported when the package is imported. The module-level
``__getattr__`` below imports the submodule that defines it on first access.
The function lives in a submodule with the SAME name
(``lazy_services/process.py``), a common layout for lazily exported functions.

PEP 562 ``__getattr__`` is only a fallback: Python calls it only when normal
attribute lookup fails. Importing the submodule binds ``lazy_services.process``
to the submodule, and from then on normal lookup succeeds and returns the
module, so ``__getattr__`` is never consulted again for that name.
"""

import importlib

__all__ = ["process"]

# Public name -> relative name of the submodule that defines it.
_LAZY_EXPORTS = {"process": ".process"}

# Observation aid for the lab, not part of the pattern: every call to
# __getattr__ appends (name, type name of the returned value).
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
