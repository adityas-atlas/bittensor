"""One command, one real chain, one simulated Earth: store, cheat, attack, burn a region, restore.

    python demo/run.py            # needs a local Subtensor on ws://127.0.0.1:9944

Every machine is a separate process running the real code. Only distance is simulated (demo/earth.py).
"""
import asyncio
import json
import secrets
import shutil
import subprocess
import sys
import time
from hashlib import sha256

import subnet
from actor import OUT

from antipode import cli, client, log, node
from antipode.chain import Chain, Network
from antipode.rules import BUDGET

HERE = OUT.parent
BLOCKS, HOLD = 100, 480
REGIONS = {"europe": {"at": [50.1, 8.7], "limit_ms": 15}, "america": {"at": [39.0, -77.5], "limit_ms": 15},
           "asia": {"at": [1.35, 103.8], "limit_ms": 15}}
ANCHORS = {"europe": "frankfurt", "america": "virginia", "asia": "singapore"}
MINERS = {  # name: (claimed region, where the disk really is, where its address is)
    "frankfurt": ("europe", "frankfurt", None), "amsterdam": ("europe", "amsterdam", None),
    "forgetful": ("europe", "london", None),
    "virginia": ("america", "virginia", None), "newyork": ("america", "new york", None),
    "hostage": ("america", "new york", None),
    "singapore": ("asia", "singapore", None), "kuala": ("asia", "kuala lumpur", None),
    "onedisk": ("asia", "frankfurt", "singapore")}
VALIDATORS = ["validator-1", "validator-2"]
FILES = {"company.db": 3_000_000, "orders.db": 900_000, "users.db": 700_000, "invoices.tar": 500_000,
         "photos.tar": 1_200_000, "old-logs.gz": 300_000}


def plan():
    """Ports, loopback addresses and places for every machine."""
    ports = iter(range(21000, 22000))
    ips = (f"127.0.1.{i}" for i in range(2, 250))
    world = {"where": {}, "gates": [], "miner": {}, "anchor": {}, "validator": {}, "operator": {"owner": {"port": next(ports)}}}
    for name, (region, disk, front) in MINERS.items():
        m = world["miner"][name] = {"region": region, "inner": next(ports), "gate": next(ports), "ip": next(ips)}
        world["where"][m["ip"]] = front or disk
        if front:
            m["relay"], m["disk"] = next(ports), next(ports)
            world["gates"] += [[m["disk"], disk, m["inner"]], [m["gate"], front, m["relay"]]]
        else:
            world["gates"].append([m["gate"], disk, m["inner"]])
    for v in VALIDATORS:
        world["validator"][v] = {"port": next(ports), "anchors": {}}
        for region, place in ANCHORS.items():
            a = world["anchor"][f"{v}-{region}"] = {"port": next(ports), "ip": next(ips)}
            world["where"][a["ip"]] = place
            world["validator"][v]["anchors"][region] = a["port"]
    return world


class Actors:
    def __init__(self):
        self.running = {}

    def start(self, role, name=""):
        with open(OUT / f"{name or role}.log", "w") as f:
            self.running[name or role] = subprocess.Popen(
                [sys.executable, str(HERE / "actor.py"), role, name], stdout=f, stderr=f, start_new_session=True)

    def stop(self, *names):
        import os
        import signal
        for n in names:
            os.killpg(self.running.pop(n).pid, signal.SIGKILL)  # no goodbye, like a fire


def rounds(validator):
    path = OUT / validator / "rounds.jsonl"
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


def show(row, names, files):
    print(f"\nround {row['round']}")
    for file, region, _, refused in sorted(row["found"], key=lambda r: (files[r[0]], r[1])):
        for hotkey, why in refused:
            if why != "does not have it":
                print(f"  {files[file]:12} {region:8} {names[hotkey]:10} REFUSED  {why}")
    good = sum(r[2] is not None for r in row["found"])
    pay = {names[h]: round(v / BUDGET, 3) for h, v in row["pay"].items()}
    print(f"  {good} of {len(row['found'])} copies proved. Pay {pay}. Chain accepted: {row['accepted']}", flush=True)


async def until(check, names, files, shown, limit=240):
    began = time.time()
    while time.time() - began < limit:
        for row in rounds(VALIDATORS[0])[len(shown):]:
            shown.append(row)
            show(row, names, files)
            if check(row):
                return True
        await asyncio.sleep(0.5)
    return False


