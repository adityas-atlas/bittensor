# Demo video, 2:45

Record a terminal and `docs/index.html`. Plain voice, no music.

| Time | Screen | Say |
|---|---|---|
| 0:00 | Title | "You are pinned to an old release. The fix is only in the new one. So someone copies the diff by hand, and hopes." |
| 0:15 | `graft check examples/patches/jinja2-xmlattr-incomplete.json` | "This is the fix Jinja2 really shipped. Our fuzzer breaks it in seconds. Upstream needed a second advisory." |
| 0:40 | README diagram | "Graft pays miners for the smallest working patch, and pays other miners to break it. Validators do not have opinions. They rerun the code." |
| 1:05 | `python demo/run.py`, sped up | "A real Subtensor chain. The bad patch falls. The copier, the trojan and the unbonded miner get nothing. The good patch is paid after three rounds. The rest burns." |
| 1:45 | Page, controls row | "How do we know the breakers were awake? We planted a bad patch. They caught it." |
| 2:00 | Page, survived section | "Our fuzzer alone misses about half. A breaker that reads the code caught every one. Different breakers see different things. That is why this is a market and not one vendor." |
| 2:20 | `graft export`, then `pip install` of the wheel | "You get an installable wheel, and evidence anyone can replay with one command." |
| 2:35 | Testnet NetUID | "It is live on testnet, NetUID ___. Bring a patch, and we will pay people to break it." |

Do not record the last line until the NetUID exists.
