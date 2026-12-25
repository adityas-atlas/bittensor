import asyncio
import contextlib
import json
import secrets
import socket

import pytest
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
from hypothesis import given
from hypothesis import strategies as st

from antipode import anchor, miner, proof, vault
from antipode.log import BadLog, Reader, digest, head, key_from, public, replay, signed
from antipode.node import STORE, VETO, Link, Store, fetch, send, serve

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


@pytest.mark.parametrize("size", [0, 1, 967, 968, 969, 2**20 - 25, 2**20 - 24, 2**20 - 23, 3 * 2**20])
def test_seal_round_trip(size):
    data, secret = secrets.token_bytes(size), X25519PrivateKey.generate()
    sealed = vault.seal(data, secret.public_key().public_bytes_raw())
    assert len(sealed) % proof.PIECE == 0
    assert vault.unseal(sealed, secret) == data
    for bad in (sealed[:-1] + bytes([sealed[-1] ^ 1]), sealed[:-1024] or sealed[:32] + b"\0" * 992):
        with pytest.raises(InvalidTag):
            vault.unseal(bad, secret)
    with pytest.raises(InvalidTag):
        vault.unseal(sealed, X25519PrivateKey.generate())


def file(name=b"x", **change):
    owner, guard = key_from(name, b"owner"), key_from(name, b"guard")
    body = {"size": 2048, "root": "00" * 32, "owner": public(owner), "guard": public(guard), "hold": 100} | change
    return owner, guard, digest(body), {"block": 10, "until": 9000, "ask": signed(owner, {"op": "store", **body})}


def ask(key, op, file_id, block):
    return {"block": block, "ask": signed(key, {"op": op, "id": file_id})}


def test_a_thief_with_the_live_key_cannot_erase():
    owner, guard, i, store = file()
    stolen = ask(owner, "delete", i, 20)
    f = replay([store, stolen])[i]
    assert f.alive(119) and not f.alive(120)
    assert replay([store, stolen, stolen])[i].gone == 120
    saved = [store, stolen, ask(guard, "veto", i, 60)]
    assert replay(saved)[i].alive(9099) and not replay(saved)[i].alive(9100)  # paid to 9000, then the hold
    with pytest.raises(BadLog, match="signature"):
        replay([*saved, ask(owner, "delete", i, 61)])
    assert replay([*saved, ask(guard, "delete", i, 61)])[i].gone == 161
    with pytest.raises(BadLog, match="signature"):
        replay([store, ask(owner, "veto", i, 20)])


def test_a_direct_veto_works_without_the_operator():
    owner, guard, i, store = file()
    stolen = ask(owner, "delete", i, 20)
    assert not replay([store, stolen])[i].alive(120)
    assert replay([store, stolen, ask(owner, "delete", i, 50)], {i})[i].alive(8999)  # later thefts change nothing
    wanted = replay([store, stolen, ask(guard, "delete", i, 50)], {i})[i]
    assert wanted.gone == 150  # the owner of the offline kit can still really delete


def test_nodes_keep_only_true_vetoes(tmp_path):
    owner, guard, i, store = file()
    r = Reader(tmp_path / "log.json")
    r.update([store], (1, head([store])), 15)
    r.files(16)

    async def main():
        with socket.create_server(("127.0.0.1", 0)) as s:
            here = s.getsockname()
        process = miner.start_node(tmp_path, *here)
        try:
            for _ in range(100):
                with contextlib.suppress(OSError):
                    socket.create_connection(here).close()
                    break
                await asyncio.sleep(0.1)
            async def tell(key, body, name=i):
                return await send(here, VETO, bytes.fromhex(name), json.dumps(signed(key, body)).encode())
            assert not await tell(owner, {"op": "veto", "id": i})
            assert not await tell(guard, {"op": "delete", "id": i})
            assert not await tell(guard, {"op": "veto", "id": "ab" * 32}, "ab" * 32)
            assert not r.vetoed()
            assert await tell(guard, {"op": "veto", "id": i})
            assert r.vetoed() == {i}
        finally:
            process.terminate()
    asyncio.run(main())


def test_the_operator_cannot_forge_drop_or_backdate():
    owner, _, i, store = file()
    _, _, _, other = file(b"y")
    r = Reader()
    assert i in r.update([store], (1, head([store])), 15)
    with pytest.raises(BadLog, match="chain"):
        r.update([other], (1, head([other])) and (2, head([other])), 30)
    with pytest.raises(BadLog, match="dated"):
        early = [store, ask(owner, "delete", i, 12)]
        r.update(early, (2, head(early)), 200)
    with pytest.raises(BadLog, match="signature"):
        replay([{**store, "ask": {**store["ask"], "hold": 0}}])
    good = [store, ask(owner, "delete", i, 40)]
    assert r.update(good, (2, head(good)), 41)[i].gone == 140
    assert r.update(good, (2, head(good)), 41)[i].gone == 140


def rot(path, at):
    with open(path, "r+b") as f:
        f.seek(at)
        f.write(b"rot")


def test_node_and_anchor(tmp_path):
    data = secrets.token_bytes(1024 * 2500)
    root, i, size = proof.root_of(data)[-1][0], b"i" * 32, len(data)

    async def main():
        stores = [Store(tmp_path / n) for n in "ab"]
        async with await serve(stores[0], {i: (size, root)}.get, "127.0.0.1", 0) as s, \
                await serve(stores[1], {i: (size, root)}.get, "127.0.0.1", 0) as s2, \
                await anchor.serve(b"pw", "127.0.0.1", 0) as a:
            here, there, clock = (("127.0.0.1", x.sockets[0].getsockname()[1]) for x in (s, s2, a))
            nothing = await anchor.measure(here, i, size, root, 3)
            assert nothing["ms"] == [None] * 3 and nothing["restore"] is None
            assert not await send(here, STORE, i, data[:-1] + bytes([data[-1] ^ 1]))
            assert not await send(here, STORE, b"j" * 32, data)
            assert await send(here, STORE, i, data) and await send(there, STORE, i, data)
            target = [*here, i.hex(), size, root.hex(), 20]
            (seen,) = await anchor.remote(clock, b"pw", [target])
            assert len(seen["ms"]) == 20 and max(seen["ms"]) < 100 and seen["restore"]
            with pytest.raises(ConnectionError):
                await anchor.remote(clock, b"no", [target])
            async with Link(here) as link:
                with pytest.raises(asyncio.IncompleteReadError):
                    await link.call(STORE, i, size + 1)
            for store, at in zip(stores, (5, size - 5), strict=True):  # both copies rot, in different places
                rot(store._path(i), at)
            assert await fetch([here], i, size, root) is None
            assert await fetch([("127.0.0.1", 1), here, there], i, size, root) == data
    asyncio.run(main())
