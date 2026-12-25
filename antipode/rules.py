"""Who should hold a file, what counts as holding it, and what it earns. Pure functions."""
from dataclasses import dataclass
from hashlib import sha256

from . import proof

BUDGET = 1_000_000  # one round's miner emission
LATE = 10  # one ask in this many may be late: networks hiccup, wrong bytes do not
RESTORE_MS = 5_000  # for 1 MiB. Slow, but no hostage
DEPTH = 8  # candidates per file and region
NOTHING = "does not have it"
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
        draw = f"{file.id} {region} {m.hotkey} {hashes.get(drawn_at(file, m))}"
        return m.joined > file.born, sha256(draw.encode()).digest()
    return sorted((m for m in miners if m.region == region), key=place)


def verdict(seen, limit_ms):
    """None if the audit passed, else the reason."""
    ms = seen["ms"]
    if ms[0] is None:
        return NOTHING
    if None in ms:
        return f"piece {ms.index(None) + 1} of {len(ms)} was wrong or missing"
    late = [t for t in ms if t > limit_ms]
    if len(late) * LATE > len(ms):
        return f"{len(late)} of {len(ms)} answers over {limit_ms} ms, fastest {min(ms):.0f} ms"
    if ms[0] > limit_ms:  # the question itself must not be the signal to go and get the file
        return f"first answer late, {ms[0]:.0f} ms"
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
    """What follows from the passed audits of one file in ONE round: [{"region", "ms": [...]}]. Rounds must not be
    mixed: a single copy that moved would look like two.

    Per region: the pieces on time were within `km`, and at least `share` of the file was (99% confidence, also
    after up to DEPTH candidates were tried). Per pair: the copies were at least `gap_km` apart.
    """
    near = {}
    for a in audits:
        on_time = [t for t in a["ms"] if t is not None and t <= regions[a["region"]]["limit_ms"]]
        near[a["region"]] = {"asked": len(a["ms"]), "on_time": len(on_time), "ms": max(on_time),
                             "km": proof.radius(max(on_time)),
                             "share": proof.share_nearby(len(on_time), len(a["ms"]), 1 - 0.01 / DEPTH)}
    names = sorted(near)
    pairs = [{"regions": [a, b], "gap_km": proof.gap(regions[a]["at"], near[a]["ms"], regions[b]["at"], near[b]["ms"])}
             for i, a in enumerate(names) for b in names[i + 1:]]
    return near, pairs
