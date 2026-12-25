from hypothesis import given, settings
from hypothesis import strategies as st

from graft.ledger import BOUNTY, BUDGET, FIX_POOL, HOLD, Break, Patch, SlotTerm, assurance, settle

SLOT = SlotTerm("s", opened=0, rounds=6)


def total(slots, patches, breaks, controls=frozenset(), rounds=16):
    out = {}
    for now in range(rounds):
        pay = settle(slots, patches, breaks, controls, now)
        assert sum(pay.values()) <= BUDGET and all(v > 0 for v in pay.values())
        for k, v in pay.items():
            out[k] = out.get(k, 0) + v
    return out


def test_honest_champion_is_paid_after_the_hold():
    good = Patch("p", "s", "alice", 0, 1, 10)
    assert settle([SLOT], [good], [], set(), HOLD - 1) == {}
    assert settle([SLOT], [good], [], set(), HOLD) == {"alice": FIX_POOL}
    assert total([SLOT], [good], []) == {"alice": FIX_POOL * SLOT.rounds}


def test_broken_champion_loses_held_credit_and_is_barred_everywhere():
    bad = Patch("p", "s", "mallory", 0, 1, 5)
    later = Patch("q", "s", "mallory", 4, 9, 5)
    assert total([SLOT], [bad, later], [Break("p", "bob", 2, 5)]) == {"bob": BOUNTY}


def test_smaller_patch_earns_the_cost_it_removed():
    a, b = Patch("a", "s", "alice", 0, 1, 10), Patch("b", "s", "bob", 2, 5, 7)
    assert total([SLOT], [a, b], []) == {"alice": FIX_POOL * 2 + FIX_POOL * 7 // 10 * 4,
                                               "bob": FIX_POOL * 3 // 10 * 4}


def test_free_incumbent_must_be_broken_or_beaten():
    slot = SlotTerm("s", 0, 6, incumbent_cost=10)
    assert total([slot], [Patch("a", "s", "alice", 0, 1, 10)], []) == {}
    assert total([slot], [Patch("a", "s", "alice", 0, 1, 9)], []) == {"alice": FIX_POOL * 6}
    broken = total([slot], [Patch("a", "s", "alice", 0, 1, 10)], [Break("incumbent:s", "bob", 1, 3)])
    assert broken == {"alice": FIX_POOL * 5, "bob": BOUNTY}


def test_only_the_first_break_is_paid_and_waiting_earns_no_more():
    bad = Patch("p", "s", "m", 0, 1, 5)
    early, late = Break("p", "bob", 1, 3), Break("p", "carol", 2, 4)
    assert total([SLOT], [bad], [late, early]) == {"bob": BOUNTY}
    assert total([SLOT], [bad], [late])["carol"] == BOUNTY


def test_controls_pay_breakers_and_never_displace_an_honest_champion():
    good, trap = Patch("g", "s", "alice", 0, 1, 10), Patch("c", "s", "op", 0, 2, 3)
    pay = total([SLOT], [good, trap], [Break("c", "bob", 2, 4)], {"c"})
    assert pay == {"alice": FIX_POOL * 6, "bob": BOUNTY}
    assert assurance({"c"}, [Break("c", "bob", 2, 4)], ["bob", "eve"]) == {
        "active_breakers": 2, "failed_attempts": 2, "controls_caught": 1, "controls": 1}


def test_unknown_or_future_targets_pay_nothing():
    assert total([SLOT], [Patch("p", "s", "m", 5, 9, 5)], [Break("p", "b", 1, 1), Break("zzz", "b", 1, 1)]) \
        .get("b", 0) == 0


keys = st.sampled_from(["m1", "m2", "m3"])
cabal_patches = st.lists(st.tuples(keys, st.integers(0, 8), st.integers(1, 30)), max_size=8)
cabal_breaks = st.lists(st.tuples(st.integers(0, 7), st.sampled_from(["m1", "m2", "m3", "m4"]),
                                  st.integers(0, 12)), max_size=10)


@settings(max_examples=300, deadline=None)
@given(cabal_patches, cabal_breaks)
def test_self_breaking_never_beats_the_bonds_it_freezes(ps, bs):
    """A cabal that breaks its own patches collects at most one bounty per frozen bond (bond >= BOUNTY)."""
    patches = [Patch(f"p{i}", "s", k, r, i, c) for i, (k, r, c) in enumerate(ps)]
    breaks = [Break(f"p{i}", k, r, 100 + n) for n, (i, k, r) in enumerate(bs) if i < len(patches)]
    closed = SlotTerm("s", 100, 1)  # isolate bounty income: no champion pay is possible
    income = sum(total([closed], patches, breaks).values())
    burned = {p.hotkey for p in patches for b in breaks if b.target == p.id and b.round >= p.round}
    assert income <= BOUNTY * len(burned)


@settings(max_examples=300, deadline=None)
@given(cabal_patches, cabal_breaks)
def test_order_of_evidence_does_not_matter(ps, bs):
    patches = [Patch(f"p{i}", "s", k, r, i, c) for i, (k, r, c) in enumerate(ps)]
    breaks = [Break(f"p{i}", k, r, 100 + n) for n, (i, k, r) in enumerate(bs)]
    for now in range(12):
        assert settle([SLOT], patches, breaks, set(), now) == settle([SLOT], patches[::-1], breaks[::-1], set(), now)
