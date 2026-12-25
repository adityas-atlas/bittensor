# Protocol facts from primary source

Read directly from `opentensor/subtensor` at commit `4b4224f` (24 Dec 2026). Prefer these over any web article.

- **Emission between subnets is price based.** Share of EMA alpha price, passed through a gate whose midpoint is the 32nd highest share. Weak subnets are squeezed smoothly. Burning miner emission does not change the subnet's share. Source: `docs/concepts/emissions.mdx`.
- **Split inside a subnet** defaults to 18 owner / 41 miner / 41 validator and is owner-settable within bounds (owner at most 33, validator at most 50, miner at least 33).
- **Two epoch modes.** Yuma (default, stake-weighted consensus across validators) and Null (a single elected validator's integer row decides miner pay, up to 2,500 UIDs). Source: `docs/guides/null-consensus.mdx`.
- **What Null changes for design.** Consensus no longer catches a dishonest validator. A Null subnet is one trusted scorer unless scoring is publicly recomputable. That is an open gap the protocol itself created.
- **Multiple mechanisms** per subnet: default global limit 2; each has its own weight row and emission share. Yuma needs UIDs x mechanisms at most 256.
- **Timelocked weights** auto-reveal through drand; no manual reveal. Channel commitments let a hotkey publish payloads per mechanism and channel.
- **Subnet registration** locks at least 1,000 TAO on mainnet and is rate limited, so a hackathon entry realistically runs on testnet or localnet.
- **Local chain** can be built from source in fast-block mode, with a funded dev account.
- **Native miner collateral.** A share of the registration price is locked and only released by earning emission; miners can add more and set a floor; validators can refuse to score hotkeys below a required bond. The chain does not slash; earning zero weight freezes the bond in practice. Source: `docs/guides/mining/collateral.mdx`.
- **Channel commitments** hold up to 512 bytes of plaintext, or a drand-timelocked payload the chain reveals at a chosen round, per hotkey, mechanism and channel, with an optional burn price. Sealed-bid and commit-before-truth designs therefore need no custom cryptography.
- **Local build finding:** this session compiles the official node from source, so chain behaviour can be demonstrated without testnet access.
