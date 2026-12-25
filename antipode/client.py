"""The customer's side: lock, store, delete, veto, restore."""
import asyncio
import json
import os
import secrets
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey

from . import log, node, proof, vault
from .chain import get
from .rules import ranking


def _unlocker(secret):
    return X25519PrivateKey.from_private_bytes(log.sha256(b"antipode unlock\0" + secret).digest())


def create(folder, hold):
    """live.json goes on the server, recovery.json goes offline. Only the second can read, veto or undo."""
    folder, live, offline = Path(folder), secrets.token_bytes(32), secrets.token_bytes(32)
    folder.mkdir(parents=True, exist_ok=True)
    kits = {"live.json": {"owner": live.hex(), "hold": hold,
                          "guard_public": log.public(log.key_from(offline, b"guard")),
                          "lock": _unlocker(offline).public_key().public_bytes_raw().hex()},
            "recovery.json": {"secret": offline.hex()}}
    for name, kit in kits.items():
        with open(folder / name, "x", opener=_private) as f:  # never overwrite a key
            json.dump(kit, f, indent=1)


def _private(path, flags):
    return os.open(path, flags, 0o600)


def write_new(path, data):
    with open(path, "xb") as f:
        f.write(data)


def read_kit(path):
    return json.loads(Path(path).read_text())


def owner_key(kit):
    return log.key_from(bytes.fromhex(kit["owner"]), b"owner")


def guard_key(kit):
    return log.key_from(bytes.fromhex(kit["secret"]), b"guard")


async def ask(chain, key, body, wait=300):
    """Send a signed request and wait until the log on chain contains it. "at" makes it distinct from older ones."""
    request = log.signed(key, body)
    await asyncio.to_thread(get, f"{chain.net.operator}/ask", request)
    for _ in range(wait):
        world = await chain.look()
        if any(e["ask"] == request for e in chain.reader.entries):
            return world
        await asyncio.sleep(1)
    raise SystemExit("the operator accepted the request but did not publish it. Nothing has changed")


async def store(chain, kit, name, data, wait=300):
    """Returns (file id, regions that took the first copy). Other regions copy from those on their own."""
    label = name.encode()[:255]
    sealed = await asyncio.to_thread(vault.seal, bytes([len(label)]) + label + data, bytes.fromhex(kit["lock"]))
    root = (await asyncio.to_thread(proof.root_of, sealed))[-1][0]
    key = owner_key(kit)
    body = {"size": len(sealed), "root": root.hex(), "owner": log.public(key), "guard": kit["guard_public"],
            "hold": kit["hold"]}
    await ask(chain, key, {"op": "store", **body})
    file_id = log.digest(body)
    pass_ = bytes.fromhex(log.signed(key, {"op": "upload", "id": file_id})["sig"])

    async def place(region):
        for _ in range(wait // 2):
            world = await chain.look()
            if file := world.files.get(file_id):
                for miner in ranking(file, region, world.miners.values(), world.hashes)[:3]:
                    # Another region may have been faster and passed it on already.
                    if await node.gives(miner.address, bytes.fromhex(file_id), len(sealed), root) or await node.send(
                            miner.address, node.STORE, bytes.fromhex(file_id), sealed, pass_):
                        return region
            await asyncio.sleep(2)
    # One copy is enough for the other regions to start from. A bad miner in one of them must not hold us up.
    places = [asyncio.create_task(place(r)) for r in chain.net.regions]
    for first in asyncio.as_completed(places):
        if await first:
            await asyncio.wait(places, timeout=10)
            break
    took = [t.result() for t in places if t.done() and t.result()]
    for t in places:
        t.cancel()
    if not took:
        raise SystemExit("no miner accepted the file, so it is NOT backed up")
    return file_id, took


async def veto(chain, world, kit, file_id):
    """Straight to every node, and to the operator as well if it answers. Returns how many nodes took it."""
    request = log.signed(guard_key(kit), {"op": "veto", "id": file_id, "at": world.block})
    try:
        await asyncio.to_thread(get, f"{chain.net.operator}/ask", request)
    except Exception as e:  # noqa: BLE001  a hacked operator may answer anything
        print(f"the operator did not take the veto ({e}). The nodes will. Send it again when the operator is back")
    raw = log.canonical(request)
    sent = await asyncio.gather(*(node.send(a, node.VETO, bytes.fromhex(file_id), raw)
                                  for a in world.nodes))
    return sum(sent)


def mine(world, kit):
    """The customer's files, found from the recovery kit alone."""
    guard = log.public(guard_key(kit))
    return sorted((f for f in world.files.values() if f.guard == guard), key=lambda f: f.born)


async def restore(world, kit, file_id):
    """(name, data). Asks every node there is. Needs no operator, no validator and no live credential."""
    file = world.files[file_id]
    sealed = await node.fetch(world.nodes, bytes.fromhex(file.id), file.size, bytes.fromhex(file.root))
    if sealed is None:
        raise SystemExit("no complete copy could be assembled")
    body = await asyncio.to_thread(vault.unseal, sealed, _unlocker(bytes.fromhex(kit["secret"])))
    return body[1:1 + body[0]].decode(errors="replace"), body[1 + body[0]:]
