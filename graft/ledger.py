"""Who gets paid. A pure function of public evidence, so anyone can recompute every weight."""
from dataclasses import dataclass
from itertools import pairwise

BUDGET = 1_000_000  # integer units shared out each round
FIX_POOL = 800_000
BREAK_POOL = BUDGET - FIX_POOL
BOUNTY = 50_000
HOLD = 3  # rounds a champion's credit waits, and the window in which controls must be revealed
UNDERCUT = (9, 10)  # a patch must cost at most 9/10 of the patch or free incumbent it improves on


@dataclass(frozen=True)
class SlotTerm:
    id: str
    opened: int
    rounds: int
    incumbent_cost: int | None = None  # None when no automatic backport could be built


@dataclass(frozen=True)
class Patch:
    id: str
    slot: str
    hotkey: str
    round: int
    order: int  # chain block of the commitment
    cost: int


@dataclass(frozen=True)
class Break:
    target: str  # patch id, or "incumbent:<slot id>"
    hotkey: str
    round: int
    order: int


def settle(slots, patches, breaks, controls, now):
    """Integer weights for round `now`, keyed by hotkey. Whatever is not earned is left out and burned.

    controls: ids of patches the operator has revealed, with a prior commitment, as deliberately bad.
    """
    by_id = {p.id: p for p in patches}
    superseded = {}  # one hotkey backs one patch, so one bond never covers two bounties
    for p in patches:
        later = [q.round for q in patches if q.hotkey == p.hotkey and (q.round, q.order) > (p.round, p.order)]
        if later:
            superseded[p.id] = min(later)

    first, barred = {}, {}
    for b in sorted(breaks, key=lambda b: (b.round, b.order, b.hotkey)):
        p = by_id.get(b.target)
        if p is None:
            if b.target.startswith("incumbent:"):
                first.setdefault(b.target, b)
        # A barred author's bond is already spent, so later patches from that hotkey carry no bounty.
        elif (b.target not in first and p.round <= b.round and p.hotkey not in barred
              and superseded.get(p.id, b.round + 1) > b.round):
            first[p.id] = b
            if p.id not in controls:
                barred[p.hotkey] = b.round

    def stands(p, r):
        return (p.round <= r and superseded.get(p.id, r + 1) > r and barred.get(p.hotkey, r + 1) > r
                and (p.id not in first or first[p.id].round > r))

    def shares(slot, r):
        """Pay each patch for the cost it removed. The first author keeps whatever nobody improved on.

        Patches broken during the hold are left out, or a bad early patch would keep a good one's credit.
        Shares telescope, so shaving a copied patch in many small steps earns no more than in one.
        """
        beaten = first.get("incumbent:" + slot.id)
        ceiling = None if slot.incumbent_cost is None or (beaten and beaten.round <= now) else slot.incumbent_cost
        line = []
        for p in sorted(patches, key=lambda p: (p.round, p.order, p.hotkey)):
            limit = line[-1].cost if line else ceiling
            if (p.slot == slot.id and p.id not in controls and stands(p, r) and stands(p, now)
                    and (limit is None or p.cost * UNDERCUT[1] <= limit * UNDERCUT[0])):
                line.append(p)
        saved = [before.cost - after.cost for before, after in pairwise(line)]
        return list(zip(line, [line[-1].cost, *saved] if line else [], strict=True))

    pay = {}
    earned = now - HOLD
    live = [s for s in slots if s.opened <= earned < s.opened + s.rounds]
    for slot in live:
        parts = shares(slot, earned)
        whole = sum(part for _, part in parts)
        for p, part in parts:
            pay[p.hotkey] = pay.get(p.hotkey, 0) + FIX_POOL // len(live) * part // whole

    due = [b for b in first.values() if b.round == now and barred.get(b.hotkey, now + 1) > now]
    each = min(BOUNTY, BREAK_POOL // len(due)) if due else 0
    for b in due:
        pay[b.hotkey] = pay.get(b.hotkey, 0) + each
    return pay


def assurance(controls, breaks, failed):
    """What may honestly be printed beside a surviving patch. Silence only counts if controls get caught."""
    winners = {b.hotkey for b in breaks}
    return {"active_breakers": len(winners | set(failed)), "failed_attempts": len(failed),
            "controls_caught": len({b.target for b in breaks} & set(controls)), "controls": len(controls)}
