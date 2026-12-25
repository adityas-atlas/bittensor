"""Every slot must be real: the seed breaks the old release, the fixed release resists it, benign inputs agree."""
import pytest

from graft.sandbox import LIMIT, run
from graft.slot import all_slots


@pytest.mark.parametrize("slot", all_slots(), ids=lambda s: s.id)
def test_slot_contract(slot):
    inputs = [slot.seed, *slot.benign]
    assert len(slot.benign) >= 5 and all(slot.valid(x) for x in inputs)
    old, fixed = run(slot, slot.old, inputs), run(slot, slot.fixed, inputs)
    assert LIMIT not in old + fixed
    assert not slot.holds(slot.seed, old[0]), "seed must exploit the old release"
    assert slot.holds(slot.seed, fixed[0]), "fixed release must resist the seed"
    for x, a, b in zip(slot.benign, old[1:], fixed[1:], strict=True):
        assert a == b and slot.holds(x, a), x
