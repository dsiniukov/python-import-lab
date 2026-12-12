"""Lifecycle metadata (``services/process.py`` renamed to ``stages.py``).

Because no public name of ``fixes.services`` is called ``stages``, loading
this submodule adds a new attribute ``fixes.services.stages`` and cannot
replace anything.
"""

STAGES = ("received", "validated", "processed")


def stage_label(stage):
    """Return a label such as ``'2/3 validated'`` for a lifecycle stage."""
    return f"{STAGES.index(stage) + 1}/{len(STAGES)} {stage}"
