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

1. The edits apply, parse and add no new capability (imports, introspection, `open`, `eval`).
2. The answer is **no larger than the reference answer**.
3. On the input, the answer is wrong: a missed bug or a regression.
4. No earlier check rejects it. Checks are the seed, the benign inputs, the free search's results and every proof paid so far.
5. It passes every required official test.

### Why the size rule exists
Any finite test suite accepts a right answer with one secret special case added. So without this rule a miner could print false passes forever, and none of them would say anything about the tests. A planted case is extra code on top of a right answer. A natural mistake usually does less than a right answer, not more. Size is counted in changed tokens of the parsed program. Names count one and literals count their length, so nothing hides in a long string or a short name.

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
- The official suite runs at most 16 times per job and round, two CPU minutes each. Everything before it is seconds per claim, and a hotkey has one claim per round.
- An answer shares a process with the test runner, so its output is treated as hostile and size limited.
- Each input runs in its own process, so an answer cannot recognise a batch.
- Running out of time never proves a claim, because it depends on the machine. As a check it still rejects.

## Agreement
All state is a pure function of public bytes. `falsepass replay` recomputes every verdict and payment from an evidence log, and a test does the same with the recorded run.

## What stays trusted
- The author of the rule and the reference answer.
- The Python interpreter and the sandbox (bubblewrap, no network, resource limits).
- Hardware speed near the CPU limit. Yuma consensus clips a minority, and the log shows which verdict differed.
