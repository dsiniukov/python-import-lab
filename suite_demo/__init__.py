"""A two-file test suite showing "passes alone, fails in the full run".

The files are named ``check_*.py`` (not ``test_*.py``) so that the lab's own
test discovery never collects them. Run them explicitly:

    python -m unittest suite_demo.check_api
    python -m unittest suite_demo.check_api suite_demo.check_worker
"""
