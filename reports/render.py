"""Rendering helpers. Defines a function with the same name as this module."""

TEMPLATE = "<h1>{}</h1>"


def render(title):
    """Render a title with ``TEMPLATE``."""
    return TEMPLATE.format(title)
