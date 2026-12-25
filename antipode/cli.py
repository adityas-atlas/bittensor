"""antipode <command>. Run with --help."""
import argparse
import asyncio
import json
from functools import partial
from pathlib import Path

import bittensor as bt
from bittensor.keyfiles import Keypair

from . import anchor, client, desk, miner, node, rules, validator
from .chain import Chain, Network
from .log import Reader, canonical, public


def _address(text):
    host, _, port = text.rpartition(":")
    return host, int(port)


def anchors_from(path):
    """{"secret": hex, "regions": {"fra": ["1.2.3.4", 7001], ...}} -> clock(region, targets)"""
    cfg = json.loads(Path(path).read_text())
    secret = bytes.fromhex(cfg["secret"])
    return lambda region, targets: anchor.remote(tuple(cfg["regions"][region]), secret, targets)


def read_receipts(path, by=None):
    """[row] of one signer, one per round, in order. Refuses a file with several signers unless `by` picks one."""
    rows = {}
    for line in Path(path).read_text().splitlines():
        row = json.loads(line)
        body = {k: v for k, v in row.items() if k != "sig"}
        if by in (None, row["by"]) and Keypair(ss58_address=row["by"]).verify(canonical(body), bytes.fromhex(row["sig"])):
            rows[row["by"], row["round"]] = row
    if len(signers := {who for who, _ in rows}) > 1:
        raise SystemExit(f"several signers, choose one with --by: {', '.join(sorted(signers))}")
    return [rows[k] for k in sorted(rows)]


def describe(receipts, regions):
    """Plain sentences about one file, from the receipts of ONE round."""
    good = [r for r in receipts if r["hotkey"]]
    near, pairs = rules.distances(good, regions)
    for name, n in sorted(near.items()):
        yield (f"{name}: {n['on_time']} of {n['asked']} random pieces arrived within {n['ms']:.1f} ms. "
               f"At least {n['share']:.1%} of a copy is within {n['km']:.0f} km (99% confidence).")
    for p in pairs:
        yield f"{' and '.join(p['regions'])}: two separate copies, at least {p['gap_km']:.0f} km apart."
    for region in sorted({r["region"] for r in receipts} - near.keys()):
        yield f"{region}: NO COPY PROVED"


async def _with_chain(args, use, log=None, rescue=False):
    async with bt.Client(args.endpoint) as c:
        return await use(Chain(c, Network(args.network), Reader(log), rescue))


def main():
    parser = argparse.ArgumentParser(prog="antipode")
    commands = parser.add_subparsers(dest="command", required=True)

    def command(name, text, chain=True, wallet=False):
        p = commands.add_parser(name, help=text, description=text)
        if chain:
            p.add_argument("--network", default="network.json")
            p.add_argument("--endpoint", default="test")
        if wallet:
            p.add_argument("--wallet", required=True)
            p.add_argument("--hotkey", default="default")
            p.add_argument("--folder", required=True)
        return p

    p = command("init", "make live.json (for the server) and recovery.json (keep offline)", chain=False)
    p.add_argument("folder")
    p.add_argument("--hold-days", type=float, default=30)
    p = command("key", "print the public key the operator needs to open a plan", chain=False)
    p.add_argument("--kit", default="live.json")
    p = command("store", "lock a file and store it in every region")
    p.add_argument("file")
    p.add_argument("--kit", default="live.json")
    p = command("files", "list what is stored")
    p.add_argument("--kit", default="recovery.json")
    p = command("restore", "get a file back")
    p.add_argument("id")
    p.add_argument("--kit", default="recovery.json")
    p.add_argument("--out", help="default: the original name, never overwritten")
    p = command("delete", "ask for deletion, effective after the hold")
    p.add_argument("id")
    p.add_argument("--kit", default="live.json")
    p = command("veto", "cancel a deletion. From then on only the recovery kit can delete")
    p.add_argument("id")
    p.add_argument("--kit", default="recovery.json")
    p = command("verify", "measure the copies yourself, from your own anchors, trusting nobody")
    p.add_argument("id")
    p.add_argument("--anchors", default="anchors.json")
    p = command("report", "what signed receipts prove about a file", chain=False)
    p.add_argument("receipts")
    p.add_argument("id")
    p.add_argument("--by", help="the validator whose word you accept, as a hotkey address")
    p.add_argument("--network", default="network.json")
    p = command("anchor", "run a stopwatch at a place you know", chain=False)
    p.add_argument("--listen", type=_address, default=("0.0.0.0", 7001))
    p.add_argument("--anchors", default="anchors.json", help="file that holds the shared secret")
    p.add_argument("--source", help="outgoing IP to measure from, on a machine that has several")
    p = command("miner", "store files and earn", wallet=True)
    p.add_argument("--region", required=True)
    p.add_argument("--public", type=_address, required=True, help="IP:port others can reach")
    p.add_argument("--listen", type=_address, default=("0.0.0.0", 7000))
    p = command("validator", "audit every copy and set weights", wallet=True)
    p.add_argument("--anchors", default="anchors.json")
    p.add_argument("--public", type=_address, required=True, help="IP:port where miners read your reports")
    p.add_argument("--listen", type=_address, default=("0.0.0.0", 7002))
    p = command("operator", "run the shop front (subnet owner)", wallet=True)
    p.add_argument("--listen", type=_address, default=("0.0.0.0", 8080))
    p.add_argument("--customers", default="customers.json")
    args = parser.parse_args()
    asyncio.run(COMMANDS[args.command](args))


