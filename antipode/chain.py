"""The only module that talks to Subtensor."""
import asyncio
import ipaddress
import json
import sys
import urllib.request
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

import bittensor as bt

from . import log, node, proof
from .rules import BUDGET, Miner, drawn_at

TAG, JUDGE = "ap1", "apv"  # what a commitment starts with: miners and the operator, validators


class Network:
    """Public parameters. Everyone loads the same file."""

    def __init__(self, path):
        cfg = json.loads(Path(path).read_text())
        self.netuid, self.blocks, self.operator = cfg["netuid"], cfg["round_blocks"], cfg["operator"]
        self.pay, self.regions = cfg["pay_per_mib"], cfg["regions"]
        self.local = cfg.get("local", False)  # demo only: allow private addresses
        names = sorted(self.regions)
        for i, a in enumerate(names):
            for b in names[i + 1:]:
                a_, b_ = self.regions[a], self.regions[b]
                if proof.gap(a_["at"], a_["limit_ms"], b_["at"], b_["limit_ms"]) <= 0:
                    raise SystemExit(f"{a} and {b} are too close for their limits: one copy could serve both")

    def address(self, host, port):
        """A public IP and port, or None. Validators must not be sent to someone's internal network."""
        try:
            ip, port = ipaddress.ip_address(host), int(port)
        except ValueError:
            return None
        return (str(ip), port) if (ip.is_global or self.local) and 0 < port < 65536 else None


@dataclass
class World:
    block: int
    miners: dict  # hotkey -> Miner
    files: dict  # id -> log.File, living ones only
    hashes: dict
    graph: object
    judges: list  # [(stake, address, digest of the last report)] of the validators
    nodes: list  # address of everyone who may hold a file, a paper or a veto, newcomers included
    unconfirmed: frozenset = frozenset()  # files a customer sees without the word of the chain


