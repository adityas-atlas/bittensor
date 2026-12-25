"""What a timed answer proves. Pure functions: no network, no clock.

An anchor asks for a random piece of a file and times the answer. Nothing outruns light in vacuum, so the
piece was within half of (time x c) when it was asked for. Two anchors whose balls do not touch have
therefore seen two separate copies.
"""
import math
from hashlib import sha256

PIECE = 1024
KM_PER_MS = 299_792.458 / 1000 / 2  # one way distance per millisecond of round trip
EARTH_KM = 6371.0


def radius(ms):
    return ms * KM_PER_MS


def separation(a, b):
    """Straight line through the Earth, in km, between two (latitude, longitude) points. The shortest there is."""
    def xyz(p):
        lat, lon = map(math.radians, p)
        return math.cos(lat) * math.cos(lon), math.cos(lat) * math.sin(lon), math.sin(lat)
    return EARTH_KM * math.dist(xyz(a), xyz(b))


def gap(a, ms_a, b, ms_b):
    """Least distance between a copy seen from `a` and one seen from `b`. Not positive: maybe the same copy."""
    return separation(a, b) - radius(ms_a) - radius(ms_b)


def share_nearby(on_time, asked, confidence=0.99):
    """Lower bound on the part of the file that was near (Clopper and Pearson, 1934).

    Whoever keeps a share f nearby answers each random ask in time with chance f at most.
    """
    if not on_time:
        return 0.0
    low, high = 0.0, 1.0
    for _ in range(50):
        f = (low + high) / 2
        luck = sum(math.comb(asked, k) * f**k * (1 - f)**(asked - k) for k in range(on_time, asked + 1))
        low, high = (f, high) if luck <= 1 - confidence else (low, f)
    return low


# Merkle tree as in RFC 9162, section 2.1: leaves and inner nodes are hashed with different prefixes.

def leaf(piece):
    return sha256(b"\0" + piece).digest()


def _node(left, right):
    return sha256(b"\1" + left + right).digest()


def tree(leaves):
    """All levels, leaves first, root last. A node without a partner moves up unchanged."""
    levels = [leaves]
    while len(level := levels[-1]) > 1:
        levels.append([_node(*level[i:i + 2]) if i + 1 < len(level) else level[i] for i in range(0, len(level), 2)])
    return levels


def partners(index, count, level=0):
    """(level, position) of every hash needed to climb from this node to the root."""
    while count > 1:
        if (other := index ^ 1) < count:
            yield level, other
        index, count, level = index // 2, (count + 1) // 2, level + 1


def climb(node, index, count, path):
    """The root implied by this node at this position of a level of `count`, or None if the path does not fit."""
    path = iter(path)
    try:
        while count > 1:
            if index ^ 1 < count:
                other = next(path)
                node = _node(other, node) if index & 1 else _node(node, other)
            index, count = index // 2, (count + 1) // 2
    except StopIteration:
        return None
    return node if next(path, None) is None else None


def split(body, size):
    """An answer is `size` bytes of content followed by the path that ties them to the root."""
    path = body[size:]
    return body[:size], [path[i:i + 32] for i in range(0, len(path), 32)]


def root_of(data):
    return tree([leaf(data[i:i + PIECE]) for i in range(0, len(data), PIECE)])
