# Landscape: 2026 Bittensor Global Hackathon (researched 2026-12-25)

Method and limits: web search only. hackquest.io and khala.io are blocked here, so the official event page was NOT read. Most facts come from search-result summaries of third-party pages; one GitHub README was fetched. Treat numbers as leads to verify on chain or on the official page. "Inference" marks my own reasoning. "Not found" means the search did not show it, not that it does not exist.

Key source short names used below:
- [TD] https://taodaily.io/federation-launches-17000-bittensor-hackathon-across-three-builder-tracks/
- [AH] https://agihunt.info/en/p/1a29f36473c15d1cc4cd7b0f4d7
- [SK] https://github.com/abhirupinspace/Bittensor-Global-Hackathon-Track-1-Master-Repo
- [KH] https://www.khala.io/state-of-bittensor-2026-carbon-nova-404gen-reax-targon-vanta-engy

## 1. Rules, judges, dates

- Organiser: Federation (an Opentensor Foundation initiative) with HackQuest; online; $17,000. [TD]
- Official page (unread): https://www.hackquest.io/hackathons/2026-Bittensor-Global-Hackathon ; announcement https://x.com/HackQuest_/status/2126384210080571454
- Track 1, Build a Subnet, $11,000. Top 3 get Bitstarter mainnet-path consultation and fast-track incubation consideration. [SK] https://x.com/hackquest_?lang=en
- Track 2, developer tools and infrastructure, $3,000 (reported $1,500 first, $1,000 second, five $100 community prizes). [TD]
- Track 3, apps on existing subnets, $3,000. [TD] One entrant reports a bonus for using three distinct subnets https://github.com/Cubiczan/cubiczan-bittensor-market-intel
- Conflict: one TAO Daily snippet attaches $3,000 to a "subnets" track; the $11k figure is consistent with the $17k total (inference).
- Payout reported as on-chain USDC within 30 days, subject to KYC and sanctions checks. [TD]
- Track 1 deliverables: repo, demo video, live testnet NetUID, pitch/GTM, and disclosure of pre-existing work. [SK]
- Track 1 weights: incentive mechanism 30, technical execution 25, market relevance 15, Bittensor fit 10, scalability/sustainability 10, go-to-market 10. [SK] Judges reportedly focus on work done during the hackathon. [AH]
- Track 2 and 3 criteria: not found.

Dates (conflicting)
- Window 27 Nov 2026 to 12 Jan 2027; final 12 Jan 15:59 UTC+8 [SK] [TD]. Others say 11-12 Jan 23:59 UTC+8.
- Extension to 19 Jan 2027 reported [AH]; an entrant says the HackQuest page shows roster lock 19 Jan 23:59 UTC+8 https://github.com/luxedigitalnest/bittensor-observer . Plan for 12 Jan (inference).
- Checkpoint 1: 6 Dec 2026 07:59 PT (proposal) https://github.com/LevelUpWorldHub/tracejudge-subnet
- Checkpoint 2: about 21-22 Dec (working prototype). Both checkpoints have passed. One Track 3 entrant says the page does not make checkpoints an eligibility requirement https://github.com/t0mek21yt1-wq/subnetpulse (verify).
- Do not confuse with the Aug-Oct 2026 "Global Subnet Hackathon" https://www.hackquest.io/hackathons/Bittensor-Global-Subnet-Hackathon

