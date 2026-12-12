"""Lifecycle metadata for work items, shared by background workers.

This submodule has nothing to do with ``services.operations.process``. It
only happens to share its name with the function that ``services/__init__.py``
re-exports. Importing it anywhere, for the first time, makes the import system
run ``setattr(services, "process", <this module>)``.
"""

STAGES = ("received", "validated", "processed")


def stage_label(stage):
    """Return a label such as ``'2/3 validated'`` for a lifecycle stage."""
    return f"{STAGES.index(stage) + 1}/{len(STAGES)} {stage}"
