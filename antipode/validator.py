"""Audits every copy from its own anchors, all regions at once, and pays the best ranked miner that delivers."""
import asyncio
import json
import secrets
import traceback
from collections import Counter
from hashlib import sha256
from pathlib import Path

from . import anchor
from .chain import JUDGE
from .log import canonical
from .miner import spread
from .rules import DEPTH, ranking, verdict, weights

TOGETHER = 64  # files timed in one go
STRIKES = 3  # stalls after which a miner is not waited for again this round


class Auditor:
    """`clock(region, targets)` asks this validator's anchor there. It raises if the anchor is down: a
    validator that cannot see must stay silent, not report everyone as missing."""

    def __init__(self, net, clock, asks=anchor.ASKS):
        self.net, self.clock, self.asks = net, clock, asks

    async def _measure(self, jobs):
        """[(file, region, miner, seen)] for [(file, region, miner)]. All anchors start together."""
        async def one(region):
            batch = [j for j in jobs if j[1] == region]
            targets = [[*m.address, m.hotkey, f.id, f.size, f.root, self.asks] for f, _, m in batch]
            return [(*j, seen) for j, seen in zip(batch, await self.clock(region, targets), strict=True)]
        return [x for rows in await asyncio.gather(*map(one, sorted({j[1] for j in jobs}))) for x in rows]

    async def round(self, world):
        """(receipts, weights). The best ranked miner that delivers holds the file."""
        files, stalls, receipts = list(world.files.values()), Counter(), []
        secrets.SystemRandom().shuffle(files)  # nobody can tell which file is asked for next
        for start in range(0, len(files), TOGETHER):
            receipts += await self._batch(world, files[start:start + TOGETHER], stalls)
        receipts.sort(key=lambda r: (r["file"], r["region"]))
        return receipts, weights([(r["hotkey"], world.files[r["file"]].size) for r in receipts if r["hotkey"]],
                                 self.net.pay)

    async def _batch(self, world, files, stalls):
        queue = {(f, r): ranking(f, r, world.miners.values(), world.hashes)[:DEPTH] for f in files for r in self.net.regions}
        refused, held, todo = {k: [] for k in queue}, {}, files
        while todo:
            # Every region of a file is timed at once, again after any change: one copy carried around between
            # audits must not count as several.
            for key in ((f, r) for f in todo for r in self.net.regions):
                while queue[key] and stalls[queue[key][0].hotkey] >= STRIKES:
                    refused[key].append([queue[key].pop(0).hotkey, "stalled too often this round"])
            jobs = [(f, r, queue[f, r][0]) for f in todo for r in self.net.regions if queue[f, r]]
            again = set()
            for file, region, miner, seen in await self._measure(jobs):
                stalls[miner.hotkey] += seen["stuck"]
                if why := verdict(seen, self.net.regions[region]["limit_ms"]):
                    refused[file, region].append([miner.hotkey, why])
                    held.pop((file, region), None)
                    queue[file, region].pop(0)
                    again.add(file)
                else:
                    held[file, region] = miner.hotkey, seen
            todo = [f for f in todo if f in again]
        nobody = None, {"start": 0, "ms": [], "restore": None}
        return [{"file": f.id, "region": r, "hotkey": hotkey, "start": seen["start"], "ms": seen["ms"],
                 "restore": seen["restore"], "refused": refused[f, r]}
                for f, r in queue for hotkey, seen in [held.get((f, r), nobody)]]


def signed_line(wallet, number, block, receipts):
    body = {"round": number, "block": block, "receipts": receipts, "by": wallet.hotkey.ss58_address}
    return json.dumps({**body, "sig": wallet.hotkey.sign(canonical(body)).hex()})


def _append(path, line):
    with open(path, "a") as f:
        f.write(line + "\n")


async def run(chain, wallet, auditor, folder, public, rounds=None, act=lambda *_: None):
    """Each round: audit, publish the signed report, commit its digest, set weights."""
    net, folder, told = chain.net, Path(folder), set()
    number = await chain.client.block() // net.blocks + 1
    last = rounds and number + rounds
    while number != last:
        await chain.wait(number * net.blocks)
        try:
            world = await chain.look(number * net.blocks - 1)
            await spread(world, folder, told)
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
