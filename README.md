# Antipode

**The backup your AI agent cannot delete, with copies that light proves are on different continents.** A Bittensor subnet. Track 1, 2026 Bittensor Global Hackathon.

In April 2026 a coding agent found a token and [deleted a company's database and its backups in nine seconds](https://ia.acs.org.au/article/2026/gone-in-9-seconds--ai-agent-deletes-company-database.html). Nothing was hacked. The backups simply obeyed whoever held the credentials.

Antipode stores a locked copy of your file with independent miners in three regions.

- **They do not obey your live credentials.** A deletion waits 30 days, and a key you keep offline can cancel it. The server that makes backups can neither read nor erase old ones.
- **You can measure that the copies are far apart.** No trust in the miner, the provider or us.

A better AI model changes nothing here. It cannot put a copy on another continent, and it cannot answer faster than light.

## The proof, in four lines

1. An anchor, a cheap server at a place you know, asks for a random 1 KB piece of the encrypted file and times the answer.
2. Light covers 149.9 km there and back per millisecond. An answer in 7 ms means the piece was within 1,050 km.
3. Forty random pieces in time mean that at least 84% of the file was that near (99% confidence).
4. Two anchors, two circles that do not touch: **two separate copies exist.** A relay does not help a cheat. To answer in time it must hold the data, and then the copy is really there.

The data itself is measured, not a key or a location claim. That is why the $5 relay that fools "proof of location" does not fool this.

## On a real chain

Nine miners and two validators with three anchors each, every one a separate process running the real code on a private Subtensor network. **Distance is simulated**: connections are delayed as fibre would delay them ([demo/earth.py](demo/earth.py)). [Full output](docs/results/demo.txt), [signed receipts](docs/results/receipts.jsonl).

| What happened | Result |
|---|---|
| Six files stored, three regions each | 18 of 18 copies proved in round two |
| Cheat: one disk in Frankfurt sold as a copy in Singapore, through a relay | refused, fastest answer 151 ms, limit 15 |
| Cheat: quietly dropped a third of the data | refused at the first missing piece |
| Cheat: proves the data but will not give it back | refused by the restore drill |
| A rogue agent with the live key deletes everything | accepted, and waits for the hold |
| Every European miner **and the operator's server** destroyed | |
| The owner cancels one deletion with the offline kit | taken directly by all 8 surviving nodes |
| A new laptop restores all six files with only the offline kit | all six identical |
| The hold ends | the protected file lives on and still restores, the rest are gone |
| Validators | same weights in every round, all accepted by the chain |

What one signed receipt proves about `company.db`: the copies in America and Europe are at least 3,212 km apart, America and Asia 9,046 km.

## How it works

```mermaid
flowchart LR
  C[Your server<br/>live.json: can store,<br/>can ask to delete]:::cust -->|locked file| E[(Miner<br/>Europe)]:::miner
  C -->|locked file| A[(Miner<br/>America)]:::miner
  C -->|locked file| S[(Miner<br/>Asia)]:::miner
  O[Offline kit<br/>recovery.json: can read,<br/>can veto]:::safe -->|veto, straight to every node| E & A & S
  V1[Validator's anchor<br/>Frankfurt]:::val -->|random piece?<br/>stopwatch| E
  V2[Validator's anchor<br/>Virginia]:::val --> A
  V3[Validator's anchor<br/>Singapore]:::val --> S
  V1 & V2 & V3 --> W[(Subtensor<br/>weights and digest<br/>of signed receipts)]:::chain
  W -->|fixed price per<br/>proved megabyte| E & A & S
  classDef cust fill:#fbe3bf,stroke:#a86400,color:#321
  classDef miner fill:#cfe8d8,stroke:#1d6b45,color:#123
  classDef safe fill:#f6d0cc,stroke:#b3261e,color:#311
  classDef val fill:#e3d6f0,stroke:#6a3fa0,color:#213
  classDef chain fill:#cfdff2,stroke:#2b5c94,color:#123
```

- **Who stores what:** a draw per file and region, seeded by a block hash nobody could predict. Miners that were there first keep their files.
- **Who is paid:** the first in line that passes. If it fails, the next is tested in the same round, and takes over.
- **What is paid:** a fixed price per proved megabyte, so 100 names on one disk earn what one name earns. The rest burns.

Full rules, attacks and reasoning: [docs/design/mechanism.md](docs/design/mechanism.md). How we got here, including two products we dropped: [docs/process/03-what-ai-cannot-replace.md](docs/process/03-what-ai-cannot-replace.md).

## What it does not prove

- **That three miners are three people.** One person can run servers on three continents. Your copies then survive a fire, and not that person. Keep one copy of your own.
- That no other copy exists. This is not a data residency check.
- Anything between two audits.
- That it works on the public internet. We have not run it on real servers in three regions yet. The first step for anyone who doubts the numbers is `antipode verify` from their own machines.
- That anyone will pay. No customer has been asked yet.

The proof idea is not ours: [GeoProof](https://eprints.qut.edu.au/53044/) (2012), [ePrint 2021/697](https://eprint.iacr.org/2021/697) and [GoAT](https://www.ifca.ai/fc24/preproceedings/189.pdf) (2024) came first. What we add is a market that pays for it, deletion that ignores stolen credentials, and restore drills.

## Run it

```bash
pip install -e ".[dev]" && pytest          # seconds
antipode init kits                         # live.json for the server, recovery.json for a safe
antipode store backup.sql --kit kits/live.json
antipode files   --kit kits/recovery.json  # everything you stored, found from the kit alone
antipode restore <id> --kit kits/recovery.json
antipode veto    <id> --kit kits/recovery.json
antipode verify  <id> --anchors my-anchors.json   # measure it yourself
```

The whole story on a local chain, about five minutes:

```bash
git clone https://github.com/opentensor/subtensor && cd subtensor
./scripts/localnet.sh            # first build takes a while
python demo/run.py               # from this repository, in a second terminal
```

Public testnet: [docs/guides/testnet.md](docs/guides/testnet.md).

| Path | What |
|---|---|
| `antipode/proof.py` | light, confidence, hash tree |
| `antipode/vault.py`, `log.py` | encryption, the public file list, holds and vetoes |
| `antipode/node.py`, `anchor.py` | the storage service and the stopwatch |
| `antipode/rules.py`, `miner.py`, `validator.py` | who stores, who is paid |
| `antipode/chain.py`, `desk.py`, `client.py`, `cli.py` | Subtensor, operator, customer |

## Prior work

Everything here was written during the hackathon with AI coding agents. No earlier code was reused. This repository first held Graft (security backports), then FalsePass (tests that accept wrong answers); both are in the git history. Dependencies: the `bittensor` SDK and `cryptography`. Ideas were scored by simulated judges, which are AI personas, not real people.
