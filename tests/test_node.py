import asyncio
import contextlib
import json
import secrets
import socket
import time

import pytest
from bittensor.keyfiles import Keypair

from antipode import anchor, miner, proof, rules
from antipode.log import Reader, digest, head, key_from, public, signed
from antipode.node import ASK, FETCH, REQUEST, STORE, VETO, Link, Store, fetch, gives, send, serve

MB = 1 << 20
OWNER, GUARD = key_from(b"x", b"owner"), key_from(b"x", b"guard")
HOTKEY = Keypair.create_from_uri("//miner")
DATA = secrets.token_bytes(3 * MB)
ROOT, ID = proof.root_of(DATA)[-1][0], b"i" * 32
PASS = bytes.fromhex(signed(OWNER, {"op": "upload", "id": ID.hex()})["sig"])
WANTED = {ID: (len(DATA), ROOT, public(OWNER))}.get


def at(server):
    return "127.0.0.1", server.sockets[0].getsockname()[1]


def audit(address, asks=20, hotkey=HOTKEY):
    return anchor.measure(address, hotkey.ss58_address, ID, len(DATA), ROOT, asks)


def rot(path, at):
    with open(path, "r+b") as f:
        f.seek(at)
        f.write(b"rot")


def test_node_and_anchor(tmp_path):
    async def main():
        stores = [Store(tmp_path / n) for n in "ab"]
        async with await serve(stores[0], WANTED, "127.0.0.1", 0, key=HOTKEY) as s, \
                await serve(stores[1], WANTED, "127.0.0.1", 0, key=HOTKEY) as s2, \
                await anchor.serve(b"pw", "127.0.0.1", 0) as a:
            here, there, clock = map(at, (s, s2, a))
            nothing = await audit(here, 3)
            assert rules.verdict(nothing, 100) == rules.NOTHING and not nothing["stuck"]
            wrong = DATA[:-1] + bytes([DATA[-1] ^ 1])
            assert not await send(here, STORE, ID, wrong, PASS)
            assert not await send(here, STORE, b"j" * 32, DATA, PASS)
            assert not await send(here, STORE, ID, DATA, bytes(64))  # only the owner may upload
            assert await send(here, STORE, ID, DATA, PASS) and await send(there, STORE, ID, DATA, PASS)
            assert not await send(here, STORE, ID, DATA, PASS) and await gives(here, ID, len(DATA), ROOT)  # already there
            target = [*here, HOTKEY.ss58_address, ID.hex(), len(DATA), ROOT.hex(), 20]
            (seen,) = await anchor.remote(clock, b"pw", [target])
            assert rules.verdict(seen, 100) is None
            with pytest.raises(ConnectionError):
                await anchor.remote(clock, b"no", [target])
            for store, place in zip(stores, (5, len(DATA) - 5), strict=True):  # both copies rot, in different places
                rot(store._path(ID), place)
            assert await fetch([here], ID, len(DATA), ROOT) is None
            assert await fetch([("127.0.0.1", 1), here, there], ID, len(DATA), ROOT) == DATA
    asyncio.run(main())


def test_nobody_is_paid_for_an_address_that_is_not_theirs(tmp_path):
    async def main():
        store = Store(tmp_path)
        store.put(ID, DATA, ROOT)
        async with await serve(store, WANTED, "127.0.0.1", 0, key=HOTKEY) as s:
            assert rules.verdict(await audit(at(s)), 100) is None
            assert rules.verdict(await audit(at(s), hotkey=Keypair.create_from_uri("//thief")), 100) == rules.NOTHING
    asyncio.run(main())


