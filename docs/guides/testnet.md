# Running Antipode on the Bittensor testnet

The same code runs in the local demo. **These steps have not been executed on the public testnet yet.**

You need 6 small servers (1 CPU, 1 GB): one anchor and one miner in each of Frankfurt, Virginia and Singapore. The operator and the validator can share one more, or run on an anchor's server. Use different hosting companies where you can. Python 3.11 or newer, clocks synchronised.

## 1. Owner: register the subnet

```bash
pip install -e .
btcli wallet create -w antipode-owner -H default
btcli -n test subnets create -w antipode-owner      # needs test TAO, prints the NetUID
btcli -n test hparams start --netuid <NETUID> -w antipode-owner
```

Ask for test TAO in the Bittensor Discord. New subnets are rate limited network wide, so do this first.

## 2. Publish the parameters

`network.json`, the same file for everyone:

```json
{
 "netuid": 0,
 "round_blocks": 360,
 "operator": "http://<operator ip>:8080",
 "pay_per_mib": 50000,
 "regions": {
  "europe":  {"at": [50.1, 8.7],   "limit_ms": 15},
  "america": {"at": [39.0, -77.5], "limit_ms": 15},
  "asia":    {"at": [1.35, 103.8], "limit_ms": 15}
 }
}
```

`at` is where validators place their anchors. The program refuses regions so close, or limits so loose, that one copy could serve two. `pay_per_mib` is out of 1,000,000 per round. Lower it as stored data grows.

## 3. Anchors, three per validator

`anchors.json`, secret, on the validator and its anchors:

```json
{"secret": "<openssl rand -hex 32>",
 "regions": {"europe": ["<ip>", 7001], "america": ["<ip>", 7001], "asia": ["<ip>", 7001]}}
```

```bash
antipode anchor --anchors anchors.json
```

**Check your own anchor first.** Rent it from a host that names the city, and confirm with `ping` to a machine you trust nearby. Every claim rests on where the anchor stands.

## 4. Operator, validator, miners

```bash
antipode operator  --wallet antipode-owner --folder operator --network network.json     # customers.json below
antipode validator --wallet <w> --folder validator --public <ip>:7002 --anchors anchors.json
antipode miner     --wallet <w> --folder store --region europe --public <ip>:7000
```

Open ports 7000 (miner), 7001 (anchor), 7002 (validator), 8080 (operator). `customers.json` lists who has paid: `{"<owner public key>": {"bytes": 500000000000, "until": <block>}}`. The operator reads it again for every request. Each customer prints their key with `antipode key`.

## 5. First real measurement

Store a file, wait one round, then from the validator:

```bash
antipode report validator/receipts.jsonl <file id>
```

Put the real numbers in the README. If a nearby miner cannot answer within 15 ms, look at its disk and its CPU before you raise the limit.
