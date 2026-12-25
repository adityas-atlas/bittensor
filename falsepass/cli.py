"""Command line entry point: falsepass jobs | grade | claim | replay | pack | validator | miner."""
import argparse
import asyncio
import json
import sys
from pathlib import Path


def _state(args):
    """Public state from an evidence log, or None to use only what the job packs hold."""
    from .chain import Network, load
    from .chain import replay as rebuild
    return rebuild(Network(args.network), load(args.log)) if args.log else None


def jobs(_args):
    from .job import all_jobs
    for j in all_jobs():
        print(f"{j.id:32} {len(j.required):4} official tests, {len(j.baseline)} free checks, "
              f"size limit {j.limit:4}  {j.meta['title']}")


def grade(args):
    """Is this answer accepted by the official tests, and by the hardened ones?"""
    from .job import Job
    from .judge import built, caught
    from .protocol import from_edits
    from .sandbox import official
    data, state = json.loads(Path(args.answer).read_text()), _state(args)
    job = Job(data["job"])
    with built(job, from_edits(job, data["edits"])) as tree:
        failed = job.required - official(job, tree)
        found = caught(job, tree, state.checks(job.id) if state else job.checks)
    print("official tests:", "REJECT, " + min(failed) if failed else f"ACCEPT, all {len(job.required)} pass")
    print("hardened tests:", "ACCEPT" if found is None else "REJECT, wrong on " + json.dumps(found))
    return int(bool(failed or found))


def claim(args):
    """Settle a claim locally, exactly as a validator would."""
    from .job import Job
    from .judge import Rejected, prove
    from .protocol import from_edits
    data, state = json.loads(Path(args.claim).read_text()), _state(args)
    job = Job(data["job"])
    try:
        verdict = prove(job, from_edits(job, data["edits"]), data["x"], state.checks(job.id) if state else job.checks)
    except Rejected as e:
        print(f"refused: {e}")
        return 1
    print(f"proven: the official tests accept this answer and it is wrong ({verdict})")
    return 0


def replay(args):
    from .chain import load
    state = _state(args)
    for note in state.notes:
        print(json.dumps(note))
    last = load(args.log)[-1][0]
    print(json.dumps({"round": last, "pay": state.weights(last)}))


def pack(args):
    from .export import write_pack
    from .job import Job
    job, state = Job(args.job), _state(args)
    print(write_pack(job, job.baseline + (state.found.get(job.id, []) if state else []), Path(args.out)))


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
    decide = m.prepared(args.claim) if args.claim else m.mutator(args.budget)

    async def main():
        net, wallet = Network(args.network), _wallet(args)
        async with bt.Client(args.endpoint) as client:
            async def act(number, state):
                payload = await asyncio.to_thread(decide, state, number + 1, wallet.hotkey.ss58_address)
                sent = await submit(client, net, wallet, encode(payload)) if payload else None
                print(json.dumps({"round": number, "submitted_in": sent, "payload": payload}), flush=True)
            await follow(client, net, args.log, act)
    asyncio.run(main())


def main():
    p = argparse.ArgumentParser(prog="falsepass")
    sub = p.add_subparsers(required=True)

    def add(fn, text, *arguments):
        c = sub.add_parser(fn.__name__, help=text)
        c.set_defaults(fn=fn)
        for flags, options in arguments:
            c.add_argument(*flags, **options)

    network = (["--network"], {"default": "network.json", "help": "public subnet parameters"})
    evidence = (["--log"], {"help": "evidence log, to include checks bought so far"})
    online = [network, (["--endpoint"], {"default": "test", "help": "finney, test or a ws:// URL"}),
              (["--wallet"], {"required": True}), (["--hotkey"], {"default": "default"}),
              (["--log"], {"default": "evidence.jsonl"})]
    add(jobs, "list the jobs")
    add(grade, "grade an answer with the official and the hardened tests",
        (["answer"], {"help": "JSON file with job and edits"}), evidence, network)
    add(claim, "settle a false pass claim as a validator would",
        (["claim"], {"help": "JSON file with job, edits and x, the input it is wrong on"}), evidence, network)
    add(replay, "recompute every verdict and payment from an evidence log", (["log"], {}), network)
    add(pack, "write the checks and wrong answers a buyer receives", (["job"], {}), evidence, network,
        (["--out"], {"default": "pack"}))
    add(validator, "judge rounds and set weights", *online)
    add(miner, "run a reference miner", *online,
        (["--claim"], {"action": "append", "help": "prepared claim file, repeatable"}),
        (["--budget"], {"type": int, "default": 400}))
    args = p.parse_args()
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
