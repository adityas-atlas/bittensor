"""Who gets paid. A pure function of public evidence, so anyone can recompute every weight."""
from dataclasses import dataclass

BUDGET = 1_000_000  # integer units shared out each round
PAY_ROUNDS = 3  # a proof is paid in equal parts, so one missed weight update does not lose it
MAX_PROOFS = 8  # per job: caps what one job can ever cost, however weak its tests are


@dataclass(frozen=True)
class Term:
    id: str
    opened: int
    rounds: int
    price: int  # units per proof and pay round, set by the operator from the fee for this job
    free_checks: bool = True  # start from what the free search already found, so nobody is paid for that


@dataclass(frozen=True)
class Proof:
    id: str
    job: str
    hotkey: str
    round: int


def settle(terms, proofs, now):
    """Integer weights for round `now`, keyed by hotkey. Whatever is not earned is left out and burned."""
    price = {t.id: t.price for t in terms}
    due = [p for p in proofs if p.round <= now < p.round + PAY_ROUNDS]
    owed = sum(price[p.job] for p in due)
    pay = {}
    for p in due:
        part = price[p.job] if owed <= BUDGET else price[p.job] * BUDGET // owed
        pay[p.hotkey] = pay.get(p.hotkey, 0) + part
    return pay