Judges (six, per [AH]; only Bernheim corroborated by HackQuest's X account)
| Judge | Role | Likely lens (inference) |
|---|---|---|
| Paul Bernheim | Bitstarter partner/COO | fundability, mainnet path |
| Avraham | ecosystem lead, General Tensor | mining/validating operability |
| Lindsay Stone | director of program management, Yuma Group | roadmap, delivery |
| Oli | CEO, bitts_io (SN114) | subnet owner practicality |
| Max Sebti | co-founder, Score (SN44) | verification quality, enterprise customers |
| Cameron | core contributor, OpenRoboto (SN80) | technical execution |

Yuma is a DCG subsidiary that builds subnets and validates https://www.businesswire.com/news/home/20241120332472/en/DCG-Launches-Yuma-A-New-Subsidiary-Focused-on-Accelerating-Decentralized-Intelligence . Individual profiles not found.

## 2. Protocol facts for late-2026 design

- Emission split between subnets: price-based (moving-average alpha price) since June/July 2026. The Nov 2025 to Jun 2026 flow model is off. https://www.bittensor.com/releases/v431-upgrade [KH] A "TaoFlow V2" return was mentioned in an undated announcement (source URL not pinned down). Original flow model: https://x.com/opentensor/status/1999071691243429968 . Do not design around flows.
- Emission Gate (v440, about 27 Jul): demand threshold; top eight share reportedly rose from 32.8% to 52.7%. https://www.bittensor.com/releases/v440-upgrade
- Slots: cap raised 128 to 160 (22-24 Nov); gate midpoint moved from rank 32 to 48. https://x.com/taostats/status/2124905931779571732 ; 24 slots open on 10 Dec (single report) https://www.abittensorjourney.com/p/navigating-bittensor-november-2026 . A claim of 256 slots from May also circulates; treat as wrong or unverified.
- Deregistration: when full, lowest EMA price past immunity is removed. Immunity is stated as 60 days (Oct change), 4 months, or 6 months. https://learnbittensor.org/concepts/dynamic-tao/subnet-deregistration [KH] Read NetworkImmunityPeriod on chain.
- Registration cost: demand-based, doubles then decays; quoted values range widely (about 170 to 3,800 TAO, different dates). https://www.bittensor.com/docs/tx/register-subnet
- Testnet: one new subnet per 720 blocks (about 2.4 h) network-wide; entrants compete for slots. [SK] Register immediately.
- June 2026: emissions halted for 57 of 128 subnets (inactive, no code, self-mining, flow exploiters). https://ourcryptotalk.com/news/bittensor-subnet-emissions-halted-57-subnets . New subnets emit by default since about 21 Oct.
- Etao (v480): owner-set split [burn, recycle, owner, validator, miner]; burn plus recycle capped 33%, miner floor 33% at v1. https://www.bittensor.com/docs/guides/etao . Later reports show SN66 and SN120 at 92-94% burn, so floors have changed or differ by setting https://www.taooutsider.com/blog/bittensor-miner-splits-floor-gamma-recycling/
- Owner-UID miner incentive (self-burn) counts as MinerBurned and lowers the subnet's TAO share; vector burn/recycle reportedly does not (open question) https://github.com/RaoFoundation/subtensor/pull/3278 . Burned alpha still counts in issuance; recycled does not.
- Yuma: per-mechanism consensus, weights and bonds; yuma3_enabled flag; commit-reveal hashes weights and reveals later (drand timelock). Mechanism default limit 2, hard max 16; max_allowed_uids x mechanisms <= 256. https://www.bittensor.com/docs/guides/subnets https://guides.learnbittensor.org/concepts/commit-reveal
- Conviction (BIT-0011, v431+): time-weighted locks make ownership contestable; docs say transfer possible after one year if top hotkey exceeds 18% of eligible alpha. One lock per coldkey per subnet. https://www.bittensor.com/docs/guides/staking https://docs.taostats.io/docs/conviction
- Gamma (early Nov): prepaid service credits tied to alpha burns; subnets may route emissions to buy others' Gamma. [KH] https://www.tao.media/bittensor-v482-adds-coldkey-swap-merges-narrow-validator-proxies-and-miner-payout-fix/
- SDK v11 (Jul 2026): SDK and btcli are one package; Axon, Dendrite, Synapse, bt.config, bt.logging and AsyncSubtensor removed; client/intent model; old subnet template does not run. https://www.bittensor.com/docs/migration [SK]
- Post-quantum ML-DSA-44 rollout in Nov-Dec https://coinsprobe.com/bittensor-completes-20-seat-post-quantum-consensus-switch/

## 3. Live subnets (not an emission ranking; netuid mappings change, verify on chain)

Revenue figures are unaudited SubConnect or self-reported estimates https://bittensorrevenueindex.com . Network total about $70M ARR in Nov (from $28-35M in Aug) https://panews.io/articles/01a1a71b-3496-720c-862f-992fa3d6fdd8 ; emissions above $300M a year, so revenue covers roughly a quarter or less (estimates 9-23%) https://hoge.gg/bittensor-quantum-wallet-revenue-tao-treasury-2026/

| SN | Name | Work | How validators verify | External revenue (ARR) | Source |
|---|---|---|---|---|---|
|51|Lium|GPU rental|not found|$8-10M (Aug); largest|https://ownyourmind.ai/tokenomics/bittensor-subnets-where-the-revenue-is/|
|4|Targon|confidential compute, inference|TDX/SEV + NVIDIA CC attestation; seeded logprob check|$5.5-6M; $10.4M projection|https://bittensor.ai/subnets/4|
|64|Chutes|serverless inference|TEE attestation (GraVal retired)|$4-5M, later removed from index pending|https://github.com/chutesai/chutes-miner|
|53|Engy|decision/inference work|validator scores, others copy its weights|among top 3 by Nov|[KH]|
|44|Score|computer vision|not found|$1-2M; names PwC France, Reading FC|https://ownyourmind.ai/tokenomics/bittensor-subnets-where-the-revenue-is/|
|8|Vanta|prop trading signals|scored track records|$750K-1M (one source)|same|
|50|Synth|price path forecasts|CRPS vs realised 1-minute prices|adjusted down in Nov|https://github.com/unarbos/synth|
|62|Ridges|SWE agents|hidden tests|not found|https://dtaoscan.io/subnet/62|
|56|Gradients|AutoML training code|validators run the training on GPUs|not found|https://dtaoscan.io/subnet/56|
|9|IOTA|distributed pretraining|not found|not found|https://dtaoscan.io/subnet/9|
|120|Affine|RL rollouts, open model|unpublished team rule since Oct; 93% burn|not found|https://www.taooutsider.com/blog/bittensor-miner-splits-floor-gamma-recycling/|
|17|404-GEN|3D generation|team-run LLM/vision judge, renderer, code review|not found|[KH]|
|116|Carbon|model exam|accuracy exam, retired 26 Nov|fee burns|[KH]|
|60|Bitsec|code vulnerability finding|not found|scanner product, amount not found|https://simplytao.ai/subnets/60|
|54|Yanez MIID|synthetic identities for AML tests|bypass success, latency, realism|not found|https://www.yanez.ai/post/yanez-miid-subnet-bridging-ai-and-compliance-on-bittensor|
|66|Conjectures|Lean 4 proofs|proof checker; 94% burn, pivot reported|not found|https://github.com/leaftensor/conjectures|
|43|Graphite|graph/route optimisation (possible pivot)|not found|not found|https://taoswap.org/subnets/43|
|6|Numinous|forecasting agents|proper score vs market price after 7 days|not found|https://github.com/mikyoch/bittensor-subnet-analyses/blob/main/subnets/SN6_NUMINOUS_ANALYSIS.md|
|41|Sportstensor|sports market trading|dual-pool scoring (unclear)|not found|https://github.com/sportstensor/sn41|
|18|Zeus|weather/climate forecasting|error vs observations|not found|https://mechanisms.microprediction.org/landscape.html|
|14|Cacheon|GPU serving kernels|team evaluator measures speed|not found|https://www.taooutsider.com/blog/bittensor-inference-subnets-serving-optimization-verification/|
|10|Pareton|vLLM/SGLang patches|benchmark (54% claim unverified)|not found|https://www.deai.org/news/bittensor-sn10-vllm-upstream-merge|
|125|Refinery|training optimizer code|not found|not found|https://www.tao.media/refinery-turns-bittensor-subnet-125-into-an-optimizer-research-market/|
|22|Desearch|search API|not found|not found|https://github.com/Cubiczan/cubiczan-bittensor-market-intel|
|59|Babelbit|low-latency speech translation|not found|not found|https://github.com/babelbit/babelbit_subnet|
|15|ORO|agent races|LLM judge|not found|https://1t1b.ai/|
|82|Compelle|LLM debates|LLM judge, Elo|not found|https://github.com/compelle/compelle-validator|
|97|Albedo|adversarial model improvement|AI judge|not found|https://www.tao.media/albedo-sn97-the-bittensor-subnet-that-gets-stronger-every-time-someone-tries-to-game-it/|
|68|Metanova|drug discovery competition|not found|not found|[KH]|

## 4. Recurring failures and documented incidents

Documented
- Exam too easy (Carbon, retired 26 Nov); judge's camera angles gamed, two rounds of leaders disqualified (404-GEN, Nov). [KH]
- Miner code on Hugging Face targeting its validator (collect environment data, set weights), reported 6 Dec https://www.knostic.ai/blog/bittensor-miner-on-hugging-face-targets-its-validator
- Judge-steering phrases injected by miners (Albedo, link above). Prompt-injection exposure noted for ORO and Compelle, no confirmed exploit https://1t1b.ai/
- Owner exit: Covenant AI left (Apr 2026), dumped alpha, governance dispute; led to conviction https://www.tao.media/covenant-ais-bittensor-exit-what-happened-how-bittensor-responded-and-whats-next-for-the-network/
- Self-mining and flow exploitation cut off in the June purge (link in section 2).
- Supply chain: malicious PyPI release drained about $8M, chain paused (Jul 2024) https://www.theblock.co/post/303547/bittensor-exploit ; typosquats (Aug 2025) https://about.gitlab.com/blog/gitlab-uncovers-bittensor-theft-campaign-via-pypi ; bittensor-wallet 4.0.2 backdoor (Mar 2026) https://www.stepsecurity.io/blog/bittensor-wallet-4-0-2-compromised-on-pypi---backdoor-exfiltrates-private-keys

Structural (design must answer each)
- Weight copying: counter with commit-reveal plus per-round unpredictable tasks. Specific mainnet copying incidents were not found.
- Miner collusion/Sybil: stake-weighted clipping does not stop identical copied answers (simulator claim) https://github.com/hongzhi-zhao/subnet-robustness-lab
- Overfitting to fixed benchmarks: rotate, hide, generate tasks.
- LLM-judge gaming: prefer deterministic or outcome-based scoring. https://arxiv.org/pdf/2605.26156
- Subsidy without demand: see revenue ratio above; Emission Gate punishes it.
- Centralised validation: one team-run scorer that others copy (Engy, 404-GEN) [KH]; control critique https://yellow.com/research/bittensor-decentralized-ai-market-control-2026

## 5. Niches (checked against subnets and entries found)

No niche can be proven empty by search. Before committing, check the on-chain subnet identity list.

| Niche | Existing subnet found | Entry found | Verdict (inference) |
|---|---|---|---|
|Grid/battery dispatch scored by replaying realised prices|none (Synth and Zeus adjacent)|none|Strongest: deterministic, unpredictable, clear buyers|
|Accessibility remediation checked by axe-core plus DOM invariants|none|none|Open; easy to verify partly; alt-text quality needs judgment; willingness to pay rests on regulation (unverified)|
|Entity resolution / record linkage with seeded synthetic corruption|none|none (SupplierSheet, Ledgerline adjacent)|Open; cheap CPU verification; overfit-to-generator risk|
|Detection-rule engineering (replay rules on seeded logs)|none (Bitsec, Yanez, RedTeam adjacent)|none|Open; deterministic precision/recall|
|Parametric crop/climate risk scored on later observations|none (Zeus adjacent)|none|Open but slow feedback|
|Low-resource-script OCR/document extraction|none (tutorial template only)|Ledgerline covers invoices|Partly open|
|SQL optimisation|none|PlanRace https://github.com/dorakingx/planrace-subnet|Taken by an entrant|
|Low-resource speech|Babelbit adjacent|Ohun https://github.com/DrApkFile/Ohun|Taken by an entrant|
|GPU kernels, proofs, vuln finding|Cacheon, Conjectures, Bitsec|several|Occupied|

Searches behind the empty verdicts: https://doctensor.github.io/bittensor-docs/ and https://subnetradar.com/research/subnets are directories to re-check (some entries stale).

## 6. Visible competitors

Track 1 (testnet netuid where stated)
- Ledgerline, invoice/receipt to JSON, 697, unusually polished (40+ PRs, public site) https://github.com/duongnq2798/ledgerline
- TraceJudge (design doc) https://github.com/LevelUpWorldHub/tracejudge-subnet
- GasGolf, EVM gas, 720 https://github.com/KOL2016/gasgolf
- RedCell, agent red-team, 718 https://github.com/Thabiiey411beta/redcell ; Coalmine https://github.com/mia03ther/coalmine
- AuditMesh, contract exploit/patch https://github.com/shinothelegend/AuditMesh ; Specwright, Foundry tests https://github.com/VladimirRadev/specwright
- AuditNet, audits subnets https://github.com/Alfonova-Node/auditnet ; VeriBench https://github.com/Qidianyan/veribench-bittensor-subnet
- TWAPcast (742) https://github.com/menghu-fu/twapcast ; Edge5 (689) https://github.com/thanhnhan1311/edge5-subnet
- SupplierSheet (761) https://github.com/AZERINVEST/suppliersheet-subnet ; Telltale, inference leak audit (762) https://github.com/CryptoZephyr/telltale
- Syndrome, quantum decoders (745) https://github.com/drained69/Syndrome ; hwnet (757) https://github.com/chengxiaoyu168/hwnet
- Skyfix, drone localisation https://github.com/SannyDermawan/skyfix-subnet ; ClearNet https://github.com/koredeve/clearnet-subnet

Track 2
- Simulators/stress labs: subnetforge (two) https://github.com/arefki/subnetforge https://github.com/Healer-18/subnetforge ; subnet-gauntlet https://github.com/datdzrgb/subnet-gauntlet ; yuma-gauntlet https://github.com/Ghost403-ux/yuma-gauntlet ; windtunnel https://github.com/lcbasu/bittensor-windtunnel ; incentive-ci https://github.com/swiftbotlabs/incentive-ci ; subnet-lens https://github.com/Eday25/subnet-lens ; tausim https://github.com/MasIndra1986/tausim-bittensor
- Monitors: consensus-lens https://github.com/singafaris/consensus-lens-bittensor ; taowatch https://github.com/ninochaan/taowatch ; bittensor-observer (above) ; bittensor-auditor https://github.com/matcha-le/bittensor-auditor ; subnetscope https://github.com/ramadan1398/subnetscope ; paramsentry https://github.com/Ipan8/paramsentry
- v11 migration: bt-ready https://github.com/naomi448/bt-ready ; tensorlift https://github.com/tb91117/tensorlift ; SubnetReady https://github.com/0xuser64bit/SubnetReady
- Other: bittefy (artifact verification) https://github.com/erdemasik001/bittefy ; tensortape https://github.com/OTCMGrove/tensortape ; subnetproof https://github.com/ToniAdreal/subnetproof

Track 3
- Cubiczan market intel (SN22, 50, 64), link in section 1; Sigi (SN34, 4, 64) https://github.com/maziazi-labs/sigi ; VeriMesh https://github.com/Walima15/verimesh ; SubnetPulse (above); SubnetSage https://github.com/kriptmwan/subnetsage ; subnet-scout https://github.com/jisngprk/subnet-scout ; subnetbench https://github.com/Abhishek-B-R/hack-bittensor

Not found: "tao-audit". Private repos and HackQuest submissions are not visible.

Saturated (inference): incentive simulators, weight-copy/health monitors, subnet scouts and dashboards, v11 migration scanners, agent red-teaming, smart-contract auditing, BTC short-horizon forecasting, claim verification/due diligence.

## Implications (inference)
1. Compete in Track 1: largest prize, incubation, and 30+25% on mechanism and execution.
2. Beat Ledgerline-level polish: working testnet loop, adversarial miners shown failing, outside miner onboarded, one-screen judge page.
3. Pick a deterministic or realised-outcome scoring rule, a named paying buyer, and state the post-Emission-Gate path to revenue.
4. Register a testnet NetUID now; target 12 Jan.
