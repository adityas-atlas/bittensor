"""Command line entry point: graft slots | check | replay | export | validator | miner."""
import argparse
import asyncio
import json
import sys
from pathlib import Path


def _patch(path):
    from .protocol import from_edits
    from .slot import Slot
    data = json.loads(Path(path).read_text())
    slot = Slot(data["slot"])
    return slot, from_edits(slot, data["edits"])


def slots(_args):
    from .slot import all_slots
    for s in all_slots():
        print(f"{s.id:42} {s.meta.get('advisory', '')}")


def check(args):
    from .judge import Rejected, check_fix
    from .tools import fuzz
    slot, files = _patch(args.patch)
    try:
        info = check_fix(slot, files)
    except Rejected as e:
        print(f"refused: {e}")
        return 1
    witness, verdict, tried = fuzz(slot, files, args.seed, args.budget, [])
    if witness is not None:
        print(f"{verdict} after {tried} inputs: {json.dumps(witness)}")
        return 1
    print(f"passes the gate at cost {info['cost']}, survived {tried} generated inputs. "
          "That is evidence, not proof of safety.")
    return 0


def replay(args):
    from .chain import Network, load
    from .chain import replay as rebuild
    evidence = load(args.log)
    state = rebuild(Network(args.network), evidence)
    for note in state.notes:
        print(json.dumps(note))
    if evidence:
        print(json.dumps({"round": evidence[-1][0], "pay": state.weights(evidence[-1][0])}))


def export(args):
    from .export import write_pack
    slot, files = _patch(args.patch)
    print(write_pack(slot, files, Path(args.out)))


def _wallet(args):
    import bittensor as bt
    return bt.Wallet(name=args.wallet, hotkey=args.hotkey)


def validator(args):
    import bittensor as bt

    from .chain import Network, follow, set_weights

    async def main():
        net, wallet = Network(args.network), _wallet(args)
        async with bt.Client(args.endpoint) as client:
            async def act(number, state):
                weights, result = await set_weights(client, net, wallet, state, number)
                print(json.dumps({"round": number, "weights": weights, "accepted": result.success,
                                  "message": result.message}), flush=True)
            await follow(client, net, args.log, act)
    asyncio.run(main())


def miner(args):
    import bittensor as bt

    from . import miner as m
    from .chain import Network, follow, submit
    from .protocol import encode
    decide = m.breaker(args.budget) if args.role == "break" else m.fixer(args.patch or ())

    async def main():
        net, wallet = Network(args.network), _wallet(args)
        async with bt.Client(args.endpoint) as client:
            async def act(number, state):
                payload = await asyncio.to_thread(decide, state, number, wallet.hotkey.ss58_address)
                sent = await submit(client, net, wallet, encode(payload)) if payload else None
                print(json.dumps({"round": number, "submitted_in": sent, "payload": payload}), flush=True)
            await follow(client, net, args.log, act)
    asyncio.run(main())


def main():
    p = argparse.ArgumentParser(prog="graft")
    sub = p.add_subparsers(required=True)

    def add(fn, text, *arguments):
        c = sub.add_parser(fn.__name__, help=text)
        c.set_defaults(fn=fn)
        for flags, options in arguments:
            c.add_argument(*flags, **options)

    patch = (["patch"], {"help": "JSON file with slot and edits"})
    network = (["--network"], {"default": "network.json", "help": "public subnet parameters"})
    online = [network, (["--endpoint"], {"default": "test", "help": "finney, test or a ws:// URL"}),
              (["--wallet"], {"required": True}), (["--hotkey"], {"default": "default"}),
              (["--log"], {"default": "evidence.jsonl"})]
    add(slots, "list advisory slots")
    add(check, "run a patch through the gate and a breaker", patch,
        (["--budget"], {"type": int, "default": 1000}), (["--seed"], {"type": int, "default": 0}))
    add(replay, "recompute every verdict and payment from an evidence log", (["log"], {}), network)
    add(export, "build an installable wheel and evidence pack", patch, (["--out"], {"default": "dist"}))
    add(validator, "judge rounds and set weights", *online)
    add(miner, "run a reference miner", (["role"], {"choices": ["fix", "break"]}), *online,
        (["--patch"], {"action": "append", "help": "candidate patch file, repeatable"}),
        (["--budget"], {"type": int, "default": 600}))
    args = p.parse_args()
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
