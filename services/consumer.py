"""A consumer that lives inside the ``services`` package.

It reaches the public API with a RELATIVE import. ``from . import process``
is resolved exactly like ``from services import process``: Python looks up
the attribute ``process`` on the package ``services`` when this module is
first imported, and binds whatever object it finds there.
"""

from . import process


def consume(item):
    """Process ``item`` through the package-level API."""
    return process(item)
