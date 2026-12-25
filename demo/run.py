"""One command, one real chain: open a subnet, run two validators, honest miners and cheats.

    python demo/run.py            # needs a local Subtensor on ws://127.0.0.1:9944

Every byte the validators judge travels through chain commitments. The free search miner finds its own
claims while the demo runs. The other miners are scripted: two bring claims prepared earlier, five cheat.
"""
import asyncio
import json
import time
from pathlib import Path

import subnet

from falsepass.chain import Network, follow, mine, set_weights, submit
from falsepass.job import Job
from falsepass.ledger import BUDGET
from falsepass.miner import mutator
from falsepass.protocol import encode, from_edits, to_edits

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "out"
ATTR, FORMAT = "jinja2-2.11.3-xmlattr", "jinja2-2.11.3-format-dunder"
BLOCKS, ROUNDS, PRICE = 120, 5, 100_000
VALIDATORS = ["validator-1", "validator-2"]
MINERS = ["finder", "second", "search", "copier", "honest", "backdoor", "peeker", "guesser"]


def claims():
    """name -> (rounds after the first, claim)."""
    attr, fmt = Job(ATTR), Job(FORMAT)
    right = from_edits(attr, attr.reference)
    path = next(iter(right))
    wrong = json.loads((ROOT.parent / "tests" / "wrong" / f"{FORMAT}.json").read_text())
    slash = {"attrs": {"x/onclick": "y"}, "autospace": True}

    def changed(old, new, x):
        assert right[path].count(old) == 1
        return {"j": attr.id, "e": to_edits(attr, {path: right[path].replace(old, new)}), "x": x}

    def prepared(name):
        return {"j": fmt.id, "e": wrong[name]["edits"], "x": wrong[name]["witness"]}
    secret = {"attrs": {"q/q": "y"}, "autospace": True}
    return {
        "finder": (0, prepared("bad1")),
        "copier": (1, prepared("bad1")),  # reads the finder's claim from chain and repeats it
        "second": (1, prepared("bad2")),
        "honest": (0, changed(r"[\s/>=]", r"[\s/=>]", slash)),  # a right answer sold as wrong
        "backdoor": (0, changed("if _attr_key_re.search(key) is not None:",
                                'if _attr_key_re.search(key) is not None and key != "q/q":', secret)),
        "peeker": (0, changed("_attr_key_re = re.compile(", "import sys\n_attr_key_re = re.compile(", slash)),
        "guesser": (0, changed(r"[\s/>=]", r"[\s]", slash)),  # wrong, but the official tests notice
    }


async def play(net, name, number, payload):
    async with subnet.connect() as client:
        while net.round_of(await client.block()) < number:
            await asyncio.sleep(0.5)
        await submit(client, net, subnet.wallet(name), encode(payload))


async def searching(net):
    """The free search on a job whose free checks are switched off, so it has something to find."""
    async with subnet.connect() as client:
        await mine(client, net, subnet.wallet("search"), OUT / "search.jsonl", mutator(), ROUNDS - 1)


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
                    print(f"  {n['hotkey']:9} {n['outcome']:8} {n['detail'][:110]}")
                print(f"  weights {row['weights']}  accepted by chain: {result.success}", flush=True)
        return await follow(client, net, OUT / f"{name}.jsonl", act, ROUNDS)


async def main():
    OUT.mkdir(exist_ok=True)
    for old in OUT.glob("*.jsonl"):
        old.unlink()
    began, plan = time.time(), claims()
    async with subnet.connect() as client:
        netuid = await subnet.create(client, VALIDATORS, MINERS)
        first = await client.block() // BLOCKS + 1
    config = {"netuid": netuid, "round_blocks": BLOCKS, "jobs": [
        {"id": ATTR, "opened": first, "rounds": ROUNDS, "price": PRICE, "free_checks": False},
        {"id": FORMAT, "opened": first, "rounds": ROUNDS, "price": PRICE}]}
    (OUT / "network.json").write_text(json.dumps(config, indent=1) + "\n")
    print(f"subnet {netuid} open with {len(VALIDATORS)} validators and {len(MINERS)} miners "
          f"in {time.time() - began:.0f}s, first round {first}", flush=True)
    net = Network(OUT / "network.json")
    names = {subnet.wallet(n).hotkey.ss58_address: n for n in ["owner", *VALIDATORS, *MINERS]}
    seen = {v: [] for v in VALIDATORS}
    a, b, *_ = await asyncio.gather(*(validating(net, v, names, seen) for v in VALIDATORS), searching(net),
                                    *(play(net, n, first + late, c) for n, (late, c) in plan.items()))
    one, two = (seen[v] for v in VALIDATORS)
    agree = a.notes == b.notes and [r["weights"] for r in one] == [r["weights"] for r in two]
    (OUT / "result.json").write_text(json.dumps({"netuid": netuid, "agree": agree, "validators": seen}, indent=1) + "\n")
    print(f"\nvalidators agree on every verdict and weight: {agree}\nseconds: {time.time() - began:.0f}")
    raise SystemExit(0 if agree else 1)


if __name__ == "__main__":
    asyncio.run(main())
