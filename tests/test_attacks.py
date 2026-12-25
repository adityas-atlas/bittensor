"""One test per exploit found in the adversarial review of 25 December 2026."""
import resource

import pytest
from test_judge import ANCHOR, FILTERS, FULL, SPACE, patched
from test_protocol import BYPASS, ID, fix, hit, outcomes, state

from graft.judge import Rejected, built, check_break, check_fix, classify
from graft.ledger import FIX_POOL, HOLD, Break, Patch, SlotTerm, settle
from graft.sandbox import LIMIT, _parse, run
from graft.slot import Slot

SLOT = [SlotTerm("s", 0, 9)]


@pytest.fixture(scope="module")
def slot():
    return Slot(ID)


def evil(slot, line, regex=SPACE):
    """An incomplete fix with one extra statement on the path every call takes."""
    files = patched(slot, regex, regex.split(" = ")[0])
    return {FILTERS: files[FILTERS].replace(ANCHOR, line + ANCHOR)}


def test_shaving_a_copy_earns_only_what_it_removed():
    both = [Patch("a", "s", "author", 0, 1, 20), Patch("b", "s", "copier", 1, 1, 14)]
    assert settle(SLOT, both, [], set(), 1 + HOLD) == {"author": FIX_POOL * 14 // 20, "copier": FIX_POOL * 6 // 20}


def test_shaving_in_many_steps_earns_no_more():
    steps = [Patch(str(c), "s", f"sybil{c}", 1, i, c) for i, c in enumerate([90, 80, 70, 60, 50])]
    pay = settle(SLOT, [Patch("a", "s", "author", 0, 1, 100), *steps], [], set(), 1 + HOLD)
    assert pay["author"] == FIX_POOL // 2 and sum(pay.values()) <= FIX_POOL


def test_broken_improver_share_burns_and_does_not_hurt_the_author():
    both = [Patch("a", "s", "author", 0, 1, 20), Patch("b", "s", "cheap", 1, 1, 5)]
    after = settle(SLOT, both, [Break("b", "x", 2, 1)], set(), 2 + HOLD)
    assert after == {"author": FIX_POOL}


def test_patch_known_broken_takes_nothing_from_the_correct_one():
    """Seen on the live chain: a bad patch that came first kept 25/30 of the good patch's credit."""
    both = [Patch("bad", "s", "early", 0, 1, 30), Patch("good", "s", "complete", 1, 1, 25)]
    assert settle(SLOT, both, [Break("bad", "x", 2, 1)], set(), 1 + HOLD) == {"complete": FIX_POOL}


def test_layout_cannot_change_the_cost(slot):
    normal = patched(slot, FULL, "_attr_key_re")
    joined = {FILTERS: normal[FILTERS].replace(" is not None:\n            raise", " is not None: raise")}
    assert joined != normal
    assert check_fix(slot, joined)["cost"] == check_fix(slot, normal)["cost"]


@pytest.mark.parametrize("trick", [
    lambda s: s.replace("\n\ndef contextfilter", "\n#\rimport os\n\ndef contextfilter", 1),
    lambda s: "# -*- coding: raw_unicode_escape -*-\n" + s,
    lambda s: "# -*- coding: utf-7 -*-\n" + s])
def test_disguised_source_is_refused(slot, trick):
    good = patched(slot, FULL, "_attr_key_re")[FILTERS]
    with pytest.raises(Rejected, match="UTF-8|encoding"):
        check_fix(slot, {FILTERS: trick(good)})


def test_random_output_is_a_break_and_not_an_excuse(slot):
    noisy = evil(slot, "    if any('/' in k for k in d):\n        d = dict(d, z=id(object()) + hash(object()))\n")
    st = state(slot)
    st.play(0, [fix(slot, "noisy", 0, noisy)])
    st.play(1, [hit("breaker", 1, BYPASS)])
    assert outcomes(st)[-1][1] in ("unstable", "hole-open")
    assert "noisy" not in st.weights(HOLD)


@pytest.mark.parametrize("forged", [b'{"ok": 5}', b'{"ok": null}', b'{"ok": 1, "raise": "X"}', b"[]", b"[" * 9000,
                                    b'{"raise": 3}', b"\xff", b'{"ok": "' + b"x" * 20000 + b'"}'])
def test_forged_results_break_the_patch_and_never_the_validator(slot, forged):
    """Patched code can reach the runner's descriptor, so any bytes may arrive here."""
    honest = {"ok": "<a>"}
    assert classify(slot, slot.benign[0], honest, _parse(forged), honest) in ("hole-open", "collateral")


def test_stderr_flood_does_not_reach_validator_memory(slot):
    loud = evil(slot, "    while True:\n        print('x' * 10_000_000)\n")
    before = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    with built(slot, loud) as tree:
        assert run(slot, tree, [slot.benign[0]])[0] in (LIMIT, {"raise": "OSError"})  # the file limit hit
    assert resource.getrusage(resource.RUSAGE_SELF).ru_maxrss - before < 50_000  # KiB


def test_burning_cpu_is_a_break(slot):
    burner = evil(slot, "    while 'zz' in d:\n        pass\n", FULL)
    check_fix(slot, burner)
    with built(slot, burner) as tree:
        assert check_break(slot, tree, {"attrs": {"zz": "a"}, "autospace": True}) == "collateral"


def test_block_ties_cannot_be_ground_by_changing_the_payload(slot):
    first = [hit("bbb", 1, BYPASS), hit("aaa", 1, {"attrs": {"b/onmouseover": "1"}, "autospace": True})]
    winners = set()
    for order in (first, first[::-1]):
        st = state(slot)
        st.play(0, [fix(slot, "author", 0, patched(slot, SPACE, "_space_re"))])
        st.play(1, order)
        winners |= set(st.weights(1))
    assert winners == {"aaa"}


def test_malformed_control_opening_is_refused(slot):
    from graft.protocol import Submission, encode
    st = state(slot)
    for i, bad in enumerate([5, None, [1], [[1]], {"a": 1}]):
        st.play(i, [Submission(i, "operator", 1, tuple(encode({"k": "control", "o": bad})), False)])
    assert {o for _, o in outcomes(st)} == {"refused"}
