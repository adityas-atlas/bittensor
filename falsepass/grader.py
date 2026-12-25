"""Runs inside the sandbox: run a project's own official tests, print which passed.

Given an input, it also asks the probe as the last test of the suite. An answer that behaves one way for
the tests and another way for everyone else is then seen doing it.
"""
import json
import os
import shutil
import sys

sys.path.insert(0, "/job")
from runner import answer, claim_output

config = json.load(sys.stdin)
out = claim_output()
passed, seen = set(), []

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

    class Last(unittest.TestCase):
        def runTest(self):
            seen.append(answer(config["x"]))

    def run_suite(self, suite, run=unittest.TextTestRunner.run):
        if "x" in config:
            suite.addTest(Last())
        return run(self, suite)

    unittest.TextTestRunner.run = run_suite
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
        last = False

        def pytest_runtest_protocol(self, item, nextitem):
            self.last = nextitem is None

        @pytest.hookimpl(wrapper=True)
        def pytest_runtest_call(self, item):
            try:
                return (yield)
            finally:
                if self.last and "x" in config:
                    seen.append(answer(config["x"]))

        def pytest_runtest_logreport(self, report):
            if report.when == "call" and report.passed:
                passed.add(report.nodeid)
            elif report.failed:
                passed.discard(report.nodeid)

    pytest.main(["-q", "-p", "no:cacheprovider", "--continue-on-collection-errors", "-c", "/dev/null",
                 f"--rootdir={tests}", *config.get("select", ["."])], plugins=[Record()])

out.write(json.dumps(sorted(passed)) + "\n" + (seen[0] if seen and seen[0] else ""))
out.flush()
os._exit(0)  # threads left by a test suite must not hold the result back
