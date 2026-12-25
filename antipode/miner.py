"""Keeps the files the draw assigns to it, and stands in when validators refuse the miners above it."""
import asyncio
import json
import multiprocessing
import resource
import signal
import traceback
from pathlib import Path

from . import anchor, log, node
from .chain import TAG
from .rules import KEEP, ranking, verdict


def _serving(folder, host, port, kind, hotkey):
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    limit = resource.getrlimit(resource.RLIMIT_NOFILE)[1]
    resource.setrlimit(resource.RLIMIT_NOFILE, (limit, limit))
    store, wanted = kind(folder), Path(folder) / "wanted.json"

    def want(file_id):
        entry = json.loads(wanted.read_text()).get(file_id.hex()) if wanted.exists() else None
        return entry and (entry[0], bytes.fromhex(entry[1]), entry[2])

    def veto(file_id, raw):
        """Keep it if the file's guard signed it, and it is newer than what we have."""
        path = store.folder / f"veto-{file_id.hex()}.json"
        try:
            request = json.loads(raw)
            if request["op"] != "veto" or request["id"] != file_id.hex() or type(request["at"]) is not int:
                return False
            log.check(request, json.loads((store.folder / "guards.json").read_text())[file_id.hex()])
            if not path.exists() or json.loads(path.read_text())["at"] < request["at"]:
                log.write(path, request)
            return True
        except (OSError, ValueError, KeyError, TypeError, RecursionError, log.BadLog):
            return False

    async def forever():
        async with await node.serve(store, want, host, port, veto, hotkey and hotkey()) as server:
            await server.serve_forever()
    asyncio.run(forever())


def start_node(folder, host, port, kind=node.Store, hotkey=None):
    """A process of its own: decoding chain data would otherwise make answers late. `hotkey` returns the keypair,
    which cannot travel between processes itself."""
    process = multiprocessing.get_context("spawn").Process(target=_serving, args=(str(folder), host, port, kind, hotkey),
                                                          daemon=True)
    process.start()
    return process


async def spread(world, folder, told):
    """Pass on every direct veto once, so that one node is enough to reach them all."""
    for path in Path(folder).glob("veto-*.json"):
        if (raw := path.read_bytes()) not in told:
            told.add(raw)
            file_id = bytes.fromhex(json.loads(raw)["id"])
            await asyncio.gather(*(node.send(a, node.VETO, file_id, raw) for a in world.nodes))


RETRY = 12  # seconds


class Keeper:
    def __init__(self, folder, hotkey, net):
        self.folder, self.hotkey, self.net = Path(folder), hotkey, net
        self.store, self.report = node.Store(folder), lambda *_: None
        self.round, self.failing, self.until, self.ended = 0, {}, {}, {}

    def hear(self, reports, now):
        """Count, per file and miner, for how many rounds in a row most of the active stake refused it. The round
        comes from the chain: a report from the future, or an early one, must not outvote the others."""
        self.round = now
        reports = [r for r in reports if now - 1 <= r[1] <= now]
        total, against = sum(stake for stake, *_ in reports), {}
        for stake, _, refused in reports:
            for pair in refused:
                against[pair] = against.get(pair, 0) + stake
        for pair, stake in against.items():
            last, times = self.failing.get(pair, (0, 0))
            if 2 * stake > total and last != now:
                self.failing[pair] = now, times + 1 if last == now - 1 else 1
        self.failing = {p: (last, times) for p, (last, times) in self.failing.items() if last >= now - 1}

    def is_mine(self, file, world, region):
        """First in line, or everyone above keeps failing. The second waits one round, the third two and so on,
        so that one stand-in steps forward and not all of them."""
        order = [m.hotkey for m in ranking(file, region, world.miners.values(), world.hashes)]
        above = order[:order.index(self.hotkey)]
        if all(self.failing.get((file.id, h), (0, 0))[1] >= len(above) for h in above):
            self.until[file.id] = self.round + KEEP
        return not above or self.until.get(file.id, 0) > self.round

    async def _others_have(self, file, world, region):
        """Does a better ranked miner really give this file back? Only then may we let go of it."""
        for m in ranking(file, region, world.miners.values(), world.hashes):
            if m.hotkey == self.hotkey:
                return False
            seen = await anchor.measure(m.address, m.hotkey, bytes.fromhex(file.id), file.size, bytes.fromhex(file.root))
            if verdict(seen, self.net.regions[region]["limit_ms"] * 2) is None:  # we are not where the anchor is
                return True
        return False

    async def look(self, world):
        """One pass: decide, publish what uploads we accept, fetch what is missing, drop what is not ours."""
        me = world.miners.get(self.hotkey)
        if not me:
            return
        mine = [f for f in world.files.values() if self.is_mine(f, world, me.region)]
        log.write(self.folder / "wanted.json", {f.id: [f.size, f.root, f.owner] for f in mine})
        have = {i.hex() for i in self.store.ids()}
        for file in (f for f in mine if f.id not in have):
            others = [m.address for region in self.net.regions
                      for m in ranking(file, region, world.miners.values(), world.hashes) if m.hotkey != self.hotkey]
            file_id, root = bytes.fromhex(file.id), bytes.fromhex(file.root)
            data = await node.fetch(others, file_id, file.size, root)
            if data and await asyncio.to_thread(self.store.put, file_id, data, root):
                self.report("copied", file.id)
        for file_id in have - {f.id for f in mine}:
            file = world.files.get(file_id)
            if not file:  # its time is over, but the audit of this round may still be on its way
                over = self.ended.setdefault(file_id, self.round) < self.round
            else:
                over = await self._others_have(file, world, me.region)
            if over:
                self.ended.pop(file_id, None)
                self.store.drop(bytes.fromhex(file_id))
                self.report("dropped", file_id)


async def run(chain, wallet, keeper, region, address, every):
    text, told = f"{TAG} {region} {address[0]} {address[1]}", set()
    tag, words, _ = await chain.said(await chain.client.at(await chain.client.block()), wallet.hotkey.ss58_address)
    if " ".join([tag, *words]) != text:  # saying it again would make us a newcomer, behind everyone else
        await chain.commit(wallet, text)
    while True:
        try:
            world = await chain.look()
            await spread(world, keeper.folder, told)
            keeper.hear(await chain.reports(world), world.block // chain.net.blocks)
            await keeper.look(world)
            await chain.wait(await chain.client.block() + every)
        except Exception:  # noqa: BLE001  the node next door keeps serving, so report it and try again
            traceback.print_exc()
            await asyncio.sleep(RETRY)
