"""One machine of the demo, as its own process: python demo/actor.py <role> <name>. Settings: demo/out/world.json."""
import asyncio
import json
import sys
from functools import partial
from pathlib import Path

import earth

from antipode import anchor, node

OUT = Path(__file__).resolve().parent / "out"


class Hostage(node.Store):
    """Proves every piece, then refuses to hand the file over."""
    def answer(self, file_id, index, level=0):
        return b"" if level else super().answer(file_id, index)


class Forgetful(node.Store):
    """Keeps the hashes and throws a third of the data away."""
    def put(self, file_id, data, root):
        if kept := super().put(file_id, data, root):
            third = len(data) // 3
            with open(self._path(file_id), "r+b") as f:
                f.write(bytes(third))
        return kept


def subnet_hotkey(name):
    import subnet
    return subnet.wallet(name).hotkey


async def gates(world):
    where = {ip: place for ip, place in world["where"].items()}
    servers = [await earth.gate(*g, where) for g in world["gates"]]
    await asyncio.gather(*(s.serve_forever() for s in servers))


async def relay(world, me):
    """Stands where the miner claims to be and forwards to the disk, which is somewhere else."""
    async def handle(reader, writer):
        try:
            r, w = await asyncio.open_connection("127.0.0.1", me["disk"], local_addr=(me["ip"], 0))
        except OSError:
            return writer.close()

        async def pipe(a, b):
            while data := await a.read(1 << 16):
                b.write(data)
            b.close()
        await asyncio.gather(pipe(reader, w), pipe(r, writer), return_exceptions=True)
    async with await asyncio.start_server(handle, "127.0.0.1", me["relay"]) as s:
        await s.serve_forever()


async def with_chain(folder, use):
    import subnet

    from antipode.chain import Chain, Network
    from antipode.log import Reader
    folder.mkdir(parents=True, exist_ok=True)
    async with subnet.connect() as c:
        await use(Chain(c, Network(OUT / "network.json"), Reader(folder / "log.json")))


async def main(role, name):
    world = json.loads((OUT / "world.json").read_text())
    if role == "gates":
        return await gates(world)
    me = world[role][name]
    node.Link.source = me.get("ip")
    if role == "anchor":
        async with await anchor.serve(b"demo", "127.0.0.1", me["port"]) as s:
            return await s.serve_forever()
    import subnet
    wallet, folder = subnet.wallet(name), OUT / name
    if role == "miner":
        from antipode import miner
        kind = {"hostage": Hostage, "forgetful": Forgetful}.get(name, node.Store)
        miner.start_node(folder, "127.0.0.1", me["inner"], kind, partial(subnet_hotkey, name))
        forward = asyncio.create_task(relay(world, me)) if "relay" in me else None

        async def use(chain):
            keeper = miner.Keeper(folder, wallet.hotkey.ss58_address, chain.net)
            keeper.store = kind(folder)
            await miner.run(chain, wallet, keeper, me["region"], ("127.0.0.1", me["gate"]), 12)
        await with_chain(folder, use)
        del forward
    elif role == "operator":
        from antipode import desk

        async def use(chain):
            counter = desk.Desk(folder, OUT / "customers.json")
            desk.serve(counter, "127.0.0.1", me["port"])
            await desk.run(chain, wallet, counter)
        await with_chain(folder, use)
    elif role == "validator":
        from antipode import miner, validator
        miner.start_node(folder, "127.0.0.1", me["port"])
        ports = me["anchors"]

        async def clock(region, targets):
            return await anchor.remote(("127.0.0.1", ports[region]), b"demo", targets)

        def act(number, found, pay, result):
            with open(folder / "rounds.jsonl", "a") as f:
                f.write(json.dumps({"round": number, "pay": pay, "accepted": result.success,
                                    "found": [[r["file"], r["region"], r["hotkey"], r["refused"]] for r in found]}) + "\n")

        async def use(chain):
            await validator.run(chain, wallet, validator.Auditor(chain.net, clock), folder,
                                ("127.0.0.1", me["port"]), act=act)
        await with_chain(folder, use)


if __name__ == "__main__":
    asyncio.run(main(*sys.argv[1:], *[""] * (3 - len(sys.argv))))
