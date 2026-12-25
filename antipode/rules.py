"""Who should hold a file, what counts as holding it, and what it earns. Pure functions."""
from dataclasses import dataclass
from hashlib import sha256

from . import proof

BUDGET = 1_000_000  # one round's miner emission
LATE = 10  # one ask in this many may be late: networks hiccup, wrong bytes do not
RESTORE_MS = 30_000  # for 1 MiB. Slow, but no hostage
KEEP = 3  # rounds a stand-in keeps the file after the last failure above it


@dataclass(frozen=True)
class Miner:
    hotkey: str
    region: str
    address: tuple
    joined: int  # block of registration or of the last address change, whichever is later


def drawn_at(file, miner):
    """The block whose hash decides this pairing. Neither the file nor the hotkey could be chosen to fit it."""
    return max(file.born, miner.joined) + 1


def ranking(file, region, miners, hashes):
    """Best first. Miners that joined after the file queue behind those that were there, so newcomers cannot
    push anyone out, and buying hotkeys to surround an existing file does not work."""
    def place(m):
        draw = f"{file.id} {region} {m.hotkey} {hashes[drawn_at(file, m)]}"
        return m.joined > file.born, sha256(draw.encode()).digest()
    return sorted((m for m in miners if m.region == region), key=place)


def verdict(seen, limit_ms):
    """None if the audit passed, else the reason."""
    ms = seen["ms"]
    if missing := sum(t is None for t in ms):
        return f"{missing} of {len(ms)} pieces wrong or missing"
    late = [t for t in ms if t > limit_ms]
    if len(late) * LATE > len(ms):
        return f"{len(late)} of {len(ms)} answers over {limit_ms} ms, fastest {min(ms):.0f} ms"
    if seen["restore"] is None or seen["restore"] > RESTORE_MS:
        return "answers questions but does not give the file back"
    return None


def weights(held, pay_per_mib):
    """{hotkey: share of BUDGET} for [(hotkey, bytes proved)]. A fixed price, so an empty network cannot be farmed."""
    pay = {}
    for hotkey, size in held:
        pay[hotkey] = pay.get(hotkey, 0) + size * pay_per_mib // (1 << 20)
    total = sum(pay.values())
    return pay if total <= BUDGET else {h: v * BUDGET // total for h, v in pay.items()}


def distances(audits, regions):
    """What the customer may conclude from passed audits of one file: [{"region", "ms": [...]}], one or more rounds.

    Per region: every copy piece was within `km`, and at least `share` of the file was (99% confidence).
    Per pair: the copies were at least `gap_km` apart.
    """
    near = {}
    for a in audits:
        limit = regions[a["region"]]["limit_ms"]
        n = near.setdefault(a["region"], {"asked": 0, "on_time": 0, "ms": 0})
        on_time = [t for t in a["ms"] if t is not None and t <= limit]
        n["asked"] += len(a["ms"])
        n["on_time"] += len(on_time)
        n["ms"] = max([n["ms"], *on_time])
    for n in near.values():
        n["km"], n["share"] = proof.radius(n["ms"]), proof.share_nearby(n["on_time"], n["asked"])
    names = sorted(near)
    pairs = [{"regions": [a, b], "gap_km": proof.gap(regions[a]["at"], near[a]["ms"], regions[b]["at"], near[b]["ms"])}
             for i, a in enumerate(names) for b in names[i + 1:]]
    return near, pairs
