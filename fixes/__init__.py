"""Collision-free variants of the lab packages.

``fixes.services`` is ``services`` with the submodule ``process.py`` renamed
to ``stages.py``, so no public name of the package equals the name of one of
its submodules. ``consumer.py`` (the relative-import demo) is not copied.
Compare the two directories.
"""
