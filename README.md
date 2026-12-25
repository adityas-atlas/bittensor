# FalsePass

**A Bittensor subnet that pays for proof that a coding task accepts a wrong answer.** Track 1, 2026 Bittensor Global Hackathon.

AI labs train and score coding models on tasks that are graded by tests. When the tests accept a wrong answer, the model is rewarded for being wrong. FalsePass miners are paid for one thing: a wrong answer those tests accept, plus one input that shows it is wrong. Validators have no opinion. They rerun code.

## One real example

Jinja2 fixed a security hole where an attribute name could smuggle in more HTML. Its official test tries seven forbidden characters:

```python
@pytest.mark.parametrize("sep", ("\t", "\n", "\f", " ", "/", ">", "="))
def test_xmlattr_key_invalid(self, env, sep):
    ...render(key=f"class{sep}onclick=alert(1)")
```

Every payload also contains `=`. So an answer that refuses **only** `=` passes all seven tests, and all 551 official tests we run. A space, a tab or a slash still smuggles in `onclick`. Try it:

```console
$ falsepass grade examples/only-equals.json
official tests: ACCEPT, all 551 pass
hardened tests: REJECT, wrong on {"attrs": {"data-x": null, "hre\u0000\r\n\r\n": ...
```

Our free search tool found this. It is a gap in a test, not a new vulnerability.

## Measured, including the unflattering parts

Seven real Python security fixes, each graded by the project's own test suite. Three language model miners, a small, a medium and a large one, then attacked five of them. They worked blind: they could not see each other's work or our examples.

| Who searched the same five jobs | Proven false passes |
|---|---|
| Free search tool, no model | 5 |
| Small model | 3 beyond the tool |
| Medium model | 15 beyond the tool |
| Large model | 20 beyond the tool, its limit of 4 per job |
| **All three pooled, duplicates refused** | **26 distinct, beyond the tool** |

What this supports: searchers differ. The strongest miner alone missed 6 of the 26, and in the open market the medium one would have earned 8 payments.

What it does not support:

- It is one run, on five jobs, with models from one family. A longer run by one strong miner might close the gap.
- The small model added nothing the others had not found.
- Some claims are contrived, for example an answer that escapes only the first two brackets. Most are ordinary mistakes: fixing `format` and forgetting `format_map`, or escaping `<style>` and forgetting `<title>`.
- These are open source test suites, not a lab's training tasks. We have not audited one of those yet.
- We looked at 13 fixes and kept 7. In the others the official tests did not run in our setup, or did not notice the original bug.

Data: [model-claims.json](docs/results/model-claims.json), [market.json](docs/results/market.json). Recompute with `python tools/market.py docs/results/model-claims.json out.json`.

## On a real chain

Eight miners and two validators on a private Subtensor network built from the official source ([evidence](docs/results/localnet-evidence.jsonl)):

| Miner | What it did | Outcome |
|---|---|---|
| finder, second | Two different wrong answers the official tests accept | paid |
| search | The free tool, with its known results switched off for this demo | paid twice |
| copier | Repeated the finder's claim one round later | refused, already caught |
| honest | Sold a right answer as wrong | refused, behaves like the answer key |
| backdoor | Hid a special case in a right answer | refused, larger than the right answer |
| peeker | Imported `sys` to look at its surroundings | refused, new capability |
| guesser | A wrong answer the official tests do notice | refused |

Both validators computed identical verdicts and weights. The chain accepted every weight. Everything unearned was burned.

## How it works

```mermaid
flowchart LR
  J[Job<br/>original code, official tests,<br/>answer key]:::job --> M[Miner<br/>finds a wrong answer<br/>and one input]:::miner
  M -->|hash, then reveal| C[(Subtensor<br/>channel commitments)]:::chain
  C --> V[Validators rerun it<br/>in a sandbox]:::val
  V -->|official tests accept it<br/>and it is wrong| P[Paid]:::pay
  V -->|anything else| R[Refused, with the reason]:::no
  P --> H[The input becomes a check<br/>every later claim must survive]:::job
  H --> J
  P --> B[Buyer gets the checks<br/>and the wrong answers]:::buyer
  classDef job fill:#e8e2d0,stroke:#7a6a3a,color:#222
  classDef miner fill:#cfe8d8,stroke:#1d6b45,color:#123
  classDef chain fill:#cfdff2,stroke:#2b5c94,color:#123
  classDef val fill:#e3d6f0,stroke:#6a3fa0,color:#213
  classDef pay fill:#cfe8d8,stroke:#1d6b45,color:#123
  classDef no fill:#f6d0cc,stroke:#b3261e,color:#311
  classDef buyer fill:#fbe3bf,stroke:#a86400,color:#321
```

"Wrong" has only two meanings, and both are reruns of three programs:

| Kind | Condition |
|---|---|
| Missed bug | The written rule holds for the official fix and fails for the answer |
| Regression | The original and the official fix agree, and the answer differs |

An answer that differs from the key in any other way gets no verdict. A different right design is not a wrong one.

Full rules and reasoning: [docs/design/mechanism.md](docs/design/mechanism.md). Why this product and not the first one we built: [docs/process/02-market-first.md](docs/process/02-market-first.md).

## Run it

Needs Linux, Python 3.13 and `bubblewrap`.

```bash
pip install -e ".[dev]"
pytest -n 4                                      # a few minutes: it runs seven real test suites
falsepass jobs                                   # the seven jobs
falsepass grade examples/only-equals.json        # official tests against hardened tests
falsepass grade examples/right.json              # a right answer passes both
falsepass pack  jinja2-2.11.3-xmlattr            # what a buyer receives
falsepass replay docs/results/localnet-evidence.jsonl --network docs/results/localnet-network.json
```

Full demo on a local chain, about four minutes:

```bash
git clone https://github.com/opentensor/subtensor && cd subtensor
./scripts/localnet.sh            # first build takes a while
python demo/run.py               # from this repository, in a second terminal
```

Testnet: [docs/guides/testnet.md](docs/guides/testnet.md).

## What is trusted, mocked or missing

- **No testnet deployment yet.** The run above used a private chain.
- **No customer yet.** Nobody has given us a private task or named a price.
- The job author is trusted: the written rule and the answer key decide what "wrong" means.
- Tasks are public here. Open miners see the task, so exclusive private tasks need a closed miner pool, which is not built.
- FalsePass finds tests that are too loose. It does not find tests that are too strict, which OpenAI's audit found to be more common.
- Hardened tests are better, not complete. Regression checks can be stricter than a buyer wants, so the pack labels each check by kind.
- Validators must run Python 3.13, because the list of passing official tests was recorded there.
- The sandbox and the signing key share a host today.
- Weight commit-reveal is off in the local demo because that machine cannot reach drand.
- Pure Python packages only.

## Prior work

Everything here was written during the hackathon with AI coding agents. No earlier code was reused. The first version of this repository was Graft, a market for security backports. Its sandbox, comparison engine and chain transport live on here; the git history shows the change. Dependencies: the `bittensor` SDK and `bubblewrap`. Ideas were chosen with simulated judges, which are AI personas, not real people.
