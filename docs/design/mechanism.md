# Antipode mechanism

**Commodity:** a kept copy of an encrypted file, in a region, that comes back on demand.

## One round

1. Every validator reads the chain at the same block, so all of them work from the same miners, files and block hashes.
2. For each file and region the miners are ranked: `sha256(file id, region, hotkey, hash of block max(file born, miner joined) + 1)`. Miners that joined after the file queue behind those that were there.
3. The first in line signs a random number with its hotkey, so nobody is paid for someone else's address.
4. It then gets 40 questions for random pieces of 1,024 bytes, each with its hash path, and must give back one random megabyte. There is no warning, and files come in random order.
5. All regions of a file are timed together. If one miner fails, the next is tested, **and all other regions are timed again**, so one copy cannot be carried from region to region between audits. At most eight candidates.
6. The first that passes earns `megabytes x fixed price`. The rest of the emission goes to the owner's UID, whose miner share the chain burns ([source](https://github.com/opentensor/subtensor/blob/main/pallets/subtensor/src/coinbase/run_coinbase.rs)).
7. The validator signs its receipts, serves them, and commits their hash on chain.

A miner fails if one piece is wrong or missing, if the **first** answer is late, if more than one in ten is late, or if the megabyte takes longer than 5 seconds. A miner that stalls three times is not waited for again that round.

Stand-ins follow the validators: when most of the active stake refuses a miner, the next in line fetches the file. A miner lets go of a living file only after someone ahead of it has given it back in a test.

## What an audit proves

| Fact | Source |
|---|---|
| An answer after T ms came from within `149.9 x T` km | Speed of light in vacuum. Fibre is a third slower, so the truth is nearer |
| 40 of 40 on time: at least 84% of the file was that near | [Clopper and Pearson, 1934](https://doi.org/10.1093/biomet/26.4.404), 99% one sided, corrected for up to eight candidates |
| The piece belongs to the file | Hash tree as in [RFC 9162](https://www.rfc-editor.org/rfc/rfc9162) |
| Two circles do not touch: two copies exist | Straight line through the Earth between anchors, minus both radii |

With a 15 ms limit each circle has a radius of 2,248 km, and Frankfurt and Virginia are still apart. The program refuses a network whose regions could be served by one copy. The stopwatch runs on the validator's anchor, never on the miner.

## Deletion

```mermaid
stateDiagram-v2
  direction LR
  [*] --> Kept: stored and paid
  Kept --> Waiting: owner key asks,<br/>or payment ends
  Waiting --> Kept: offline key vetoes,<br/>or payment resumes
  Waiting --> Gone: hold ends (30 days)
  Gone --> [*]
  classDef ok fill:#cfe8d8,stroke:#1d6b45,color:#123
  classDef wait fill:#fbe3bf,stroke:#a86400,color:#321
  classDef gone fill:#f6d0cc,stroke:#b3261e,color:#311
  class Kept ok
  class Waiting wait
  class Gone gone
```

- After one veto only the offline key can delete. A thief cannot ask again.
- A veto goes straight to every node, and nodes pass it on, so neither a dead nor a hacked operator can hold it back.
- A deletion that readers see late starts its hold when they see it. A hacked operator cannot date it a month back.
- Each request of the offline key carries a rising number, so old ones cannot be sent again.
- To restore, a customer asks every node for its file list and believes none of them. A file's id is the hash of its description, so a false list can neither hide nor fake one.
- The live server holds only a public lock key. It can make backups. It cannot read them.

## Attacks

| Attack | What stops it |
|---|---|
| One disk sold as three copies | Distance. All regions are timed together |
| Relay near the anchor | It must hold the pieces, and then the copy is there |
| Keep 90% of the file | 40 random pieces: caught 98.5% of rounds, and one miss is a fail |
| Send answers before the question arrives | Files have at least 1,024 pieces, so guessing 40 times fails |
| Fetch the whole file when the first question comes | The first answer must be on time. A cheat can still fetch it then for the validators that ask later. That costs the full file in traffic every round, 20 times a day, and storing is cheaper |
| Commit an honest miner's address | The node signs with its own hotkey |
| Fetch pieces from another miner on demand | Too slow across regions. **Inside one region two miners may share a disk.** The customer still has one copy there, as paid for |
| Hold the file hostage | Restore drill, a random megabyte per audit |
| 100 names | Pay is per byte and one miner per slot, so names add nothing |
| Pick a hotkey that wins a certain file | The draw uses a block hash from after both exist |
| Join late and displace the holder | Newcomers queue behind |
| Store junk to earn | The operator admits paid files only. Price must stay below the customer's fee |
| A small validator that shouts first or claims a future round | Miners count all active stake and take the round from the chain |
| Lying validator | Yuma consensus clips it. Receipts are signed, and anyone can repeat the measurement with `antipode verify` |
| Hacked operator | Cannot sign for customers. The log is hash chained and committed on chain. It can refuse service |

## Not solved

- **Owners.** One person may run miners in all regions.
- The operator decides which files are paid for. A fee check on chain is not built.
- A miner can serve anchors and refuse one customer. Two other regions remain.
- A thief on the live server can swap the public lock key, and **future** backups would then be unreadable. Test a restore now and then.
- Files are handled in memory, so a few gigabytes each is the practical limit today.
- Large floods of traffic against a miner. It needs the usual protection of its host.
- If the offline kit is lost, the backups are unreadable for ever.
