# Demo video, 2:45

Record a terminal and `docs/index.html`. Plain voice, no music.

| Time | Screen | Say |
|---|---|---|
| 0:00 | Page, the Jinja2 test | "This is a real security test. It tries seven dangerous characters. Look closer: every attack also has an equals sign." |
| 0:15 | `falsepass grade examples/only-equals.json` | "So here is a wrong fix that only blocks equals signs. All 551 official tests pass. The hole is still open. An AI trained on this task would be rewarded for that." |
| 0:40 | README diagram | "FalsePass pays miners to find these. A claim is a wrong answer the tests accept, and one input that proves it. Validators rerun it." |
| 1:00 | `python demo/run.py`, sped up | "A real Subtensor chain. Two finders are paid. The copier gets nothing, because the first proof is now a test. A right answer sold as wrong, a hidden backdoor, an answer that peeks at its surroundings: all refused." |
| 1:40 | Page, chart | "Could a script do this? Ours finds five. Three AI miners found 26 more, and the best of them missed six that the others caught. That is why this is a market." |
| 2:05 | `falsepass pack`, then the pack's test failing on the wrong answer | "The buyer gets new tests and the wrong answers behind them." |
| 2:20 | Page, limits | "What we have not done: sell it. The first customer is a company that sells training tasks to AI labs." |
| 2:35 | Testnet NetUID | "It is live on testnet, NetUID ___. Bring a task, and we will pay people to fool it." |

Do not record the last line until the NetUID exists.
