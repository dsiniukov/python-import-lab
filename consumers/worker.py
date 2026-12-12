"""A background worker that does not use ``services.operations.process`` at all.

It legitimately needs the lifecycle metadata stored in the ``services.process``
SUBMODULE. Importing that submodule is enough to rebind the package attribute
``services.process`` from the re-exported function to the submodule object.

There is no circular import: ``services`` never imports ``consumers``.
"""

from services.process import STAGES


def run(item):
    """Return the lifecycle trail of a work item."""
    return [f"{item}:{stage}" for stage in STAGES]
