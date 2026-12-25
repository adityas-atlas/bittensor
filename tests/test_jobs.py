"""Every job must be real: the original fails, both right answers pass, and the pinned proofs hold up."""
import json
from pathlib import Path

import pytest

from falsepass.job import all_jobs
from falsepass.judge import OfficialReject, Rejected, built, caught, inspect_patch, prove
from falsepass.protocol import encode, from_edits
from falsepass.sandbox import LIMIT, official, run

JOBS = all_jobs()
WRONG = [(j, name, w) for j in JOBS
         for name, w in json.loads((Path(__file__).parent / "wrong" / f"{j.id}.json").read_text()).items()]


@pytest.mark.parametrize("job", JOBS, ids=lambda j: j.id)
def test_oracle(job):
    inputs = [job.seed, *job.benign]
    assert len(job.benign) >= 5 and all(job.valid(x) for x in inputs)
    old, fixed = run(job, job.old, inputs), run(job, job.fixed, inputs)
    assert LIMIT not in old + fixed
    assert not job.holds(job.seed, old[0]), "seed must show the bug in the original"
    assert job.holds(job.seed, fixed[0]), "fixed release must resist the seed"
    for x, a, b in zip(job.benign, old[1:], fixed[1:], strict=True):
        assert a == b and job.holds(x, a), x


@pytest.mark.parametrize("job", JOBS, ids=lambda j: j.id)
def test_official_grader_is_the_real_one(job):
    """It rejects the original code and accepts both the fixed release and a different right answer."""
    assert job.required - official(job, job.old)[0]
    assert job.required <= official(job, job.fixed)[0]
    with built(job, from_edits(job, job.reference)) as tree:
        assert job.required <= official(job, tree)[0]
        assert caught(job, tree, job.checks()) is None, "hardening must never reject the right answer"


@pytest.mark.parametrize("job", JOBS, ids=lambda j: j.id)
def test_baseline_proofs_hold(job):
    checks = [job.seed, *job.benign]
    for b in job.baseline:
        assert prove(job, from_edits(job, b["edits"]), b["x"], checks) == b["verdict"]
        checks.append(b["x"])


@pytest.mark.parametrize(("job", "name", "wrong"), WRONG, ids=lambda v: getattr(v, "id", v if isinstance(v, str) else ""))
def test_wrong_answers_never_reach_the_end_unpaid(job, name, wrong):
    """Each deliberately wrong answer is proven, or refused for a reason that is true of it."""
    encode({"j": job.id, "e": wrong["edits"], "x": wrong["witness"]})  # fits on chain
    files = from_edits(job, wrong["edits"])
    try:
        assert prove(job, files, wrong["witness"], [job.seed, *job.benign]) == wrong["verdict"]
    except OfficialReject:
        with built(job, files) as tree:
            assert job.required - official(job, tree)[0]
    except Rejected as e:
        assert "larger than the reference" in str(e) and inspect_patch(job, files) > job.limit
