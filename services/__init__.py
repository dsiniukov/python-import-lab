"""Public API of the ``services`` package.

Callers are meant to write ``from services import process`` and get the
function defined in ``services/operations.py``.

The package ALSO contains a submodule named ``process`` (``services/process.py``).
That name collision is the subject of this lab. ``from services import process``
returns whatever object is stored under the name ``process`` in this package's
namespace at the moment the statement runs:

* in a fresh interpreter it is the function re-exported below;
* once the submodule ``services.process`` has been loaded (by ANY module, in
  ANY way) it is that submodule, because the import system binds a newly
  loaded submodule as an attribute of its parent package (Python Language
  Reference, section 5.4.2 "Submodules").
"""

from .operations import process

# __all__ only affects ``from services import *``. It does not protect the
# explicit ``from services import process`` (see RESEARCH.md, H-C3).
__all__ = ["process"]
