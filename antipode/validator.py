"""Audits every copy from its own anchors, all regions at once, and pays the best ranked miner that delivers."""
import asyncio
import json
import traceback
from hashlib import sha256
from pathlib import Path

from . import anchor
from .chain import JUDGE
from .log import canonical
from .rules import ranking, verdict, weights

DEPTH = 8  # candidates per file and region
TRIES = 3  # of them audited in full per round


class Auditor:
    """`clock(region, targets)` asks this validator's anchor there. It raises if the anchor is down: a
    validator that cannot see must stay silent, not report everyone as missing."""

    def __init__(self, net, clock, asks=anchor.ASKS):
        self.net, self.clock, self.asks = net, clock, asks

    async def _measure(self, jobs, asks):
        """[(file, region, miner, seen)] for [(file, region, miner)]. All anchors start together."""
        async def one(region):
            batch = [j for j in jobs if j[1] == region]
            targets = [[*m.address, f.id, f.size, f.root, asks] for f, _, m in batch]
            return [(*j, seen) for j, seen in zip(batch, await self.clock(region, targets), strict=True)]
        return [x for rows in await asyncio.gather(*map(one, sorted({j[1] for j in jobs}))) for x in rows]

    async def round(self, world):
        """(receipts, weights). The best ranked miner that delivers holds the file."""
        everyone = [(f, r, m) for f in world.files.values() for r in self.net.regions
                    for m in ranking(f, r, world.miners.values(), world.hashes)[:DEPTH]]
        # One ask each finds who claims to have the file. Only they get the full audit.
        queue, refused, held = {}, {}, {}
        for file, region, miner, seen in await self._measure(everyone, 1):
            if seen["ms"][0] is not None:
                queue.setdefault((file, region), []).append(miner)
            else:
                refused.setdefault((file, region), []).append([miner.hotkey, "does not have it"])
        todo = list(world.files.values())
        for _ in range(TRIES):
            # Every region of a file is timed at once, again after any change: one copy carried around between
            # audits must not count as several.
            jobs = [(f, r, queue[f, r][0]) for f in todo for r in self.net.regions if queue.get((f, r))]
            again = set()
            for file, region, miner, seen in await self._measure(jobs, self.asks):
                if why := verdict(seen, self.net.regions[region]["limit_ms"]):
                    refused.setdefault((file, region), []).append([miner.hotkey, why])
                    held.pop((file, region), None)
                    queue[file, region].pop(0)
                    if queue[file, region]:
                        again.add(file)
                else:
                    held[file, region] = (miner.hotkey, seen)
            todo = [f for f in todo if f in again]
        receipts = []
        for file in world.files.values():
            for region in self.net.regions:
                hotkey, seen = held.get((file, region), (None, {"start": 0, "ms": [], "restore": None}))
                receipts.append({"file": file.id, "region": region, "hotkey": hotkey, **seen,
                                 "refused": refused.get((file, region), [])})
        return receipts, weights([(h, f.size) for (f, _), (h, _) in held.items()], self.net.pay)


def signed_line(wallet, number, block, receipts):
    body = {"round": number, "block": block, "receipts": receipts, "by": wallet.hotkey.ss58_address}
    return json.dumps({**body, "sig": wallet.hotkey.sign(canonical(body)).hex()})


def _append(path, line):
    with open(path, "a") as f:
        f.write(line + "\n")


async def run(chain, wallet, auditor, folder, public, rounds=None, act=lambda *_: None):
    """Each round: audit, publish the signed report, commit its digest, set weights."""
    net, folder = chain.net, Path(folder)
    number = await chain.client.block() // net.blocks + 1
    last = rounds and number + rounds
    while number != last:
        await chain.wait(number * net.blocks)
        try:
            world = await chain.look(number * net.blocks - 1)
            receipts, pay = await auditor.round(world)
            line = signed_line(wallet, number, world.block, receipts)
            _append(folder / "receipts.jsonl", line)
            part = folder / "report.part"
            part.write_text(line)
            part.replace(folder / "report.json")
            await chain.commit(wallet, f"{JUDGE} {public[0]} {public[1]} {sha256(line.encode()).hexdigest()}")
            act(number, receipts, pay, await chain.set_weights(wallet, world.graph, pay))
        except Exception:  # noqa: BLE001  silent for one round, never a guess. The last weights stay
            traceback.print_exc()
        number += 1
