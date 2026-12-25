# Second pass: start from the market, then ask whether Bittensor helps

The first tournament ([01](01-tournament.md)) picked Graft, a market for security backports. It worked technically. This pass asked harder questions and changed the product. Judges here are language models and me, the author's agent; scores are critique, not market evidence.

## 1. What the market pays for now

| Need | Evidence we found | Weakness |
|---|---|---|
| Training tasks for coding models, and tasks whose tests are right | Tasks sell for a reported $200 to $2,000, four to five times that if exclusive. OpenAI found 59.4% of 138 hard SWE-bench Verified tasks flawed. UTBoost found wrong patches among 28.4% and 15.7% of passing ones on two leaderboards. Hacker-Fixer found 16% of 1,968 terminal tasks exploitable | Few buyers, much work done in house, buyers want secrecy |
| Compute | Large and proven | Crowded on Bittensor already, needs capital |
| Fixes for old dependencies | Vendors sell this today | Buyers want one accountable supplier |

Note against ourselves: most flaws in the OpenAI audit were tests that reject right answers. FalsePass finds the opposite flaw, tests that accept wrong ones.

## 2. When does Bittensor help?

We found **no verified case of a customer who bought from a subnet something an ordinary company could not have supplied.** So the claim has to be argued from first principles. An open, permissionless market is a real advantage only if all five hold:

1. Checking an answer is automatic and far cheaper than finding it.
2. The skill is scattered: different searchers find different things.
3. Many attempts are wasted, so paying only for hits beats salaries.
4. The buyer needs no trust in who found it, because the evidence reruns.
5. It would still make sense with token emissions at zero.

| Idea | 1 | 2 | 3 | 4 | 5 |
|---|---|---|---|---|---|
| **FalsePass**: prove a task's tests accept a wrong answer | yes | **measured, see README** | yes | yes | bounty per proof |
| Backport: fix old releases, attack the fixes | partly | yes | yes | no, someone must run the code | weak |
| Affected: prove which versions a flaw hits | yes | likely | yes | yes | weak demand |
| Gap: better schedules with proven bounds | yes | yes | yes | yes | gains over free solvers unproven |
| ExitDepth: forecast sellable collateral | yes | likely | no | partly | few buyers |

Backport fails test 4: a stranger's *patch* must be trusted in production. A stranger's *counterexample* need not be trusted at all. That single difference is why the product changed.

**Is it a major advantage?** It is a plausible one, not a proven one. A company could run the same bounty. What the subnet adds is a pool of attackers the seller does not control, payment that no one can withhold, and evidence anyone can replay.

## 3. Ambition

| Idea | Month 1 | Year 1 | Year 5 |
|---|---|---|---|
| FalsePass | 7 jobs, one vendor sample audited | Gate before a vendor ships tasks | The usual acceptance record for any automatically graded work |
| Backport | 10 fixes | 1,000 fixes for resellers | Maintenance for abandoned software |
| Affected | 25 advisories | 5,000 version verdicts | Reference vulnerability evidence |

## 4. Scores, out of 100, official weights, everything from a cold start

| Idea | Blind judge | Mine | Mean |
|---|---|---|---|
| **FalsePass** | 71 | 72 | **71.5** |
| **Backport** | 62 | 66 | **64** |
| Gap | 59 | 62 | 60.5 |
| ExitDepth | 60 | 59 | 59.5 |
| Affected | 59 | 58 | 58.5 |
| Freeze (inputs that stall a parser) | 55 | 56 | 55.5 |
| UpgradeBreak (what an upgrade breaks) | 54 | 57 | 55.5 |
| Missing source (already on testnet by others) | 53 | 52 | 52.5 |

Third place is a tie within the noise. Gap leads it by a point but shares nothing with the first two, so we considered merging **Affected**, which shares their core: a runnable input that separates right software from wrong.

## 5. Does merging help?

The blind judge scored the full merge **63**, below FalsePass alone: two half products with different buyers. Narrowed to one buyer it scored **74**. We took traits, not products:

| From | Kept | Dropped |
|---|---|---|
| FalsePass | The market, the claim, the buyer | |
| Backport | Real security fixes as jobs, the old/answer/fixed comparison, sandbox, on-chain transport | Selling patches, bonds, planted controls |
| Affected | The proof is one small input that anyone can rerun | The version database |

## 6. What would prove this wrong

- A free or in-house search finds nearly everything the miners do. We measure this against our own free search.
- No task vendor gives us a sample or names a price. **Not tested yet. This is the largest open risk.**
