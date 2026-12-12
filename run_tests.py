"""Run the lab's test suite.

    python run_tests.py                  # the whole suite with this interpreter
    python run_tests.py -v               # verbose unittest output
    python run_tests.py --all-versions   # with this and every Python 3.9-3.15 on PATH

The tests start a fresh interpreter for every behavioral check, so the result
does not depend on what this process has imported. Scenarios that reproduce
the problem are expected to fail; their tests pass when they fail exactly as
documented.
"""

import argparse
import os
import shutil
import subprocess
import sys
import unittest

sys.dont_write_bytecode = True  # keep the lab free of __pycache__ directories

ROOT = os.path.dirname(os.path.realpath(__file__))
CANDIDATES = [f"python3.{minor}" for minor in range(9, 16)] + ["python3", "python"]


def run_suite(verbosity):
    suite = unittest.defaultTestLoader.discover(
        start_dir=os.path.join(ROOT, "tests"), top_level_dir=ROOT)
    result = unittest.TextTestRunner(verbosity=verbosity).run(suite)
    return 0 if result.wasSuccessful() else 1


def find_interpreters():
    """Return {(major, minor): (version string, executable)}, this interpreter first."""
    found = {}
    names = [sys.executable] + list(CANDIDATES)
    if os.path.exists("/usr/bin/python3"):
        names.append("/usr/bin/python3")
    for name in names:
        path = shutil.which(name)
        if path is None:
            continue
        try:
            out = subprocess.run(
                [path, "-I", "-c",
                 "import sys; print(sys.version_info[0], sys.version_info[1]); "
                 "print(sys.version.split()[0]); print(sys.executable)"],
                capture_output=True, text=True, timeout=30,
            ).stdout.split("\n")
            key = (int(out[0].split()[0]), int(out[0].split()[1]))
        except (OSError, ValueError, IndexError, subprocess.TimeoutExpired):
            continue
        if key >= (3, 9) and key not in found:
            found[key] = (out[1], out[2] or path)
    return found


def summarize(stderr):
    lines = [line for line in stderr.strip().splitlines() if line.strip()]
    # The last "Ran" line: a failure message can quote a child unittest run's output.
    ran = next((line for line in reversed(lines) if line.startswith("Ran ")), "Ran ? tests")
    return f"{ran.split(' in ')[0]}, {lines[-1] if lines else 'no output'}"


def run_all_versions():
    found = find_interpreters()
    width = max([len("executable")] + [len(executable) for _, executable in found.values()])
    print(f"{'Python':<8} {'executable':<{width}}  result")
    print(f"{'-' * 8} {'-' * width}  {'-' * 30}")
    failures = ran = 0
    for minor in range(9, 16):
        key = (3, minor)
        if key not in found:
            print(f"{'3.' + str(minor):<8} {'-':<{width}}  NOT RUN (interpreter not found)")
            continue
        version, executable = found[key]
        proc = subprocess.run(
            [executable, "-B", os.path.join(ROOT, "run_tests.py")],
            cwd=ROOT, capture_output=True, text=True, timeout=1800,
        )
        ran += 1
        failures += proc.returncode != 0
        print(f"{version:<8} {executable:<{width}}  {summarize(proc.stderr)}", flush=True)
    if not ran:
        sys.stdout.flush()
        print("no Python 3.9-3.15 interpreter found; nothing was run", file=sys.stderr)
        return 1
    return 1 if failures else 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="Run the import resolution lab's tests.")
    parser.add_argument("-v", "--verbose", action="store_true", help="verbose unittest output")
    parser.add_argument("--all-versions", action="store_true",
                        help="run the suite with this and every Python 3.9-3.15 on PATH; "
                             "exit 1 if any run fails or none can run")
    args = parser.parse_args(argv)
    print(f"Python {' '.join(sys.version.split())}", flush=True)
    if args.all_versions:
        return run_all_versions()
    return run_suite(2 if args.verbose else 1)


if __name__ == "__main__":
    sys.exit(main())
