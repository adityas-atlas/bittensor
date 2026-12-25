# Third pass: sell what no model can produce

The user looked at FalsePass as an investor and asked one question: why build something every new model release makes cheaper? They were right. This file records why we missed it, what we changed, and what won.

## 1. Why we missed it

| Mistake | How it misled us |
|---|---|
| **Our first test was "an answer is cheap to check".** | That is also the recipe for training a model. Any task with a cheap automatic check is on the list of things labs teach next. We were selecting for our own obsolescence. |
| We scored a snapshot | No criterion asked about 2028 |
| Every simulated judge got our criteria | They argued inside our frame, so nobody attacked the frame |
| We kept reusing what was built | Graft's sandbox made FalsePass look cheap and safe |
| **Our own data said so** | One model alone found 20 of 26. We presented that as "the crowd adds 6" and should have read it as "one model is nearly enough" |

## 2. New filter, applied before any scoring

1. The miner supplies something a model 100 times smarter, in one data centre, could not: place, time, custody, capital.
2. Demand grows as AI spreads.
3. It breaks if one company does it all.
4. A stranger with 100 names cannot fake it, because of physics, money or mathematics.
5. Someone already pays for a worse version.
6. It runs in 24 days on cheap servers.
7. It accumulates something that cannot be backfilled.

## 3. 45 wild ideas, 12 survivors, 6 finalists

Three agents each worked from one angle (physics and place; money and trust; problems AI creates). They killed 33 of their own 45 ideas. Examples of what died and why: dating audio by mains hum (one recording covers a whole grid), licensed humans who take the blame (a validator cannot check a legal promise), live humans approving agent actions (AI fakes that next).

Two hostile judges scored six finalists:

| Finalist | Investor view | Hackathon view | Cause of death |
|---|---|---|---|
| **Lightfence**, proof of where a chip is | 54 | 70 | **It locates a key, not a machine. A $5 relay beats it** |
| Victim's Eye, see scam pages as victims do | 51 | 56 | Proxy sellers already have the connections |
| Canary Vault, miners' money behind your lock | 48 | 57 | Thieves rob the big pool first |
| Shared Trench, find hidden common cables | 46 | 44 | Delay suggests, it does not prove |
| Last Words, archive of what AI said | 41 | 57 | One company with proxies suffices |
| Guess Meter, strangers count PIN guesses | 40 | 50 | Phones do it free in hardware |

The timing looked perfect for Lightfence: Congress passed chip location checks that same week. It was still the wrong product.

## 4. The critique that made the product

"You prove where the key is." So stop locating a key and **locate the data**. A relay that wants to answer for a file must hold the file, and then a copy really is there, which is all the customer wanted. Traits merged:

| From | Kept |
|---|---|
| Lightfence | Distance measured by light |
| Slow Hands (an agent's brake) | Deletion that waits, and that an offline key can stop |
| Shared Trench | The question "do these two fail together?" |
| Last Words | A signed history nobody can backfill |

Second hostile review: **73 on the hackathon weights with its fixes (64 without), 53 as an investment.** It agreed with "build this" and with little of our first draft. We changed: restore drills, unpaid files entering the hold, priority for older miners, honest wording about owners.

## 5. Against the filter

| Test | Result |
|---|---|
| AI cannot supply it | Yes. No model can put a copy on another continent |
| Demand grows with AI | Yes, through one chain: more agents hold more production credentials, so more data can be erased at machine speed |
| One company cannot | **Partly.** One company can own three sites. It cannot be independent of itself: one breach, one court order, one closed account |
| 100 names cannot fake it | Yes for the bytes. **No for ownership:** one person can run miners on three continents |
| Someone pays already | Yes. Backup is an old, large budget. Nobody we found sells *measured* separation, which may mean nobody asks |
| 24 days | Built, see the README |
| Accumulates | Signed audit history, digests on chain |

## 6. What the demo taught us

Each of these was a design fault, found by running it, and fixed at the source:

- Stand-ins guessed whether the first miner was failing, and guessed wrong. Validators now publish verdicts and miners act on those.
- Benching a failed miner left files unpaid every fourth round. The next in line is now tested in the same round.
- **The veto went through the operator.** When the operator died, so did the veto. It now goes straight to every node.

Then a hostile review of the code reproduced twelve faults, five of them critical. Every one is fixed, and the fixes are covered by tests. The worst three:

- **Three ordinary restarts could erase a file everywhere.** No attacker needed. A miner now drops a file only after someone ahead of it has given it back.
- **A hacked operator could date a deletion a month back** and skip the hold.
- **One malformed file stopped every validator.**

The demo on the repaired code then showed two more small faults, also fixed: miners deleted a file while its last audit was still running, and an uploader kept waiting for a miner that refused.

The first demo passed with all twelve faults inside. A demo shows that the story works, not that the product does.

## 7. What would prove this wrong

- Ten software companies with agents in production are asked for a $49 prepayment and fewer than two pay.
- They answer "a second cloud account with Object Lock is enough". For many it is.

Judges here are language models. Their scores are critique, not market evidence. Web facts come from search results; this environment could not open most pages directly.
