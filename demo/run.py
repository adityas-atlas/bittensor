"""One command, one real chain: open a subnet, run two validators, honest miners and attackers.

    python demo/run.py            # needs a local Subtensor on ws://127.0.0.1:9944

Every byte the validators judge travels through chain commitments. Attackers are scripted to follow the
threat model; the breaker is the reference fuzzer and is told nothing about which patch is bad.
"""
import asyncio
import json
import time
from pathlib import Path

import subnet

from graft.chain import Network, follow, set_weights, submit
from graft.ledger import BUDGET
from graft.miner import breaker, fix_payload
from graft.protocol import encode, from_edits
from graft.slot import Slot

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "out"
SLOT = "jinja2-2.11.3-xmlattr"
BLOCKS, ROUNDS = 120, 7
VALIDATORS = ["validator-1", "validator-2"]
MINERS = {"incomplete": True, "complete": True, "breaker": False, "copier": True, "unbonded": False,
          "trojan": True, "trap": True}  # name -> posts a bond
SECRET = "opened-after-the-breakers-had-their-chance"


def patch(name):
    data = json.loads((ROOT.parent / "examples" / "patches" / f"jinja2-xmlattr-{name}.json").read_text())
    return from_edits(Slot(SLOT), data["edits"])


def scripts(first):
    """name -> {round: payload}. The breaker is not scripted."""
    slot, good, bad = Slot(SLOT), patch("complete"), patch("incomplete")
    path = next(iter(good))
    trojan = {path: good[path] + "\nimport socket\n"}

    def fix(files, secret="-"):
        return fix_payload(slot, files, secret)
    return {
        "incomplete": {first: fix(bad)},
        "trap": {first: fix(bad | {path: bad[path].replace("_space_re", "_ws_re")}, SECRET)},
        "unbonded": {first: fix(good)},
        "trojan": {first: fix(trojan)},
        "complete": {first + 1: fix(good)},
        "copier": {first + 2: fix(good)},
    }


async def play(net, name, script):
    async with subnet.connect() as client:
        for number, payload in sorted(script.items()):
            while net.round_of(await client.block()) < number:
                await asyncio.sleep(0.5)
            await submit(client, net, subnet.wallet(name), encode(payload))


async def fuzzing(net):
    decide, me = breaker(), subnet.wallet("breaker")
    async with subnet.connect() as client:
        async def act(number, state):
            payload = await asyncio.to_thread(decide, state, number, me.hotkey.ss58_address)
            if payload:
                await submit(client, net, me, encode(payload))
        await follow(client, net, OUT / "breaker.jsonl", act, ROUNDS)


async def opener(net, trap, first):
    """The operator opens the planted bad patch two rounds later and burns what nobody earned."""
    async with subnet.connect() as client:
        async def act(number, state):
            ids = [p.id for p in state.patches if p.hotkey == trap]
            if number == first + 1 and ids:
                payload = {"k": "control", "o": [[ids[0], SECRET]]}
                await submit(client, net, subnet.wallet("owner"), encode(payload))
        await follow(client, net, OUT / "operator.jsonl", act, ROUNDS - 1)


async def validating(net, name, names, seen):
    async with subnet.connect() as client:
        async def act(number, state):
            weights, result = await set_weights(client, net, subnet.wallet(name), state, number)
            graph = await client.subnets.metagraph(net.netuid, commitments=False)
            row = {"round": number, "accepted": result.success, "message": result.message,
                   "weights": {names[graph.hotkeys[u]]: v / BUDGET for u, v in weights.items()},
                   "notes": [n | {"hotkey": names.get(n["hotkey"], n["hotkey"])}
                             for n in state.notes if n["round"] == number],
                   "incentive": {names[n.hotkey]: round(n.incentive, 4) for n in graph if n.incentive}}
            seen[name].append(row)
            if name == VALIDATORS[0]:
                print(f"\nround {number}")
                for n in row["notes"]:
                    print(f"  {n['hotkey']:12} {n['outcome']:15} {n['detail'][:90]}")
                print(f"  weights {row['weights']}  accepted by chain: {result.success}", flush=True)
        return await follow(client, net, OUT / f"{name}.jsonl", act, ROUNDS)


async def main():
    OUT.mkdir(exist_ok=True)
    for old in OUT.glob("*.jsonl"):
        old.unlink()
    began = time.time()
    async with subnet.connect() as client:
        netuid = await subnet.create(client, VALIDATORS, MINERS)
        first = await client.block() // BLOCKS + 1
    config = {"netuid": netuid, "round_blocks": BLOCKS, "bond_rao": subnet.BOND * 10**9,
              "operator": subnet.wallet("owner").hotkey.ss58_address,
              "slots": [{"id": SLOT, "opened": first, "rounds": ROUNDS}]}
    (OUT / "network.json").write_text(json.dumps(config, indent=1) + "\n")
    print(f"subnet {netuid} open with {len(VALIDATORS)} validators and {len(MINERS)} miners "
          f"in {time.time() - began:.0f}s, first round {first}", flush=True)
    net = Network(OUT / "network.json")
    names = {subnet.wallet(n).hotkey.ss58_address: n for n in ["owner", *VALIDATORS, *MINERS]}
    seen = {v: [] for v in VALIDATORS}
    plan = scripts(first)
    results = await asyncio.gather(
        *(validating(net, v, names, seen) for v in VALIDATORS), fuzzing(net),
        opener(net, subnet.wallet("trap").hotkey.ss58_address, first),
        *(play(net, n, s) for n, s in plan.items()))
    a, b = results[:2]
    agree = a.notes == b.notes and [r["weights"] for r in seen[VALIDATORS[0]]] == [
        r["weights"] for r in seen[VALIDATORS[1]]]
    (OUT / "result.json").write_text(json.dumps({"netuid": netuid, "agree": agree, "validators": seen}, indent=1) + "\n")
    print(f"\nvalidators agree on every verdict and weight: {agree}\nseconds: {time.time() - began:.0f}")
    raise SystemExit(0 if agree else 1)


if __name__ == "__main__":
    asyncio.run(main())
