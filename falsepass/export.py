"""What a buyer receives: checks to add to the task, the wrong answers behind them, and where each came from."""
import json
import shutil

from .judge import REGRESSION
from .sandbox import run

TEST = '''"""Extra checks for {package}, each one bought with a wrong answer that passed the official tests.

Put the package under test on PYTHONPATH and run: python -m pytest test_falsepass.py
Add -k missed to keep only checks where the bug itself survives. The regression checks also hold an answer
to behaviour that the old and fixed releases share, which a valid but different design might change.
"""
import json
from pathlib import Path

import policy
import probe
import pytest

CHECKS = json.loads(Path(__file__).with_name("checks.json").read_text())


@pytest.mark.parametrize("check", CHECKS, ids=lambda c: c["kind"] + " " + json.dumps(c["input"])[:80])
def test_falsepass(check):
    try:
        result = {{"ok": json.loads(json.dumps(probe.run(check["input"])))}}
    except Exception as e:
        result = {{"raise": type(e).__name__}}
    assert policy.holds(check["input"], result), "the bug is still there"
    if "expected" in check:
        assert result == check["expected"], "behaviour that was right has changed"
'''


def write_pack(job, found, out):
    """`found` is the baseline plus every paid proof, in the order they were accepted."""
    out.mkdir(parents=True, exist_ok=True)
    checks = []
    for f in found:
        row = {"kind": f["verdict"], "input": f["x"]}
        if f["verdict"] == REGRESSION:
            row["expected"] = run(job, job.fixed, [f["x"]])[0]
        checks.append(row)
    (out / "checks.json").write_text(json.dumps(checks, indent=1) + "\n")
    (out / "wrong_answers.json").write_text(json.dumps(found, indent=1) + "\n")
    (out / "test_falsepass.py").write_text(TEST.format(package=job.meta["package"]))
    for name in ("policy.py", "probe.py"):
        shutil.copyfile(job.dir / name, out / name)
    return out