async def main():
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir()
    began, world, actors = time.time(), plan(), Actors()
    (OUT / "world.json").write_text(json.dumps(world, indent=1))
    async with subnet.connect() as c:
        netuid = await subnet.create(c, VALIDATORS, list(MINERS))
    operator = f"http://127.0.0.1:{world['operator']['owner']['port']}"
    (OUT / "network.json").write_text(json.dumps({"netuid": netuid, "round_blocks": BLOCKS, "operator": operator,
                                                  "pay_per_mib": 50_000, "regions": REGIONS, "local": True}, indent=1))
    client.create(OUT / "kits", HOLD)
    live, offline = (client.read_kit(OUT / "kits" / k) for k in ("live.json", "recovery.json"))
    (OUT / "customers.json").write_text(json.dumps({log.public(client.owner_key(live)): {"bytes": 1 << 30, "until": 10**7}}))
    names = {subnet.wallet(n).hotkey.ss58_address: n for n in ["owner", *VALIDATORS, *MINERS]}
    summary = {"netuid": netuid}
    try:
        actors.start("gates")
        for a in world["anchor"]:
            actors.start("anchor", a)
        actors.start("operator", "owner")
        for m in MINERS:
            actors.start("miner", m)
        print(f"subnet {netuid}: 2 validators with 3 anchors each, 9 miners, 3 of them cheats ({time.time() - began:.0f}s)")
        node.Link.source = "127.0.1.250"  # the customer, in London
        async with subnet.connect() as c:
            chain = Chain(c, Network(OUT / "network.json"))
            while len((await chain.look()).miners) < len(MINERS):
                await asyncio.sleep(1)
            data = {n: secrets.token_bytes(size) for n, size in FILES.items()}
            stored = await asyncio.gather(*(client.store(chain, live, n, d) for n, d in data.items()))
            files = {i: n for n, (i, _) in zip(data, stored, strict=True)}
            print(f"stored {len(files)} files, first copies in {sorted({r for _, took in stored for r in took})}")
            for v in VALIDATORS:
                actors.start("validator", v)
            shown, want = [], len(files) * len(REGIONS)
            full = await until(lambda row: sum(r[2] is not None for r in row["found"]) == want, names, files, shown)
            print(f"\nevery file proved on three continents: {full}")
            summary["all_proved"], whole = full, shown[-1]["round"]

            print("\nA rogue agent has live.json and asks to delete everything.")
            await asyncio.gather(*(client.ask(chain, client.owner_key(live), {"op": "delete", "id": i, "at": 0}) for i in files))
            world_now = await chain.look()
            # Wait until every miner has read it. If the operator died before, nothing would be deleted at all.
            while any(len(json.loads((OUT / m / "log.json").read_text())[0]) < len(chain.reader.entries) for m in MINERS):
                await asyncio.sleep(1)
            print(f"  accepted, effective at block {max(f.gone for f in world_now.files.values())}, now {world_now.block}")
            precious = next(i for i, n in files.items() if n == "company.db")
            fire = [m for m, (region, *_) in MINERS.items() if region == "europe"]
            actors.stop("owner", *fire)
            print(f"\nEurope burns: {', '.join(fire)} are gone. So is the operator's server.")
            fresh = Chain(c, Network(OUT / "network.json"), rescue=True)  # a new laptop: no log, no live.json
            now = await fresh.look()
            took = await client.veto(fresh, now, offline, precious)
            print(f"  the owner vetoes one file with the offline kit, without the operator: {took} nodes took it")
            summary["veto_taken_by"] = took
            back = {}
            for f in client.mine(now, offline):
                name, content = await client.restore(now, offline, f.id)
                back[name] = sha256(content).digest() == sha256(data[name]).digest()
            print(f"  restored on a new laptop with recovery.json only: {back}")
            summary["restored"] = back

            await until(lambda row: {r[0] for r in row["found"]} == {precious}, names, files, shown)
            alive = [files[r[0]] for r in shown[-1]["found"] if r[1] == "asia"]
            print(f"\nafter the hold: {alive} still stored, the files nobody vetoed are gone")
            summary["after_hold"] = alive
            now = await Chain(c, Network(OUT / "network.json"), rescue=True).look()
            _, content = await client.restore(now, offline, precious)
            summary["restored_after_hold"] = content == data["company.db"]
            print(f"  and it still restores: {summary['restored_after_hold']}")
            rows = cli.read_receipts(OUT / VALIDATORS[0] / "receipts.jsonl")
            before = [r for row in rows if row["round"] == whole for r in row["receipts"] if r["file"] == precious]
            proof = list(cli.describe(before, REGIONS))
            print(f"\nwhat validator-1's signed receipt of round {whole} proves about company.db:\n  " + "\n  ".join(proof))
            summary["proof"] = proof
        one, two = ({r["round"]: r for r in rounds(v)} for v in VALIDATORS)
        both = sorted(one.keys() & two.keys())
        differ = [n for n in both if one[n]["pay"] != two[n]["pay"]]
        print(f"\nvalidators agree on every weight in {len(both) - len(differ)} of {len(both)} rounds")
        summary |= {"rounds": len(both), "rounds_that_differ": differ, "accepted": all(one[n]["accepted"] for n in both)}
    finally:
        actors.stop(*list(actors.running))
    summary["seconds"] = round(time.time() - began)
    (OUT / "result.json").write_text(json.dumps(summary, indent=1))
    print(f"seconds: {summary['seconds']}")


if __name__ == "__main__":
    asyncio.run(main())
