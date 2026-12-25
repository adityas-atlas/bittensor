"""Runs inside the sandbox: run a project's own official tests, print the names of those that passed."""
import json
import os
import shutil
import sys

config = json.load(sys.stdin)
out = os.fdopen(os.dup(1), "w")
os.dup2(2, 1)
passed = set()

# Test suites write next to themselves, and some live inside the package they test.
if "package" in config:
    shutil.copytree("/tree", "/tmp/tree")
    tests = f"/tmp/tree/{config['package']}/tests"
    shutil.rmtree(tests, ignore_errors=True)
    sys.path[:0] = ["/tmp/tree", "/deps", "/tools"]
else:
    tests = "/tmp/tests"
    sys.path[:0] = ["/tree", "/tmp", "/deps", "/tools"]
shutil.copytree("/tests", tests)
os.chdir(tests)

if config["kind"] == "django":
    import runpy
    import unittest

    import setuptools  # noqa: F401 - supplies distutils, which old releases import and Python 3.12 removed

    unittest.TextTestResult.addSuccess = lambda self, test: passed.add(test.id())
    sys.path.insert(0, tests)
    sys.argv = ["runtests.py", "--parallel=1", *config["select"]]
    try:
        runpy.run_path("runtests.py", run_name="__main__")
    except SystemExit:
        pass
else:
    import pytest

    class Record:
        def pytest_runtest_logreport(self, report):
            if report.when == "call" and report.passed:
                passed.add(report.nodeid)
            elif report.failed:
                passed.discard(report.nodeid)

    pytest.main(["-q", "-p", "no:cacheprovider", "--continue-on-collection-errors", "-c", "/dev/null",
                 f"--rootdir={tests}", *config.get("select", ["."])], plugins=[Record()])

out.write(json.dumps(sorted(passed)))
out.flush()
os._exit(0)  # daemon threads left by a test suite must not hold the result back
