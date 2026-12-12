"""Public API of the collision-free ``fixes.services`` package.

The same code as ``services/__init__.py``. This package differs from ``services``
in two ways: the lifecycle submodule is called ``stages`` instead of
``process``, and ``consumer.py`` (the relative-import demo) is not copied.
"""

from .operations import process

__all__ = ["process"]
