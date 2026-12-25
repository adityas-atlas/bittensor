import asyncio
import json
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from falsepass import ledger, protocol
from falsepass.chain import Network, follow, load, save, to_uids
from falsepass.export import write_pack
from falsepass.job import Job
from falsepass.ledger import BUDGET, MAX_PROOFS, PAY_ROUNDS, Proof, Term, settle
from falsepass.protocol import State, Submission, decode, encode, from_edits, to_edits

JOB = Job("jinja2-2.11.3-format-dunder")
W = json.loads((Path(__file__).parent / "wrong" / f"{JOB.id}.json").read_text())
CLAIMS = [{"j": JOB.id, "e": W[n]["edits"], "x": W[n]["witness"]} for n in ("bad1", "bad2")]


def said(payload, hotkey, order=0, number=1):
    return Submission(number, hotkey, order, tuple(encode(payload)))


def fresh():
    return State({JOB.id: JOB}, [Term(JOB.id, 1, 3, 100_000)])


def test_first_proof_is_paid_and_a_copy_is_not():
    a, b = fresh(), fresh()
    rounds = [(1, [said(CLAIMS[0], "copier", 5), said(CLAIMS[0], "finder", 4)]),
              (2, [said(CLAIMS[0], "copier", 0, 2), said(CLAIMS[1], "second", 1, 2)]),
              (4, [said(CLAIMS[1], "late", 0, 4)])]
    for number, submissions in rounds:
        a.play(number, submissions)
        b.play(number, submissions[::-1])  # arrival order must not matter
    assert a.notes == b.notes
    assert [(n["hotkey"], n["outcome"]) for n in a.notes] == [
        ("finder", "proven"), ("copier", "refused"), ("copier", "refused"), ("second", "proven"), ("late", "refused")]
    assert a.weights(1) == {"finder": 100_000} and a.weights(2) == {"finder": 100_000, "second": 100_000}
    assert a.weights(4) == {"second": 100_000} and a.weights(5) == {}


def test_official_runs_are_capped(monkeypatch):
    def reject(*_):
        raise protocol.OfficialReject("no")
    monkeypatch.setattr(protocol, "prove", reject)
    state = fresh()
    state.play(1, [said(CLAIMS[0], f"h{i}", i) for i in range(protocol.MAX_CLAIMS + 2)])
    assert [n["detail"] for n in state.notes].count("no") == protocol.MAX_CLAIMS
    # Whoever used up the runs goes last from now on, so the same trick cannot block an honest miner twice.
    monkeypatch.setattr(protocol, "prove", lambda job, files, x, checks: "missed bug")
    state.play(2, [said(CLAIMS[0], f"h{i}", 0, 2) for i in range(protocol.MAX_CLAIMS)] + [said(CLAIMS[1], "honest", 9, 2)])
    assert next(n["hotkey"] for n in state.notes if n["round"] == 2) == "honest"


def test_pack_rejects_the_wrong_answers_and_accepts_the_right_one(tmp_path):
    import os
    import subprocess
    import sys

    from falsepass.judge import built
    found = [{"edits": c["e"], "x": c["x"], "verdict": w["verdict"]} for c, w in zip(CLAIMS, W.values(), strict=False)]
    pack = write_pack(JOB, found, tmp_path / "pack")

    def accepts(edits):
        with built(JOB, from_edits(JOB, edits)) as tree:
            return subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "test_falsepass.py"],
                                  cwd=pack, check=False, capture_output=True,
                                  env=os.environ | {"PYTHONPATH": f"{tree}:{JOB.deps}"}).returncode == 0
    assert accepts(JOB.reference)
    assert not accepts(CLAIMS[0]["e"]) and not accepts(CLAIMS[1]["e"])


proofs = st.lists(st.builds(Proof, st.text(max_size=3), st.sampled_from("ab"), st.sampled_from("xyz"),
                            st.integers(0, 6)), max_size=40)


@given(proofs, st.integers(0, 600_000), st.integers(0, 10))
def test_never_pays_more_than_the_budget(found, price, now):
    pay = settle([Term("a", 0, 9, price), Term("b", 0, 9, 100_000)], found, now)
    assert sum(pay.values()) <= BUDGET and all(v >= 0 for v in pay.values())


def test_a_job_has_a_known_maximum_cost():
    state = fresh()
    state.found[JOB.id] = [{}] * MAX_PROOFS
    assert state.open(1) == [] and ledger.MAX_PROOFS * PAY_ROUNDS * 100_000 == 2_400_000


def test_unearned_budget_goes_to_the_owner():
    assert to_uids({"m": 100, "gone": 5}, ["o", "m"], "o") == {1: 100, 0: BUDGET - 100}


@given(st.lists(st.text(max_size=80), max_size=8))
def test_hostile_chunks_are_value_errors(parts):
    try:
        assert isinstance(decode(parts), dict)
    except ValueError:
        pass


@pytest.mark.parametrize("edits", [None, 1, {"x.py": []}, {"jinja2/sandbox.py": [[5, 1, []], [2, 1, []]]},
                                   {"jinja2/sandbox.py": [[True, 1, []]]}, {"jinja2/sandbox.py": [[0, 10**9, []]]},
                                   {"jinja2/sandbox.py": 7}, {"../x.py": []}])
def test_hostile_edits_are_refused(edits):
    with pytest.raises(protocol.Rejected):
        from_edits(JOB, edits)


def test_edits_round_trip():
    files = from_edits(JOB, JOB.reference)
    assert from_edits(JOB, to_edits(JOB, files)) == files


def test_recorded_chain_evidence_replays_to_the_recorded_weights():
    results = Path(__file__).parent.parent / "docs" / "results"
    recorded = json.loads((results / "localnet.json").read_text())["validators"]["validator-1"]
    state = Network(results / "localnet-network.json").state()
    for (number, submissions), row in zip(load(results / "localnet-evidence.jsonl"), recorded, strict=True):
        state.play(number, submissions)
        paid = sorted(v / BUDGET for v in state.weights(number).values())
        assert paid == sorted(v for k, v in row["weights"].items() if k != "owner")
        assert [n["detail"] for n in state.notes if n["round"] == number] == [n["detail"] for n in row["notes"]]


def test_a_log_that_starts_late_is_refused(tmp_path):
    results = Path(__file__).parent.parent / "docs" / "results"
    net, late = Network(results / "localnet-network.json"), tmp_path / "late.jsonl"
    save(late, net.terms[0].opened + 1, [])
    with pytest.raises(SystemExit, match="first job opened"):
        asyncio.run(follow(None, net, late, None))
