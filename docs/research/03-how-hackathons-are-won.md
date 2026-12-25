# How hackathons are won: evidence for the 2026 Bittensor Global Hackathon

Compiled 2026-12-25 from web search summaries; most pages could not be opened, so verify quotes before reuse. Lines marked **Inference** are our reading, not a source claim.

## 1. The target event
- Rubric used here: incentive mechanism 30, technical execution 25, market relevance 15, Bittensor fit 10, scalability 10, GTM 10. A [third-party Track 1 repo](https://github.com/abhirupinspace/Bittensor-Global-Hackathon-Track-1-Master-Repo) reports the same split; confirm on [HackQuest](https://www.hackquest.io/hackathons/2026-Bittensor-Global-Hackathon).
- Entries need a description, open-source repo with setup and docs, working prototype, demo video, and a short pitch deck or GTM note; subnet entries also need a live testnet deployment and NetUID. Prior work must be disclosed and judging focuses on work done in the event ([TAO Daily](https://taodaily.io/federation-launches-17000-bittensor-hackathon-across-three-builder-tracks/)).
- Six judges from the Bittensor ecosystem have been reported ([AGI Hunt](https://agihunt.info/en/p/1a29f36473c15d1cc4cd7b0f4d7)). **Inference:** they will spot shallow Yuma or validator claims quickly.
- Deadlines differ across community pages ([example repo](https://github.com/t0mek21yt1-wq/subnetpulse)). **Inference:** treat the earliest as real.
- A community repo warns testnet admits one new subnet per about 720 blocks network-wide ([search set](https://github.com/abhirupinspace/Bittensor-Global-Hackathon-Track-1-Master-Repo), attribution unconfirmed). Register early.
- Precedent: the earlier Subnet Ideathon advanced seven teams from a large field, then ran a testnet phase ([HackQuest on X](https://x.com/HackQuest_/status/2030659894555394517), [event page](https://www.hackquest.io/hackathons/Bittensor-Subnet-Ideathon)). We found no published per-team rationale or final Round II results.
- A San Francisco subnet sprint judged market demand, miner task, validator scoring, incentive design, economic viability and feasibility ([Opentensor on X](https://x.com/opentensor/status/2029675998376333681)).

## 2. What wins
- **Clarity over complexity.** A judge account says a simpler project with a clear demo beat a complex one with a confusing demo; lead with the problem and polish one feature ([JetBrains](https://blog.jetbrains.com/ai/2026/06/how-to-win-a-hackathon-notes-from-the-judging-table/)).
- **A pitch judges grasp fast.** Colosseum says keep it under 3 minutes ([How to win](https://blog.colosseum.com/how-to-win-a-colosseum-hackathon/)); its workshop recap calls the pitch video often the first thing reviewed, covering team, problem, user, and any validation ([recap](https://blog.colosseum.com/perfecting-your-hackathon-submission/)).
- **Venture intent.** Colosseum weighs founder-market fit and how the opportunity was found, not only the product ([How to win](https://blog.colosseum.com/how-to-win-a-colosseum-hackathon/)).
- **Five lenses at ETHGlobal:** technicality, originality, practicality (could the audience use it today), usability, and wow ([ETHOnline](https://ethglobal.com/events/ethonline/info/details)).
- **Deep, real integration** with the host network; one sponsor verified it by reading repos ([0G recap](https://0g.ai/blog/ethglobal-lisbon-2026-recap)).

## 3. What loses
- Huge single commits or missing history can disqualify; AI-only work may be ineligible, and spec-driven builds must include specs and prompts ([ETHOnline](https://ethglobal.com/events/ethonline/info/details)). **Inference:** commit this repo's planning artifacts and describe the human direction honestly.
- Happy-path-only demos and thin LLM wrappers draw criticism ([DEV](https://dev.to/dannwaneri/i-found-two-bugs-in-a-hackathons-judging-tool-neither-explained-why-i-lost-2l4f), [HN](https://news.ycombinator.com/item?id=47077312)) (secondhand, weak).
- Video faults: under 720p, over length, sped up, phone recording, AI voiceover ([ETHGlobal](https://ethglobal.com/events/ethonline/info/details)).
- Repo or materials judges cannot access ([Colosseum recap](https://blog.colosseum.com/perfecting-your-hackathon-submission/)).
- Unfamiliar tools learned mid-event; start from the demo and work backwards ([Taipei lessons](https://medium.com/@0xnicholasy.eth/lessons-from-ethglobal-taipei-hackathon-9f3ab215b6aa), one author).

## 4. Demo video structure
Sources: 2 to 4 minutes, intro about 20 seconds, at most 4 bullets per slide, waits edited out ([ETHGlobal](https://ethglobal.com/events/tokyo2026/info/details)); Colosseum also wants a technical walkthrough explaining why each choice was made ([recap](https://blog.colosseum.com/perfecting-your-hackathon-submission/)). Proposed 3:00 cut (**Inference**):
1. 0:00-0:20 who loses money or trust today, and the one-line fix.
2. 0:20-0:45 miner task, validator check, what is paid for.
3. 0:45-1:45 live testnet run with NetUID visible.
4. 1:45-2:20 an attacker miner tries to cheat and gets zero or less.
5. 2:20-3:00 buyer, revenue path, limits, roadmap.
Record a backup take ([AngelHack](https://angelhack.com/blog/hackathon-tips-for-winners/)); use a real voice.

## 5. Repo and README
- HackQuest asks for contract or deployment address, explorer link, demo video, GitHub and live link, with third-party API access explained ([HackQuest guide](https://hackquest.io/blog/Best-Practices-for-Successful-Web3-Hackathon-Project-Submissions)).
- Judges see the README first: overview, video, live demo ([Chainlink](https://chain.link/blog/blockchain-hackathon-tips)).
- **Inference:** add one-command local run, miner and validator quickstarts, scoring formula, threat model, tests, attack simulation output, NetUID, and a "what is mocked" table.

## 6. Pitch structure
**Inference**, built from the sources above: problem and user; why a market of competing miners beats one API; commodity definition; validator scoring; attacks and defences; live proof; buyer and price; GTM first 90 days; risks; ask. HackQuest's subnet proposal format names problem, architecture, miner and validator roles, incentive mechanism and scoring ([HackQuest](https://www.hackquest.io/hackathons/Bittensor-Global-Subnet-Hackathon), may be a different event).

## 7. What subnet backers look for
- Owners define what miners produce and how validators score ([Bittensor docs](https://www.bittensor.com/docs/guides/subnets)); the mechanism must steer effort and block miner and validator exploits ([guide](https://guides.learnbittensor.org/learn/anatomy-of-incentive-mechanism)).
- Known attacks to show defences against: weight copying, sybils, collusion, lazy miners ([incentivelab](https://github.com/Tenguu0/incentivelab), a community project). Commit-reveal targets weight copying ([hyperparameters](https://guides.learnbittensor.org/subnets/subnet-hyperparameters)).
- Weak mechanisms attract poor miners and risk pruning ([Avark guide](https://avark.agency/learn/how-to-build-on-bittensor-in-2026-the-complete-guide-to-launching-on-the-decentralized-ai-network)).
- **Attack simulators are already common** among Bittensor hackathon repos ([1](https://github.com/Tenguu0/incentivelab), [2](https://github.com/Sungkono12/bittensor-subnetlab), [3](https://github.com/cahmbengkok/subnetlab-simulator)). **Inference:** a simulator alone will not differentiate; prove defences on testnet.
- Revenue: outside billings estimated at $28M-35M a year across 24 subnets, 14 buying back alpha ([edgeX](https://pro.edgex.exchange/en-US/news/article/bittensor-subnets-customer-revenue), [index](https://bittensorrevenueindex.com/subnet/64)), against emissions estimated above $300M ([TokenPost](https://www.tokenpost.com/news/technology/48996)). **Inference:** a credible paying buyer is a strong differentiator.
- Emissions were halted for 57 subnets in June 2026 ([report](https://ourcryptotalk.com/news/bittensor-subnet-emissions-halted-57-subnets)). **Inference:** show survival logic without emissions.
- We found no published Bitstarter scoring rubric ([Bitstarter profile](https://thegrid.id/profiles/bitstarter)).

## 8. Checklist by rubric (all items are **Inference**)
**Incentive mechanism (30)**
- [ ] One-sentence commodity, objective verification, written scoring formula.
- [ ] Attack table (copy, sybil, collude, overfit, cache, validator laziness) with a reproducible test each.
- [ ] Fresh hidden tasks; dishonest miners provably earn less than honest ones.
**Technical execution (25)**
- [ ] Live testnet NetUID, at least 2 validators and several miners, explorer links.
- [ ] Tests, CI, one-command run, incremental commits, failure inputs handled.
**Market relevance (15)**
- [ ] Named buyer segment, current workaround, price point, at least 3 real user conversations.
**Bittensor fit (10)**
- [ ] Why competition and Yuma improve the output; why not a plain API or smart contract.
**Scalability (10)**
- [ ] Validator cost per epoch, throughput limit, path as miners and tasks grow.
**GTM (10)**
- [ ] First buyer, first 90 days, revenue to alpha link, budget without emissions.
**Packaging**
- [ ] Video under 3 minutes, deck of about 10 slides, README first screen with video, NetUID and results.
- [ ] Disclose prior work and mocks.
