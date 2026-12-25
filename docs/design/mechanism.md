# FalsePass mechanism

**Commodity:** a proven false pass. That is a wrong answer that a task's own tests accept, and one input that shows it is wrong.

## Job
| Part | Where it comes from |
|---|---|
| Original code, fixed release, official tests | PyPI, pinned by SHA-256 |
| `required.json` | The official tests that the fixed release and the reference answer both pass, every time |
| `reference.json` | A right answer that differs from the official fix |
| `policy.py`, `probe.py` | The written rule, which runs outside the sandbox, and how an input reaches the library |
| `baseline.json` | False passes the free search already found |

A job is only used if the official tests reject the original code. Otherwise "the tests accept a wrong answer" is trivially true.

## Claim
`{job, edits, input}`. Edits are line changes to existing `.py` files, so no hostile diff is parsed. A claim is hashed in the first half of a round and revealed in the second. The hash covers the hotkey, so a copied hash cannot be opened.

A claim is settled in this order, cheapest first:

1. The edits apply, parse and add no new capability: imports, introspection, `open`, `eval`, or sources of randomness such as `random` and `time`. What the official fix or the reference answer needed is allowed.
2. The answer is **no larger than the reference answer**.
3. On the input, the answer is wrong: a missed bug or a regression.
4. No earlier check rejects it. Checks are the seed, the benign inputs, the free search's results and every proof paid so far.
5. It passes every required official test, **and the input is asked again as the last test of that same run, with the same verdict.** Otherwise an answer could notice pytest, behave for the tests and misbehave for the claim.

### Why the size rule exists
Any finite test suite accepts a right answer with one secret special case added. So without this rule a miner could print false passes forever, and none of them would say anything about the tests. A planted case is extra code on top of a right answer. A natural mistake usually does less than a right answer, not more. Size is the exact edit distance between the parsed programs. A name or operator counts one and each character of a literal counts one, so nothing hides in a long string or a short name. The measurement stops as soon as the limit is passed ([Myers, 1986](https://doi.org/10.1007/BF01840446)), so a hostile answer cannot stall a validator.

The rule costs something: 4 of our 22 hand-written wrong answers are honest mistakes that happen to be longer than the key. They are refused. It is also only as tight as the reference answer, so a wordy reference leaves room for planted cases. The cap of eight paid proofs per job limits that loss.

### Why each proof is paid once
A paid input becomes a check in the same round, in commitment order. A copy, or a second answer with the same hole, is now caught. No similarity score is needed.

## Payment
- A proof earns the job's fixed `price` for three rounds. If more is owed than the budget, everyone is scaled down.
- At most eight proofs per job are ever paid, so a job has a known maximum cost: `8 x 3 x price`.
- Whatever is not earned goes to the owner UID, whose miner share the chain burns.
- The operator should set `price` so that a job never emits more than its buyer paid. The code does not enforce this. It matters because a job author who also mines could otherwise plant weak tests and collect emissions.

There is no bond. A false claim earns nothing and harms nobody, so the only cost to control is validator time.

## Bounded work and hostile output
- The official suite runs at most 16 times per job and round, 30 CPU seconds each. With seven jobs that is at most 56 minutes on one core, inside a 72 minute round. Everything before it is seconds per claim, and a hotkey has one claim per round.
- Those runs could be used up on purpose. Anyone can run the official tests at home, so a hotkey whose claim they refuse goes last in every later round. Blocking honest miners again needs a fresh set of registrations each time.
- An answer shares a process with the test runner, so its output is treated as hostile and size limited. What it prints is discarded.
- Each input runs in its own process, so an answer cannot recognise a batch.
- Running out of time never proves a claim, because it depends on the machine. As a check it still rejects.

## Agreement
Every participant starts at the first round any job was open. A late starter would miss earlier proofs and pay a copier, so it must replay from the start or stop.

All state is a pure function of public bytes. `falsepass replay` recomputes every verdict and payment from an evidence log, and a test does the same with the recorded run.

## What stays trusted
- The author of the rule and the reference answer.
- The Python interpreter and the sandbox (bubblewrap, no network, resource limits).
- An answer that is right during the tests and wrong both in a fresh process and at the end of the test run would still pass. That needs extra code, which the size rule makes expensive.
- Hardware speed near the CPU limit. Yuma consensus clips a minority, and the log shows which verdict differed.

## What an adversarial review found
Before release, a separate AI agent was told to earn without finding a weakness. It reproduced seven problems. All are fixed at the source and covered by tests, except where noted.

| Problem | Fix |
|---|---|
| Printing `bwrap:` looked like a sandbox failure and stopped every validator | Library output no longer shares a channel with the sandbox's errors |
| An answer could notice pytest and fake a false pass | The input is asked again inside the official run |
| `__builtins__['eval']` passed the capability check | Double underscore names and randomness are refused |
| Measuring a repeated line took 38 seconds | Bounded distance instead of a quadratic comparison |
| 16 junk claims blocked an honest one | Refused hotkeys go last. One round can still be blocked |
| A validator that started late paid a copier | Everyone starts at the first round, or stops |
| Size differed between Python versions | Only Python 3.13 is supported |

An answer that is wrong only some of the time can still split validators. Known sources of randomness are refused, but the list may not be complete.