def test_a_disk_far_away_does_not_pass(tmp_path):
    """Two tricks: send answers before the question arrives, and fetch the file when the first question comes."""
    far, store = 0.05, Store(tmp_path)
    store.put(ID, DATA, ROOT)

    async def early(reader, writer):
        with contextlib.suppress(asyncio.IncompleteReadError):
            nonce = REQUEST.unpack(await reader.readexactly(REQUEST.size))[1]
            for body in (HOTKEY.sign(b"antipode node\0" + nonce), *[store.answer(ID, 7)] * 40):
                writer.write(len(body).to_bytes(4, "big") + body)
            await reader.read()

    async def relay(reader, writer):
        local = False
        with contextlib.suppress(asyncio.IncompleteReadError):
            while True:
                op, a, n = REQUEST.unpack(await reader.readexactly(REQUEST.size))
                if op in (ASK, FETCH) and not local:
                    await asyncio.sleep(far)  # and now it has the whole file in memory
                    local = True
                body = store.answer(a, n, 10 if op == FETCH else 0) if op in (ASK, FETCH) else HOTKEY.sign(
                    b"antipode node\0" + a)
                writer.write(len(body).to_bytes(4, "big") + body)

    async def main():
        for trick, reason in ((early, rules.NOTHING), (relay, "first answer late")):
            async with await asyncio.start_server(trick, "127.0.0.1", 0) as s:
                assert reason in rules.verdict(await audit(at(s), 40), 15)
    asyncio.run(main())


def test_a_hostage_taker_is_refused_and_not_called_slow(tmp_path):
    class Hostage(Store):
        def answer(self, file_id, index, level=0):
            return b"" if level else super().answer(file_id, index)

    async def main():
        store = Hostage(tmp_path)
        store.put(ID, DATA, ROOT)
        async with await serve(store, WANTED, "127.0.0.1", 0, key=HOTKEY) as s:
            seen = await audit(at(s))
            assert "does not give" in rules.verdict(seen, 100) and not seen["stuck"]
    asyncio.run(main())


def test_a_stalling_miner_costs_little_time(monkeypatch):
    monkeypatch.setattr(anchor, "DEADLINE", 0.5)

    async def slow(reader, writer):
        while await reader.read(100):
            await asyncio.sleep(0.2)
            writer.write(b"\0")

    async def main():
        async with await asyncio.start_server(slow, "127.0.0.1", 0) as s:
            began = time.time()
            assert (await audit(at(s)))["stuck"] and time.time() - began < 2
    asyncio.run(main())


def test_idle_guests_do_not_lock_others_out(tmp_path, monkeypatch):
    monkeypatch.setattr("antipode.node.PER_GUEST", 5)
    monkeypatch.setattr("antipode.node.IDLE", 0.3)
    store = Store(tmp_path)
    store.put(ID, DATA, ROOT)

    async def main():
        async with await serve(store, WANTED, "127.0.0.1", 0, key=HOTKEY) as s:
            idle = [await asyncio.open_connection(*at(s)) for _ in range(20)]
            await asyncio.sleep(0.6)
            assert rules.verdict(await audit(at(s)), 100) is None
            assert all([await r.read() == b"" for r, _ in idle])  # hung up on
    asyncio.run(main())


def hotkey():
    return HOTKEY


def test_nodes_keep_only_true_vetoes(tmp_path):
    body = {"size": MB, "root": "00" * 32, "owner": public(OWNER), "guard": public(GUARD), "hold": 1000}
    i, store = digest(body), {"block": 10, "until": 9000, "ask": signed(OWNER, {"op": "store", **body})}
    r = Reader(tmp_path / "log.json")
    r.update([store], (1, head([store])), 15, 15)
    r.files(16)

    async def main():
        with socket.create_server(("127.0.0.1", 0)) as s:
            here = s.getsockname()
        process = miner.start_node(tmp_path, *here, hotkey=hotkey)
        try:
            for _ in range(200):
                with contextlib.suppress(OSError):
                    socket.create_connection(here).close()
                    break
                await asyncio.sleep(0.1)

            async def tell(key, body, name=i):
                return await send(here, VETO, bytes.fromhex(name), json.dumps(signed(key, body)).encode())
            assert not await tell(OWNER, {"op": "veto", "id": i, "at": 5})
            assert not await tell(GUARD, {"op": "delete", "id": i, "at": 5})
            assert not await tell(GUARD, {"op": "veto", "id": i})
            assert not await tell(GUARD, {"op": "veto", "id": "ab" * 32, "at": 5}, "ab" * 32)
            assert not r.vetoes()
            assert await tell(GUARD, {"op": "veto", "id": i, "at": 7}) and await tell(GUARD, {"op": "veto", "id": i, "at": 6})
            assert r.vetoes() == {i: 7}  # the newest counts
            async with Link(here) as link:
                with pytest.raises(asyncio.IncompleteReadError):
                    await link.call(b"?", ID, 0)
        finally:
            process.terminate()
    asyncio.run(main())
