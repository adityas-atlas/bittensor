# Running Graft on the Bittensor testnet

The local demo (`python demo/run.py`) exercises the same code against a private chain. This guide puts it on the public testnet, which the hackathon requires. It has not yet been executed by the authors; the local-chain equivalent has.

## 1. Owner: register the subnet

`btcli` ships with the `bittensor` package. Global options such as `-n test` and `-w <wallet>` work on every command. Add `--dry-run` to preview any of them.

```bash
pip install -e .
btcli wallet create -w graft-owner -H default
btcli -n test subnets create -w graft-owner      # needs test TAO, prints the NetUID
btcli -n test hparams start --netuid <NETUID> -w graft-owner
```

Request test TAO in the Bittensor Discord. New subnets are rate limited network wide, so do this first.

Before anyone bonds, slow the release of collateral to 1/50 (`2**64 // 50`, the raw fixed-point value). The rate is fixed per miner when they lock, so it cannot be corrected for them later:

```bash
btcli -n test hparams set --netuid <NETUID> --name collateral_drain_ratio --value 368934881474191032 -w graft-owner
```

## 2. Publish the parameters

Write `network.json`, commit it, and never edit a round that has started. Every participant must load the same file.

```json
{
 "netuid": 0,
 "round_blocks": 360,
 "bond_rao": 100000000000,
 "operator": "<owner hotkey ss58>",
 "slots": [{"id": "jinja2-2.11.3-xmlattr", "opened": 0, "rounds": 60}]
}
```

`opened` is a round number: `current block // round_blocks + 1`. With 12 second blocks, 360 blocks is 72 minutes.
Finish judging inside the node's pruning window (about 256 blocks) or point `--endpoint` at an archive node.

## 3. Validators

```bash
graft validator --network network.json --endpoint test --wallet <coldkey> --hotkey <hotkey>
```

Requirements: Linux, Python 3.11 or later, `bubblewrap`, GNU `patch`. Keep the signing key on a different host from the sandbox for anything beyond testnet: today both run in one process tree.

## 4. Miners

FIX miners need a bond. Stake first, then lock: on a young subnet the moving price is zero, and locking straight from TAO fails with "Not enough liquidity". Then pin a floor, or earnings release the bond until it is below the requirement.

```bash
btcli -n test stake add --netuid <NETUID> --amount-tao <TAO> -w <coldkey>
btcli -n test tx add-collateral --netuid <NETUID> --amount-alpha 101 -w <coldkey>
btcli -n test tx set-min-collateral --netuid <NETUID> --min-alpha 100 -w <coldkey>

graft miner fix   --network network.json --endpoint test --wallet <coldkey> --patch my-patch.json
graft miner break --network network.json --endpoint test --wallet <coldkey>
```

The chain has no direct way to withdraw collateral. It is released only out of later earnings, and a hotkey whose patch is broken stops earning. Lock only what you can lose.