async def init(args):
    client.create(args.folder, int(args.hold_days * 7200))
    print(f"{args.folder}/live.json stays on the server. Move {args.folder}/recovery.json somewhere offline NOW.\n"
          "Without it nobody can read the backups, including you.")


async def key(args):
    print(public(client.owner_key(client.read_kit(args.kit))))


async def store(args):
    async def use(chain):
        path = Path(args.file)
        file_id, took = await client.store(chain, client.read_kit(args.kit), path.name, path.read_bytes())
        print(f"{file_id}\nfirst copies: {', '.join(took)}")
    await _with_chain(args, use)


async def files(args):
    async def use(chain):
        world = await chain.look()
        for f in client.mine(world, client.read_kit(args.kit)):
            state = f"DELETION at block {f.gone}, veto it if this was not you" if f.gone else "safe"
            if f.id in world.unconfirmed:
                state = "not in the current list (deleted, or the operator hides it). A restore may still work"
            print(f"{f.id}  {f.size:>12} bytes  stored at block {f.born}  paid to {f.until}  {state}")
    await _with_chain(args, use, rescue=True)


async def restore(args):
    async def use(chain):
        name, data = await client.restore(await chain.look(), client.read_kit(args.kit), args.id)
        out = Path(args.out or Path(name).name or args.id)
        client.write_new(out, data)
        print(f"{out}: {len(data)} bytes, every piece verified")
    await _with_chain(args, use, rescue=True)


# "at" makes a repeated request distinct from an old one.
async def delete(args):
    async def use(chain):
        kit = client.read_kit(args.kit)
        key = client.owner_key(kit) if "owner" in kit else client.guard_key(kit)
        world = await client.ask(chain, key, {"op": "delete", "id": args.id, "at": (await chain.look()).block})
        print(f"will be deleted at block {world.files[args.id].gone}")
    await _with_chain(args, use)


async def veto(args):
    async def use(chain):
        took = await client.veto(chain, await chain.look(), client.read_kit(args.kit), args.id)
        print(f"{took} nodes took the veto. Only the recovery kit can delete this file now" if took else
              "NOBODY TOOK THE VETO. Try again now")
    await _with_chain(args, use, rescue=True)


async def verify(args):
    async def use(chain):
        world = await chain.look()
        world.files = {args.id: world.files[args.id]}
        found, _ = await validator.Auditor(chain.net, anchors_from(args.anchors)).round(world)
        print("\n".join(describe(found, chain.net.regions)))
    await _with_chain(args, use)


async def report(args):
    rows = read_receipts(args.receipts, args.by)
    mine = [(row, found) for row in rows if (found := [r for r in row["receipts"] if r["file"] == args.id])]
    if not mine:
        raise SystemExit("no signed receipt about this file")
    row, found = mine[-1]
    full = sum(all(r["hotkey"] for r in f) for _, f in mine)
    print(f"signed by {row['by']}. Is that a validator you trust?\n"
          f"every region proved in {full} of {len(mine)} rounds. The last one, round {row['round']} at block {row['block']}:")
    print("\n".join(describe(found, Network(args.network).regions)))


async def run_anchor(args):
    secret = bytes.fromhex(json.loads(Path(args.anchors).read_text())["secret"])
    node.Link.source = args.source
    async with await anchor.serve(secret, *args.listen) as server:
        await server.serve_forever()


def _wallet(args):
    Path(args.folder).mkdir(parents=True, exist_ok=True)
    return bt.Wallet(args.wallet, args.hotkey)


def _hotkey(wallet, hotkey):
    return bt.Wallet(wallet, hotkey).hotkey


async def run_miner(args):
    wallet = _wallet(args)
    miner.start_node(args.folder, *args.listen, hotkey=partial(_hotkey, args.wallet, args.hotkey))

    async def use(chain):
        keeper = miner.Keeper(args.folder, wallet.hotkey.ss58_address, chain.net)
        keeper.report = print
        await miner.run(chain, wallet, keeper, args.region, args.public, max(2, chain.net.blocks // 4))
    await _with_chain(args, use, Path(args.folder) / "log.json")


async def run_validator(args):
    wallet, folder = _wallet(args), Path(args.folder)
    miner.start_node(folder, *args.listen)

    def act(number, found, pay, result):
        print(f"round {number}: {sum(r['hotkey'] is not None for r in found)} of {len(found)} copies proved, "
              f"weights accepted: {result.success}")
    async def use(chain):
        await validator.run(chain, wallet, validator.Auditor(chain.net, anchors_from(args.anchors)), folder,
                            args.public, act=act)
    await _with_chain(args, use, folder / "log.json")


async def run_operator(args):
    wallet = _wallet(args)
    counter = desk.Desk(args.folder, args.customers)
    desk.serve(counter, *args.listen)
    await _with_chain(args, lambda chain: desk.run(chain, wallet, counter))


COMMANDS = {"init": init, "key": key, "store": store, "files": files, "restore": restore, "delete": delete, "veto": veto,
            "verify": verify, "report": report, "anchor": run_anchor, "miner": run_miner,
            "validator": run_validator, "operator": run_operator}
