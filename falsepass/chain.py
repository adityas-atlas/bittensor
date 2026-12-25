"""The only module that talks to Subtensor. Reads are pinned to one block so validators agree."""
import asyncio
import json
from dataclasses import asdict
from pathlib import Path

import bittensor as bt

from .job import Job
from .ledger import BUDGET, Term
from .protocol import CHUNKS, State, Submission, commitment, encode

TAG = "fp1"


class Network:
    """Public parameters. Every participant must load the same file."""

    def __init__(self, path):
        cfg = json.loads(Path(path).read_text())
        self.netuid, self.blocks = cfg["netuid"], cfg["round_blocks"]
        self.terms = [Term(**t) for t in cfg["jobs"]]

    def state(self):
        return State({t.id: Job(t.id) for t in self.terms}, self.terms)

    def round_of(self, block):
        return block // self.blocks

    def reveal_block(self, number):
        return number * self.blocks + self.blocks // 2

    def end_block(self, number):
        return (number + 1) * self.blocks


async def wait(client, block):
    while (now := await client.block()) < block:
        await asyncio.sleep(min(6, max(0.1, (block - now) * 0.1)))


async def _put(client, net, wallet, channel, text):
    result = await client.execute(bt.SetChannelCommitment(netuid=net.netuid, channel=channel, data=text), wallet)
    result.raise_for_failure()


async def submit(client, net, wallet, parts):
    """Commit in the first half of a round, publish in the second half. Returns the round."""
    now = await client.block()
    number = net.round_of(now)
    if now >= number * net.blocks + net.blocks // 4:  # too late to be sure of landing in the first half
        number += 1
        await wait(client, number * net.blocks)
    digest = commitment(wallet.hotkey.ss58_address, parts)
    await _put(client, net, wallet, 0, f"{TAG} {digest}")
    await wait(client, net.reveal_block(number) + 1)
    for i, part in enumerate(parts, 1):
        await _put(client, net, wallet, i, f"{len(parts)} {part}")
    return number


async def _get(view, net, hotkey, channel):
    c = await view.read("channel_commitment", netuid=net.netuid, channel=channel, hotkey_ss58=hotkey)
    return (c.data, c.block) if c else (None, 0)


async def _read_one(view, net, number, hotkey):
    text, block = await _get(view, net, hotkey, 0)
    start, middle, end = number * net.blocks, net.reveal_block(number), net.end_block(number)
    if not isinstance(text, str) or not text.startswith(TAG + " ") or not start <= block < middle:
        return None
    parts, count = [], 1
    while len(parts) < count:
        chunk, at = await _get(view, net, hotkey, len(parts) + 1)
        if not isinstance(chunk, str) or not middle <= at < end:
            return None
        head, _, body = chunk.partition(" ")
        if not head.isdecimal() or not 0 < int(head) <= CHUNKS or (parts and int(head) != count):
            return None
        count = int(head)
        parts.append(body)
    if commitment(hotkey, parts) != text.split(" ", 1)[1]:
        return None
    return Submission(number, hotkey, block, tuple(parts))


async def read_round(client, net, number):
    """Every valid opening of one round, as seen at its last block."""
    view = await client.at(net.end_block(number) - 1)
    graph = await view.subnets.metagraph(net.netuid, commitments=False)
    found = []
    for n in graph:
        s = await _read_one(view, net, number, n.hotkey)
        if s:
            found.append(s)
    return found


def to_uids(pay, hotkeys, owner_hotkey):
    """Unearned budget goes to the owner UID, whose miner emission the chain burns."""
    uid = {h: i for i, h in enumerate(hotkeys)}
    weights = {uid[h]: v for h, v in pay.items() if h in uid}
    burn = BUDGET - sum(weights.values())
    weights[uid[owner_hotkey]] = weights.get(uid[owner_hotkey], 0) + burn
    return {k: v for k, v in weights.items() if v}


def save(path, number, submissions):
    """One line per round, empty rounds included, so a restart knows where it stopped."""
    with open(path, "a") as f:
        f.write(json.dumps({"round": number, "submissions": [asdict(s) for s in submissions]}) + "\n")


def load(path):
    if not Path(path).exists():
        return []
    rows = [json.loads(line) for line in Path(path).read_text().splitlines()]
    return [(r["round"], [Submission(**{**s, "parts": tuple(s["parts"])}) for s in r["submissions"]]) for r in rows]


def replay(net, evidence):
    """Rebuild all state from public evidence."""
    state = net.state()
    for number, submissions in evidence:
        state.play(number, submissions)
    return state


async def follow(client, net, log, act, rounds=None):
    """Judge every finished round, then call act(number, state). Miners and validators run the same loop.

    Everyone starts at the first round any job was open. Starting later would miss proofs that later claims
    are judged against, and two honest validators would disagree. Rounds older than the node's pruning window
    need an archive endpoint, and without one this fails instead of guessing.
    """
    evidence, first = load(log), min(t.opened for t in net.terms)
    if evidence and evidence[0][0] != first:
        raise SystemExit(f"{log} starts at round {evidence[0][0]}, but the first job opened in round {first}")
    state = await asyncio.to_thread(replay, net, evidence)
    number = evidence[-1][0] + 1 if evidence else first
    last = None if rounds is None else number + rounds
    while number != last:
        await wait(client, net.end_block(number))
        fresh = await read_round(client, net, number)
        await asyncio.to_thread(state.play, number, fresh)
        save(log, number, fresh)
        await act(number, state)
        number += 1
    return state


async def mine(client, net, wallet, log, decide, rounds=None, report=lambda *_: None):
    """Follow the subnet and submit whatever `decide(state, next round, hotkey)` returns."""
    pending = -1  # deciding again before the last claim is judged would only repeat it

    async def act(number, state):
        nonlocal pending
        if number < pending:
            return
        payload = await asyncio.to_thread(decide, state, number + 1, wallet.hotkey.ss58_address)
        if payload:
            pending = await submit(client, net, wallet, encode(payload))
        report(number, pending if payload else None, payload)
    await follow(client, net, log, act, rounds)


async def set_weights(client, net, wallet, state, number):
    graph = await client.subnets.metagraph(net.netuid, commitments=False)
    weights = to_uids(state.weights(number), graph.hotkeys, graph.owner_hotkey)
    return weights, await client.execute(bt.SetWeights(netuid=net.netuid, weights=weights), wallet)
