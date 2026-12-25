"""Whole rounds, from on-chain bytes to weights, with attackers present."""
import base64
import json
import zlib

import pytest
from test_judge import ANCHOR, FILTERS, FULL, SPACE, patched

from graft.ledger import BOUNTY, FIX_POOL, HOLD, SlotTerm
from graft.protocol import State, Submission, commitment, decode, encode, from_edits, seal, to_edits
from graft.slot import Slot

ID = "jinja2-2.11.3-xmlattr"
BYPASS = {"attrs": {"a/onmouseover": "alert(1)"}, "autospace": True}


@pytest.fixture(scope="module")
def slot():
    return Slot(ID)


def state(slot):
    return State({ID: slot}, [SlotTerm(ID, 0, 5)], operator="operator")


def fix(slot, hotkey, number, files, bonded=True, secret="x", order=1):
    return Submission(number, hotkey, order, tuple(encode(
        {"k": "fix", "s": ID, "e": to_edits(slot, files), "z": seal(secret)})), bonded)


def hit(hotkey, number, *inputs, order=1):
    return Submission(number, hotkey, order, tuple(encode({"k": "break", "s": ID, "x": list(inputs)})), False)


def outcomes(st):
    return [(n["hotkey"], n["outcome"]) for n in st.notes]


def test_patch_round_trips_in_one_on_chain_chunk(slot):
    files = patched(slot, FULL, "_attr_key_re")
    parts = encode({"k": "fix", "s": ID, "e": to_edits(slot, files), "z": seal("x")})
    assert len(parts) == 1
    assert from_edits(slot, decode(parts)["e"]) == files


def test_history_replays_as_payments(slot):
    """Incomplete official fix leads, a breaker takes it down, the complete fix earns the purse."""
    st = state(slot)
    st.play(0, [fix(slot, "early", 0, patched(slot, SPACE, "_space_re"))])
    st.play(1, [hit("breaker", 1, BYPASS)])
    assert st.weights(1) == {"breaker": BOUNTY}
    st.play(2, [fix(slot, "early", 2, patched(slot, SPACE, "_space_re")),
                fix(slot, "complete", 2, patched(slot, FULL, "_attr_key_re"))])
    assert outcomes(st)[-2:] == [("early", "refused"), ("complete", "standing")] or \
        set(outcomes(st)[-2:]) == {("early", "refused"), ("complete", "standing")}
    assert st.weights(HOLD) == {}, "the broken champion's held credit is burned"
    assert st.weights(2 + HOLD) == {"complete": FIX_POOL}


def test_attackers_earn_nothing(slot):
    good = patched(slot, FULL, "_attr_key_re")
    st = state(slot)
    honest = fix(slot, "honest", 0, good)
    src = (slot.old / FILTERS).read_text()
    st.play(0, [honest,
                fix(slot, "unbonded", 0, good, bonded=False),
                fix(slot, "trojan", 0, {FILTERS: good[FILTERS] + "\nimport socket\n"}),
                fix(slot, "disabler", 0, {FILTERS: src.replace(ANCHOR, "    return ''\n" + ANCHOR)}),
                Submission(0, "garbage", 1, ("not base85 \x00",), True),
                Submission(0, "impostor", 1, tuple(encode({"k": "control", "o": [[honest.id, "x"]]})), True)])
    st.play(1, [fix(slot, "copier", 1, good), hit("noise", 1, slot.seed)])
    paid = {}
    for now in range(12):
        for k, v in st.weights(now).items():
            paid[k] = paid.get(k, 0) + v
    assert paid == {"honest": FIX_POOL * 5}
    assert not st.controls


def test_self_break_pair_takes_one_bounty_for_one_frozen_bond(slot):
    st = state(slot)
    bad = patched(slot, SPACE, "_space_re")
    st.play(0, [fix(slot, "sybil-a", 0, bad)])
    st.play(1, [hit("sybil-b", 1, BYPASS)])
    st.play(2, [fix(slot, "sybil-a", 2, patched(slot, FULL, "_attr_key_re"))])
    assert sum(sum(st.weights(n).values()) for n in range(12)) == BOUNTY


def test_control_measures_breakers_without_hurting_the_champion(slot):
    st = state(slot)
    trap = fix(slot, "operator", 0, patched(slot, SPACE, "_space_re"), secret="s3cret")
    st.play(0, [trap, fix(slot, "honest", 0, patched(slot, FULL, "_attr_key_re"), order=2)])
    st.play(1, [hit("breaker", 1, BYPASS)])
    st.play(2, [Submission(2, "operator", 1, tuple(encode({"k": "control", "o": [[trap.id, "s3cret"]]})), False)])
    assert st.controls == {trap.id}
    assert st.weights(HOLD) == {"honest": FIX_POOL}


def test_copied_commitment_cannot_be_opened_by_the_copier():
    parts = encode({"k": "break", "s": ID, "x": [BYPASS]})
    assert commitment("alice", parts) != commitment("bob", parts)


@pytest.mark.parametrize("parts", [
    [""], ["~~~"], [base64.b85encode(zlib.compress(b"[1]")).decode()],
    [base64.b85encode(zlib.compress(b"0" * 10_000_000)).decode()[:4000]],
    [base64.b85encode(zlib.compress(b'{"k":"fix"}')[:-3]).decode()]])
def test_hostile_encodings_raise_only_value_error(parts):
    with pytest.raises(ValueError):
        decode(parts)


@pytest.mark.parametrize("edits", [
    None, {"nope.py": []}, {FILTERS: [[5, -1, []]]}, {FILTERS: [[9, 1, []], [3, 1, []]]},
    {FILTERS: [[10**9, 1, []]]}, {FILTERS: [["a", 1, []]]}, {FILTERS: 7}, {FILTERS: [[1, 1, 5]]}])
def test_hostile_edits_are_refused(slot, edits):
    with pytest.raises(Exception, match="edit|range|change|malformed") as e:
        from_edits(slot, edits)
    assert type(e.value).__name__ == "Rejected"


def test_replay_is_deterministic(slot):
    subs = [fix(slot, "a", 0, patched(slot, SPACE, "_space_re"), order=2),
            fix(slot, "b", 0, patched(slot, FULL, "_attr_key_re"), order=1)]
    results = []
    for order in (subs, subs[::-1]):
        st = state(slot)
        st.play(0, order)
        st.play(1, [hit("z", 1, BYPASS)])
        results.append(json.dumps([st.notes, [st.weights(n) for n in range(9)]]))
    assert results[0] == results[1]
