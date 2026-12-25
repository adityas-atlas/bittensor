# Running FalsePass on the Bittensor testnet

The local demo (`python demo/run.py`) exercises the same code against a private chain. This guide puts it on the public testnet, which the hackathon requires. It has not yet been executed by the authors; the local-chain equivalent has.

## 1. Owner: register the subnet

`btcli` ships with the `bittensor` package. Add `--dry-run` to preview any command.

```bash
pip install -e .
btcli wallet create -w falsepass-owner -H default
btcli -n test subnets create -w falsepass-owner      # needs test TAO, prints the NetUID
btcli -n test hparams start --netuid <NETUID> -w falsepass-owner
```

Request test TAO in the Bittensor Discord. New subnets are rate limited network wide, so do this first.

## 2. Publish the parameters

Write `network.json`, commit it, and never edit a job that has opened. Every participant must load the same file.

```json
{
 "netuid": 0,
 "round_blocks": 360,
 "jobs": [{"id": "jinja2-2.11.3-format-dunder", "opened": 0, "rounds": 60, "price": 100000}]
}
```

`opened` is a round number: `current block // round_blocks + 1`. With 12 second blocks, 360 blocks is 72 minutes. `price` is out of 1,000,000 per round, paid for three rounds. Every validator starts judging at the first `opened` round, so anyone who joins later, or falls behind the node's pruning window (about 256 blocks), must point `--endpoint` at an archive node.

## 3. Validators

```bash
falsepass validator --network network.json --endpoint test --wallet <coldkey> --hotkey <hotkey>
```

Linux, Python 3.13 and `bubblewrap`. Keep the signing key on a different host from the sandbox for anything beyond testnet: today both run in one process tree.

## 4. Miners

Register a hotkey, then run the free search or submit claims you prepared:

```bash
falsepass claim my-claim.json                                    # settle it locally first
falsepass miner --network network.json --endpoint test --wallet <coldkey> --claim my-claim.json
falsepass miner --network network.json --endpoint test --wallet <coldkey>      # free search
```

A claim file holds `job`, `edits` and `x`, the input the answer is wrong on. See `examples/only-equals.json`.

## 5. Add a job

1. Copy a folder in `jobs/`, pin the archives with `python tools/pin.py <package>==<version> [sdist]`, and write the rule and the reference answer.
2. `python tools/require.py <job id>` records the official tests both right answers pass.
3. `python tools/baseline.py <job id>` runs the free search. Large jobs take up to 20 minutes.
4. `pytest tests/test_jobs.py -k <job id>`.
