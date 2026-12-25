import secrets

import pytest
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
from hypothesis import given
from hypothesis import strategies as st

from antipode import proof, vault

FRANKFURT, VIRGINIA = (50.1, 8.7), (39.0, -77.5)


def test_light_and_earth():
    assert proof.radius(1) == pytest.approx(149.896, abs=0.001)
    assert proof.separation((0, 0), (0, 180)) == pytest.approx(2 * proof.EARTH_KM)
    assert 6200 < proof.separation(FRANKFURT, VIRGINIA) < 6300
    assert proof.gap(FRANKFURT, 10, VIRGINIA, 10) > 3000
    assert proof.gap(FRANKFURT, 25, VIRGINIA, 25) < 0


def test_share_nearby():
    assert proof.share_nearby(40, 40) == pytest.approx(0.01 ** (1 / 40), abs=1e-6)  # f^40 = 1%
    assert proof.share_nearby(0, 40) == 0
    assert proof.share_nearby(36, 40) < proof.share_nearby(39, 40) < proof.share_nearby(40, 40)


@given(st.integers(1, 70), st.data())
def test_tree_paths(count, data):
    pieces = [bytes([i]) * 4 for i in range(count)]
    levels = proof.tree([proof.leaf(p) for p in pieces])
    index = data.draw(st.integers(0, count - 1))
    path = [levels[level][at] for level, at in proof.partners(index, count)]
    assert proof.climb(proof.leaf(pieces[index]), index, count, path) == levels[-1][0]
    assert proof.climb(proof.leaf(b"else"), index, count, path) != levels[-1][0]
    assert proof.climb(proof.leaf(pieces[index]), index, count, [*path, b"x" * 32]) is None
    if count > 1:
        assert proof.climb(proof.leaf(pieces[index]), (index + 1) % count, count, path) != levels[-1][0]


@pytest.mark.parametrize("size", [0, 1, 2**20 - 57, 2**20 - 56, 2**20 - 55, 3 * 2**20])
def test_seal_round_trip(size):
    data, secret = secrets.token_bytes(size), X25519PrivateKey.generate()
    sealed = vault.seal(data, secret.public_key().public_bytes_raw())
    assert len(sealed) % 2**20 == 0
    assert vault.unseal(sealed, secret) == data
    for bad in (sealed[:-1] + bytes([sealed[-1] ^ 1]), sealed[:-1024]):
        with pytest.raises(InvalidTag):
            vault.unseal(bad, secret)
    with pytest.raises(InvalidTag):
        vault.unseal(sealed, X25519PrivateKey.generate())
