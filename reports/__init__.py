"""Public API of the ``reports`` package: the REVERSE name collision.

``from .render import render`` first imports the submodule ``reports.render``
(the import system binds it as the attribute ``reports.render``) and then
immediately rebinds that same name to the FUNCTION ``render``.

From then on, as long as ``reports.render`` stays in ``sys.modules``:

* the package attribute ``reports.render`` is the function;
* ``sys.modules["reports.render"]`` is the module.

The import system writes the parent attribute only when it LOADS a submodule
(normally once per process), so no later import statement restores the module.
"""

from .render import render

__all__ = ["render"]