class Chain:
    """`rescue`: a customer who wants their files back, whatever the operator does. See _salvage."""

    def __init__(self, client, net, reader=None, rescue=False):
        self.client, self.net, self.reader, self.rescue = client, net, reader or log.Reader(), rescue
        self.hashes = {}

    async def commit(self, wallet, text):
        call = bt.SetChannelCommitment(netuid=self.net.netuid, channel=0, data=text)
        (await self.client.execute(call, wallet)).raise_for_failure()

    async def wait(self, block):
        while (now := await self.client.block()) < block:
            await asyncio.sleep(min(6, max(0.1, (block - now) * 0.1)))
        return now

    async def said(self, view, hotkey):
        """(tag, words, block) of the last commitment of this hotkey."""
        c = await view.read("channel_commitment", netuid=self.net.netuid, channel=0, hotkey_ss58=hotkey)
        words = c.data.split() if c and isinstance(c.data, str) else []
        return (words[0], words[1:], c.block) if words else ("", [], 0)

    async def _hash(self, block):
        if block not in self.hashes:
            # Headers outlive pruned state, so this works on ordinary nodes. The public API has no such read.
            self.hashes[block] = await self.client._substrate.block_hash(block)
        return self.hashes[block]

    async def head(self, view, graph):
        """(number of entries, hash, block of the commitment). Nonsense counts as an empty log."""
        tag, words, block = await self.said(view, graph.owner_hotkey)
        fine = tag == TAG and len(words) == 2 and words[0].isdecimal() and len(words[0]) < 10
        return (int(words[0]), words[1], block) if fine else (0, "", 0)

    async def _papers(self, addresses):
        """The operator's log first, then every node's, as they arrive. Hostile ones are only skipped."""
        async def fetched(address):
            try:
                if not address:
                    return await asyncio.to_thread(get, f"{self.net.operator}/log")
                raw = await node.paper(address, node.LOG)
                return json.loads(raw)[0] if raw else None  # nothing there, or nobody
            except Exception as e:  # noqa: BLE001  whatever a stranger sends must not stop us
                print(f"a source of the file list failed: {type(e).__name__} {str(e)[:80]}", file=sys.stderr)
        sources = (fetched(a) for a in [None, *addresses])
        for one in asyncio.as_completed(list(sources), timeout=60) if self.rescue else sources:
            try:
                yield await one
            except TimeoutError:
                return

    async def _follow(self, head, committed, now, addresses):
        """From the operator, or from any node if the operator is gone. The chain says which copy is true."""
        papers = self._papers(addresses)
        async for entries in papers:
            if entries is None:
                continue
            try:
                self.reader.update(entries, head, committed, now)
                return await papers.aclose()
            except log.BadLog as e:
                print(f"refused a file list: {e}", file=sys.stderr)
        if not self.reader.entries:
            raise ConnectionError("nobody has the newest file list, and this node has never seen one")
        print("nobody has the newest file list, keeping the last good one", file=sys.stderr)

    async def _salvage(self, addresses):
        """{id: File} from every list anybody has, true or not. A store entry proves itself: its id is the hash of
        its content, and only the recovery kit opens the bytes. So a false list can hide nothing and fake nothing."""
        files = {}
        async for entries in self._papers(addresses):
            for entry in entries if type(entries) is list else ():
                try:
                    if entry["ask"]["op"] == "store":
                        file = log.file_in(entry)
                        files.setdefault(file.id, file)
                except (log.BadLog, KeyError, TypeError):
                    continue
        return files

    async def look(self, block=None):
        """Everything the rules need, as of one block, so that validators agree."""
        block = block or await self.client.block() - 1
        view = await self.client.at(block)
        graph = await view.subnets.metagraph(self.net.netuid, commitments=False)
        said = await asyncio.gather(*(self.said(view, n.hotkey) for n in graph))
        miners, judges = {}, []
        for n, (tag, words, at) in zip(graph, said, strict=True):
            if len(words) != 3:
                continue
            if tag == TAG and n.hotkey != graph.owner_hotkey and words[0] in self.net.regions:
                if address := self.net.address(*words[1:]):
                    miners[n.hotkey] = Miner(n.hotkey, words[0], address, max(at, n.block_at_registration))
            elif tag == JUDGE and n.validator_permit and (address := self.net.address(*words[:2])):
                judges.append((n.total_stake.rao, address, words[2]))
        nodes = sorted({m.address for m in miners.values()} | {address for _, address, _ in judges})
        world = World(block, miners, {}, {}, graph, judges, nodes)
        count, head, at = await self.head(view, graph)
        try:
            if count > len(self.reader.entries):
                await self._follow((count, head), at, block, world.nodes)
        except ConnectionError:
            if not self.rescue:
                raise
        # A pairing is drawn one block after both sides exist. Until then it does not take part.
        world.files = {i: f for i, f in self.reader.files(block).items() if f.born + 1 <= block}
        world.miners = {h: m for h, m in miners.items() if m.joined + 1 <= block}
        if self.rescue:
            more = await self._salvage(world.nodes)
            world.unconfirmed = frozenset(more.keys() - world.files.keys())
            world.files = more | world.files
        needed = {drawn_at(f, m) for f in world.files.values() for m in world.miners.values()}
        needed = {b for b in needed if b <= block}
        world.hashes = dict(zip(needed, await asyncio.gather(*map(self._hash, needed)), strict=True))
        return world

    async def reports(self, world):
        """[(stake, round, {(file, hotkey) refused})]: every validator's last report that matches its digest on chain."""
        async def one(stake, address, digest):
            paper = await node.paper(address, node.REPORT)
            if not paper or sha256(paper).hexdigest() != digest:
                return None
            try:
                report = json.loads(paper)
                return stake, int(report["round"]), {
                    (str(r["file"]), str(hotkey)) for r in report["receipts"] for hotkey, _ in r["refused"]}
            except Exception:  # noqa: BLE001  a broken validator is ignored, not obeyed
                return None
        return [r for r in await asyncio.gather(*(one(*j) for j in world.judges)) if r]

    async def set_weights(self, wallet, graph, pay):
        """What nobody earned goes to the owner's UID, whose miner emission the chain burns."""
        uid = {h: i for i, h in enumerate(graph.hotkeys)}
        shares = {uid[h]: v for h, v in pay.items() if h in uid}
        owner = uid[graph.owner_hotkey]
        shares[owner] = shares.get(owner, 0) + BUDGET - sum(shares.values())
        call = bt.SetWeights(netuid=self.net.netuid, weights={k: v for k, v in shares.items() if v})
        return await self.client.execute(call, wallet)


def get(url, body=None):
    data = json.dumps(body).encode() if body is not None else None
    with urllib.request.urlopen(urllib.request.Request(url, data), timeout=30) as r:
        return json.loads(r.read(1 << 28))
