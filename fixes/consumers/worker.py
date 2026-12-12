"""The worker from ``consumers/worker.py``, updated for the renamed submodule."""

from fixes.services.stages import STAGES


def run(item):
    """Return the lifecycle trail of a work item."""
    return [f"{item}:{stage}" for stage in STAGES]
