"""Business operations of the ``services`` package.

This module defines the function that the application wants to call.
"""


def process(item):
    """Return the processed form of a work item."""
    return f"processed:{item}"
