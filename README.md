# Graft

**A Bittensor subnet for security backports that strangers are paid to break.** Track 1, 2026 Bittensor Global Hackathon.

You are pinned to an old release. The fix exists only in a newer one you cannot adopt. FIX miners compete to deliver the smallest patch for *your* version. BREAK miners earn by breaking those patches. Validators never judge quality: they rerun code.

See one complete run on [docs/index.html](docs/index.html), generated from recorded chain data.

## What happened on a real chain

Seven miners and two validators on a private Subtensor network built from the official source:

- `incomplete` submitted a backport of the fix Jinja2 3.1.3 **really shipped**. The reference fuzzer, told nothing, broke it two rounds later and was paid. Upstream needed a second advisory for the same gap (CVE-2024-34064).
- `trap`, a bad patch planted by the operator, was caught by the same input. That is how we know the breaker was awake.
- `complete` stood for the three-round hold and received the full 80% FIX pool. `copier`, `trojan` and `unbonded` received nothing. Everything unearned was burned.
- Both validators computed identical verdicts and weights, and the chain accepted every weight.

## Measured, including the unflattering parts

| Question | Result |
|---|---|
| Does the free alternative already work? We applied the upstream diff automatically, then reduced it | Failed on **8 of 13** advisories. Three slots bundle fixes from several releases, which handicaps a single diff; without them, **5 of 10** |
| How often does the reference fuzzer catch a bad patch? | **21 of 40** (95% interval 37 to 67%), 2,000 inputs each |
| How often does a different kind of breaker, a language model that reads the code? | **40 of 40** (interval 91 to 100%), including all 19 the fuzzer missed |
| Does either wrongly break good patches? | **0 of 13** each (interval 0 to 23%) |

The calibration patches were written by an AI agent told not to read the fuzzer. The second breaker was another AI agent given all 53 patches shuffled and unlabelled, at most about 40 tries each; every break was rerun by the judge. It could read the public official fix, and it was one run by a model of the same family as the author, so expect less on harder targets. The lesson is that breakers differ, and that is the argument for a market of them. We print "survived N attempts" and never "secure". Data: [gate.json](docs/results/gate.json), [calibration.json](docs/results/calibration.json), [reasoning-breaker.json](docs/results/reasoning-breaker.json).

## How it works

```mermaid
flowchart LR
  A[Advisory slot<br/>old, fixed, exploit, predicate]:::slot --> F[FIX miner<br/>posts bond]:::fix
  A --> B[BREAK miner]:::brk
  F -->|commit hash, then reveal| C[(Subtensor<br/>channel commitments)]:::chain
  B -->|commit hash, then reveal| C
  C --> V[Validators<br/>rerun old, patched, fixed<br/>in a sandbox]:::val
  V -->|broken| X[Breaker paid<br/>author barred, bond locked]:::brk
  V -->|stands 3 rounds| P[Author paid]:::fix
  V -->|nobody earned it| N[Burned]:::burn
  V -->|weights| C
  classDef slot fill:#e8e2d0,stroke:#7a6a3a,color:#222
  classDef fix fill:#cfe8d8,stroke:#1d6b45,color:#123
  classDef brk fill:#f6d0cc,stroke:#b3261e,color:#311
  classDef chain fill:#cfdff2,stroke:#2b5c94,color:#123
  classDef val fill:#e3d6f0,stroke:#6a3fa0,color:#213
  classDef burn fill:#dddddd,stroke:#666666,color:#222
```

| A verdict is a rerun | Condition | Result |
|---|---|---|
| Hole still open | the predicate fails on patched, holds on fixed | patch broken |
| Collateral damage | old and fixed agree, patched differs | patch broken |
| Upstream hole | the predicate fails on the official fix too | not paid |

- **80%** of each round pays standing patches: the first author, then each improver for the share of cost they removed. Credit is held for three rounds and lost if the patch breaks. **20%** pays breaks.
- Patches travel fully on chain, compressed, usually in one 512-byte commitment. There are no miner servers, so validators never fetch a miner's URL.
- All state is a pure function of public bytes. `graft replay` recomputes every verdict and payment.

Full specification and reasoning: [docs/design/mechanism.md](docs/design/mechanism.md).

## Run it

Needs Linux, Python 3.11 or later, `bubblewrap` and GNU `patch`.

```bash
pip install -e ".[dev]"
pytest -n 4                                                   # tests
graft slots                                                   # the 13 advisories
graft check  examples/patches/jinja2-xmlattr-incomplete.json  # watch the shipped fix break
graft export examples/patches/jinja2-xmlattr-complete.json    # installable wheel plus evidence
graft replay docs/results/localnet-evidence.jsonl --network docs/results/localnet-network.json
```

Full demo on a local chain, about five minutes:

```bash
git clone https://github.com/opentensor/subtensor && cd subtensor
./scripts/localnet.sh            # first build takes a while
python demo/run.py               # from this repository, in a second terminal
```

Each run registers a new subnet, and the chain doubles the price each time. Runs also raise the price later subnets open at. If a run fails with "Insufficient funds" or "Stake amount is too low", restart `localnet.sh` for a fresh chain.

Testnet: [docs/guides/testnet.md](docs/guides/testnet.md).

## Attacks we considered

| Attack | Answer | Tested |
|---|---|---|
| Submit a bad patch, break it from a second key | Bond at least equal to the bounty, author barred, one bond never covers two bounties | property test, live chain |
| Copy the winner | An equal patch earns nothing | live chain |
| Copy the winner and shave a line | The improver earns only the share of cost removed, and many small steps earn no more than one | unit test |
| Hide code with encodings, carriage returns or long lines | Cost is measured on the parsed program, disguised source is refused | unit test |
| Answer randomly so no break repeats | Instability counts as a break | unit test |
| Forge results, flood logs, burn CPU | Output is checked as hostile, work per round is capped | unit test |
| Steal a break or patch from the mempool | Commit then reveal, commitment bound to the hotkey | unit test |
| Smuggle code in a patch | Only existing `.py` files, new capabilities refused, authored lines cost five times more | live chain |
| Return nothing, "fixing" the bug by removing the feature | Differential check against the old release | unit test |
| Breakers sleep and everything "survives" | Planted controls, detection rate published | live chain |

## What is trusted, mocked or missing

- **No testnet deployment yet.** The run above used a private chain.
- Historical fixes are public, so the demo proves the mechanism and not miner skill.
- The predicate author is trusted. A weak predicate gives weak assurance.
- The chain cannot slash. A broken author who keeps earning validator dividends slowly recovers the bond. The owner sets the release rate to 1/50 to make that expensive.
- Break inputs are public once revealed. The reference miner never submits an input that breaks the official fix, but the protocol cannot stop someone else from doing so.
- Validators should run the same Python minor version. The sandbox and the signing key currently share a host.
- Controls are chosen by the operator, who could leak them.
- CPU limits depend on hardware, so a patch tuned to the edge could split validators.
- Weight commit-reveal is off in the local demo because that machine cannot reach drand.
- Collateral damage is only detected where the old and official fixed releases agree. Behaviour that upstream changed for other reasons is not checked.
- The mistune 0.7.4 wheel ships a stale 0.7.3 package that shadows its own module, so that slot tests what users really import and not the advertised source.
- Pure-Python packages only.

## Prior work

Everything here was written during the hackathon with AI coding agents. No earlier code was reused. Dependencies: the `bittensor` SDK, `bubblewrap` and GNU `patch`. Ideas were chosen in a simulated expert tournament, recorded in [docs/process](docs/process/01-tournament.md); its "judges" are AI personas, not real people.
