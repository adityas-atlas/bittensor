# FalsePass: pitch and go to market

**Send us a coding task. We return a wrong answer your tests accept, and the check that stops it.**

## Problem
Coding models are trained and ranked on tasks graded by tests. A loose test rewards wrong code. Published audits keep finding this: UTBoost found that 28.4% and 15.7% of passing patches on two SWE-bench leaderboards were wrong, and Hacker-Fixer found 16% of 1,968 terminal tasks exploitable. We saw it ourselves: Jinja2's own security test checks seven characters and really tests one.

## Buyer
The person responsible for quality at a company that sells training tasks to AI labs. Tasks reportedly sell for $200 to $2,000 each, so one rejected batch costs more than an audit.

## Offer
| Stage | What they get | Price hypothesis, untested |
|---|---|---|
| Entry | 50 retired or public tasks attacked for two weeks | pay per proven false pass, nothing if we find none |
| Core | A gate before shipping: every new task is attacked first | 5 to 10% of the task's sale price |
| Later | Hardened checks delivered with each task | included |

## Why not just run a script?
We did. Our free search finds 5 false passes on five jobs. Three model miners found 26 more. The free results are built in as unpaid checks, so buyers pay only for what a script misses.

## Why Bittensor
- Finding is hard and checking takes seconds.
- Searchers differ. The best single miner missed 6 of 26.
- Most attempts fail, so paying only for proof is cheaper than paying for time.
- **Nobody has to trust the finder.** A patch from a stranger is a risk. A counterexample from a stranger is just an input you can run.

This is a plausible advantage, not a proven one. A single company could run the same bounty. With emissions at zero it is still a business: a fee per proof.

## Competition
| | Difference |
|---|---|
| A lab's own model loop | Strong, and private. We must find what it misses. This is the test that decides whether we have a business |
| Audit tools and environment platforms | Find problems with fixed methods. We pay per proof, open to any method |
| Benchmark subnets | Rank models or agents on a benchmark. We attack the benchmark |

## Token
A proof earns a fixed share of emission for three rounds. Price per job follows the fee, so a job should never emit more than it brings in. Unearned emission burns.

## Roadmap
| When | Milestone | Stop if |
|---|---|---|
| Before submission | Testnet NetUID, outside miners invited | |
| Month 1 | One vendor's sample audited | no vendor shares a sample |
| Month 2 | Side by side test against one strong private loop at equal compute | the market finds no more than the loop |
| Month 3 | Closed miner pool for private tasks | |
| Later | JavaScript, then any task with an automatic grader | |

## Still unproven
No customer interview has been done and no price has been tested. The jobs so far are open source security fixes, not lab tasks.
