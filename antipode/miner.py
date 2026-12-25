"""Keeps the files the draw assigns to it, and stands in when validators refuse the miners above it."""
import asyncio
import json
import multiprocessing
import signal
import traceback
from pathlib import Path

from . import log, node
from .chain import TAG
from .rules import KEEP, ranking


def _serving(folder, host, port, kind):
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    store, wanted = kind(folder), Path(folder) / "wanted.json"

    def want(file_id):
        entry = json.loads(wanted.read_text()).get(file_id.hex()) if wanted.exists() else None
        return entry and (entry[0], bytes.fromhex(entry[1]))

    def veto(file_id, raw):
        guards = store.folder / "guards.json"
        try:
            request = json.loads(raw)
            if request["op"] != "veto" or request["id"] != file_id.hex():
                return False
            log.check(request, json.loads(guards.read_text())[file_id.hex()])
        except (OSError, ValueError, KeyError, TypeError, log.BadLog):
            return False
        log.write(store.folder / f"veto-{file_id.hex()}.json", request)
        return True

    async def forever():
        async with await node.serve(store, want, host, port, veto) as server:
            await server.serve_forever()
    asyncio.run(forever())


def start_node(folder, host, port, kind=node.Store):
    """A process of its own: decoding chain data would otherwise make answers late."""
    process = multiprocessing.get_context("spawn").Process(target=_serving, args=(str(folder), host, port, kind),
                                                          daemon=True)
    process.start()
    return process


RETRY = 12  # seconds


class Keeper:
    def __init__(self, folder, hotkey, net):
        self.folder, self.hotkey, self.net = Path(folder), hotkey, net
        self.store, self.report = node.Store(folder), lambda *_: None
        self.round, self.failing, self.until = 0, {}, {}

    def hear(self, reports):
        """Count, per file and miner, for how many rounds in a row most of the stake refused it."""
        newest = max((number for _, number, _ in reports), default=0)
        if newest <= self.round:
            return
        self.round, against, total = newest, {}, 0
        for stake, number, refused in reports:
            if number == newest:
                total += stake
                for pair in refused:
                    against[pair] = against.get(pair, 0) + stake
        self.failing = {k: self.failing.get(k, 0) + 1 for k, stake in against.items() if 2 * stake > total}

    def is_mine(self, file, world, region):
        """First in line, or everyone above keeps failing. The second waits one round, the third two and so on,
        so that one stand-in steps forward and not all of them."""
        order = [m.hotkey for m in ranking(file, region, world.miners.values(), world.hashes)]
        above = order[:order.index(self.hotkey)]
        if all(self.failing.get((file.id, h), 0) >= len(above) for h in above):
            self.until[file.id] = self.round + KEEP
        return not above or self.until.get(file.id, 0) > self.round

    async def look(self, world):
        """One pass: decide, publish what uploads we accept, fetch what is missing, drop what is not ours."""
        me = world.miners.get(self.hotkey)
        if not me:
            return
        mine = [f for f in world.files.values() if self.is_mine(f, world, me.region)]
        log.write(self.folder / "wanted.json", {f.id: [f.size, f.root] for f in mine})
        have = {i.hex() for i in self.store.ids()}
        for file in (f for f in mine if f.id not in have):
            others = [m.address for region in self.net.regions
                      for m in ranking(file, region, world.miners.values(), world.hashes) if m.hotkey != self.hotkey]
            file_id, root = bytes.fromhex(file.id), bytes.fromhex(file.root)
            data = await node.fetch(others, file_id, file.size, root)
            if data and await asyncio.to_thread(self.store.put, file_id, data, root):
                self.report("copied", file.id)
        for file_id in have - {f.id for f in mine}:
            self.store.drop(bytes.fromhex(file_id))
            self.report("dropped", file_id)


async def run(chain, wallet, keeper, region, address, every):
    await chain.commit(wallet, f"{TAG} {region} {address[0]} {address[1]}")
    while True:
        try:
            world = await chain.look()
            keeper.hear(await chain.reports(world))
            await keeper.look(world)
            await chain.wait(await chain.client.block() + every)
        except Exception:  # noqa: BLE001  the node next door keeps serving, so report it and try again
            traceback.print_exc()
            await asyncio.sleep(RETRY)
