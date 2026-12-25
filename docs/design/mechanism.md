# Graft mechanism

**Commodity:** a minimal security backport for a pinned version, with a measured record of strangers failing to break it.

## Slot
One public advisory on one pinned release of a pure-Python package. It holds the old release, the fixed release, a seed exploit, benign inputs, a closed input vocabulary, and a predicate that runs outside the sandbox. Everything is pinned by SHA-256.

## Two jobs, open to any hotkey
- **FIX:** submit new text for existing `.py` files. Validators compute the diff themselves, so no hostile diff is parsed.
- **BREAK:** submit up to eight JSON inputs against one slot. They are tried on every standing patch.

## Verdicts are reruns
Run one input on old, patched and fixed.

| Finding | Condition | Result |
|---|---|---|
| Hole still open | predicate fails on patched, holds on fixed | patch broken |
| Collateral damage | old equals fixed, patched differs | patch broken |
| Unstable | patched gives different answers to one input, both releases do not | patch broken |
| Upstream hole | predicate fails on fixed | not paid. The reference miner never submits one, but reveals are public, so the protocol cannot prevent disclosure |

Every valid break joins that slot's gate permanently.

## Cost
`added + removed + 5 x authored`, counted in lines of the **parsed** program (`ast.unparse`), with one unit per started 100 characters. Layout, comments and joined lines therefore cannot change it. A line is *authored* if it does not appear in the fixed release. Source must be plain UTF-8 with newline line ends, so what a reviewer sees is what Python compiles. Cost only ranks patches that survive.

## Payment
A round budget splits into a FIX pool and a BREAK pool. Anything unearned is burned.

1. **Champion credit is held for H rounds.** If the patch breaks first, its author gets none of it. When no patch is left, it burns.
2. **The bounty B is flat from the first round.** It does not grow with patch age, so waiting only risks losing the race.
3. **FIX hotkeys must hold native locked collateral of at least B.** A broken author is barred: weight zero from then on. The chain has no slashing. It releases collateral at a rate k per alpha the hotkey earns, and validator dividends count as earnings, so the owner sets `collateral_drain_ratio` to 1/50 before anyone bonds: a broken author must earn 50 B from other work to recover B.
4. **A cheaper patch is paid for what it removes.** Reveals are public, so winner-takes-all would pay whoever copies the leader and shaves a line. Instead a slot's credit is split along the chain of improvements: with costs 20 then 14, the improver gets 6/20 and the first author keeps 14/20. Shares telescope, so splitting one improvement across many keys earns nothing extra. Each step must save at least 10 percent. The split counts only patches still standing when the credit is paid, so a bad early patch cannot keep a good one's share.
5. **The free automatic incumbent earns nothing.** A miner is paid only when it is broken, cannot be built, or is beaten on cost by 10 percent.
6. **Controls.** The operator enters known-bad patches through ordinary bonded hotkeys, with a prior hash commitment that they are controls. The share breakers catch is published beside every surviving patch.

### Why the bond exists
Without it, one party submits a flawed patch from key 1, breaks it from key 2 and collects B with nothing useful delivered. A constant purse only caps that theft. With `bond >= B` the pair nets at most zero, except for a party that keeps earning validator dividends on the barred hotkey. For them the bond is a long time lock and not a loss. We found this by running on a real chain, where bonds at the default k = 1 drained from 101 to 87 alpha within minutes. A validator-side rule (no bounty for breaks of hotkeys that earn dividends) is the next step if it is ever exploited.

### Why controls exist
"Survived 40 attempts" means nothing if nobody competent was trying. Controls turn silence into a measurement: breaker sensitivity.

## Bounded work and hostile output
- Per slot and round: 32 distinct inputs, taken in turn from each breaker, against at most 8 standing patches, 3 runs each, 3 CPU seconds per run. The worst case is about 40 minutes, inside a 72 minute round. A flood of breakers can crowd out others only by paying for that many registrations.
- Patched code shares a process with the runner, so its output is treated as hostile: one small object of a fixed shape, or it counts as no answer. A predicate that cannot read a result is not satisfied by it. Output and logs go to size-limited files.
- Each input runs in its own process, so a patch cannot recognise a batch.

## What stays trusted
- CPU limits depend on hardware. A patch tuned to the edge of the limit could split validators. Yuma consensus clips a minority, and the evidence log shows which verdict differed. Counting instructions would remove this and is future work.
- The author of each predicate. A weak predicate gives weak assurance.
- The Python interpreter and the sandbox (bubblewrap, no network, resource limits, keys currently on the same host).
- The operator's choice of controls. An operator could leak them, which would inflate sensitivity.
- A patch can detect that it is being tested. New capabilities and introspection are refused by an AST check and authored lines are flagged for a human. This reduces the risk and does not remove it.
