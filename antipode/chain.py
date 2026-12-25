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


class Chain:
    """`trusting`: a customer who only wants their files back, see _any_log."""

    def __init__(self, client, net, reader=None, trusting=False):
        self.client, self.net, self.reader, self.trusting = client, net, reader or log.Reader(), trusting
        self.hashes = {}

    async def commit(self, wallet, text):
        call = bt.SetChannelCommitment(netuid=self.net.netuid, channel=0, data=text)
        (await self.client.execute(call, wallet)).raise_for_failure()

    async def wait(self, block):
        while (now := await self.client.block()) < block:
            await asyncio.sleep(min(6, max(0.1, (block - now) * 0.1)))
        return now

    async def _said(self, view, hotkey, tag=TAG):
        c = await view.read("channel_commitment", netuid=self.net.netuid, channel=0, hotkey_ss58=hotkey)
        words = c.data.split() if c and isinstance(c.data, str) else []
        return (words[1:], c.block) if words[:1] == [tag] else ([], 0)

    async def _hash(self, block):
        if block not in self.hashes:
            # Headers outlive pruned state, so this works on ordinary nodes. The public API has no such read.
            self.hashes[block] = await self.client._substrate.block_hash(block)
        return self.hashes[block]

    async def head(self, view, graph):
        words, block = await self._said(view, graph.owner_hotkey)
        return (int(words[0]), words[1], block) if len(words) == 2 else (0, "", 0)

    async def _read_log(self, on_chain, at, miners):
        """From the operator, or from any miner if the operator is gone. The chain says which copy is true."""
        try:
            return self.reader.update(await asyncio.to_thread(get, f"{self.net.operator}/log"), on_chain, at)
        except OSError as e:
            print(f"operator unreachable, asking the miners for the file list: {e}", file=sys.stderr)
        for m in miners.values():
            try:
                if paper := await node.paper(m.address, node.LOG):
                    return self.reader.update(json.loads(paper)[0], on_chain, at)
            except (log.BadLog, KeyError, TypeError, ValueError):
                continue
        if not self.reader.entries and not self.trusting:
            raise ConnectionError("nobody has the newest file list, and this node has never seen one")
        print("nobody has the newest list, continuing with an older one", file=sys.stderr)
        if self.trusting:
            await self._any_log(miners)

    async def _any_log(self, miners):
        """For a customer: the longest list any miner has. An old or false list can hide files, never fake them,
        because each byte is checked against the customer's own key."""
        for m in miners.values():
            try:
                entries = json.loads(await node.paper(m.address, node.LOG) or b"[[]]")[0]
                log.replay(entries)
                if len(entries) > len(self.reader.entries):
                    self.reader.entries = entries
            except (log.BadLog, KeyError, TypeError, ValueError, IndexError):
                continue

    async def look(self, block=None):
        """Everything the rules need, as of one block, so that validators agree."""
        block = block or await self.client.block() - 1
        view = await self.client.at(block)
        graph = await view.subnets.metagraph(self.net.netuid, commitments=False)
        neurons = [n for n in graph if n.hotkey != graph.owner_hotkey]
        said = await asyncio.gather(*(self._said(view, n.hotkey) for n in neurons))
        miners = {}
        for n, (words, at) in zip(neurons, said, strict=True):
            if len(words) == 3 and words[0] in self.net.regions and (address := self.net.address(*words[1:])):
                miners[n.hotkey] = Miner(n.hotkey, words[0], address, max(at, n.block_at_registration))
        count, head, at = await self.head(view, graph)
        if count > len(self.reader.entries):
            await self._read_log((count, head), at, miners)
        files = self.reader.files(block)
        # A pairing is drawn one block after both sides exist. Until then it does not take part.
        files = {i: f for i, f in files.items() if f.born + 1 <= block}
        miners = {h: m for h, m in miners.items() if m.joined + 1 <= block}
        needed = {drawn_at(f, m) for f in files.values() for m in miners.values()}
        hashes = dict(zip(needed, await asyncio.gather(*(self._hash(b) for b in needed)), strict=True))
        return World(block, miners, files, hashes, graph)

    async def everyone(self, world):
        """Addresses of all miners and validators, for a message that must reach whoever is left."""
        view = await self.client.at(world.block)
        said = await asyncio.gather(*(self._said(view, n.hotkey, JUDGE) for n in world.graph if n.validator_permit))
        judges = [self.net.address(*words[:2]) for words, _ in said if len(words) == 3]
        return [m.address for m in world.miners.values()] + [a for a in judges if a]

    async def reports(self, world):
        """[(stake, round, {(file, hotkey) refused})]: every validator's last report that matches its digest on chain."""
        view = await self.client.at(world.block)

        async def one(n):
            words, _ = await self._said(view, n.hotkey, JUDGE)
            if len(words) != 3 or not (address := self.net.address(*words[:2])):
                return None
            paper = await node.paper(address, node.REPORT)
            if not paper or sha256(paper).hexdigest() != words[2]:
                return None
            try:
                report = json.loads(paper)
                return n.total_stake.rao, int(report["round"]), {
                    (str(r["file"]), str(hotkey)) for r in report["receipts"] for hotkey, _ in r["refused"]}
            except (KeyError, TypeError, ValueError):
                return None  # a broken validator is ignored, not obeyed
        judges = [n for n in world.graph if n.validator_permit]
        return [r for r in await asyncio.gather(*map(one, judges)) if r]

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
