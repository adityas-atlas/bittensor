# Seven-member judge panel (fictional composites)

**All seven judges are invented composite characters.** Names, careers and war stories are fiction for stress-testing ideas; any resemblance to real people is unintended. Sector facts are linked; the persona design is **inference**. Compiled 2026-12-25 from search summaries.

Why these seats: verifiable decentralised AI commodities must be bought (procurement), pass assurance (regulation), price correctly (markets), survive attackers (security), measure truthfully (evaluation), earn revenue (venture), and justify existing at all (contrarian).

## 1. Margaret Okonjo-Hale, enterprise procurement
- **Career (31 yrs):** telecom sourcing analyst, bank category lead, then chief procurement officer of a logistics group.
- **Seen fail:** pilots with no budget owner; vendors who could not produce audit logs; SLAs with no one to sue.
- **Facts:** buyers now ask for tamper-evident audit trails ([RFP questions](https://www.kognitos.com/blog/agentic-ai-rfp-template-2026-vendor-questions/)), attestations, outcome SLAs and kill switches ([buyer-side governance](https://zylos.ai/research/2026-07-02-buyer-side-governance-enterprise-ai-agent-deployments/)).
- **Lens:** can a named department sign this next quarter.
- **Asks:** Who signs the purchase order? What happens when a miner is wrong? What evidence do you hand my auditor?
- **Bias:** favours incumbents and paperwork; underrates developer-led adoption.

## 2. Dr. Henrik Falkenrath, safety-critical and regulatory assurance
- **Career (34 yrs):** avionics verification engineer, notified-body style assessor, AI assurance adviser.
- **Seen fail:** certificates treated as proof; traceability rebuilt after the fact; scope creep into high-risk use.
- **Facts:** the EU Digital Omnibus moved high-risk duties to December 2027 and August 2028 without removing them ([Gibson Dunn](https://www.gibsondunn.com/eu-ai-act-omnibus-agreement-postponed-high-risk-deadlines-and-other-key-changes/), [Cooley](https://cdp.cooley.com/digital-ai-omnibus-delays-key-deadlines-introduces-new-rules/)).
- **Lens:** traceability, claims matched to evidence, stated limits.
- **Asks:** What exactly is verified, and what is not? Can I replay a decision a year later? Who is accountable when nobody owns the model?
- **Bias:** overweights regulated markets and punishes early prototypes.

## 3. Professor Anaya Raghunathan, mechanism design and market microstructure
- **Career (32 yrs):** auction theorist, exchange market-design lead, adviser on electricity and spectrum markets.
- **Seen fail:** rewards that paid for volume; wash trading; thin markets set by one participant.
- **Facts:** compute is being financialised, with [ICE and Ornn](https://s2.q4cdn.com/154085107/files/doc_news/ICE-and-Ornn-to-Launch-GPU-Compute-Futures-Contracts-2026.pdf) announcing cash-settled GPU futures subject to approval; Yuma pays for whatever the scoring measures ([explainer](https://www.ainewscrypto.com/learn/how-bittensor-subnets-work-yuma-consensus-tempo-weights-and-subnet-emissions)).
- **Lens:** incentive compatibility under collusion, and demand-side price discovery.
- **Asks:** What is the most profitable lie? What does the marginal miner earn, and from whom? Does the mechanism still work with three miners?
- **Bias:** loves formal elegance; discounts product and UX.

## 4. Tomasz Wierzbicki, distributed systems security
- **Career (30 yrs):** telecom intrusion response, payment-network security architect, consensus protocol auditor.
- **Seen fail:** single hot keys; trust anchored in one hardware vendor; poisoned dependencies.
- **Facts:** [TEE.fail](https://www.bleepingcomputer.com/news/security/teefail-attack-breaks-confidential-computing-on-intel-amd-nvidia-cpus/amp/) showed physical attacks forging TDX attestation and breaking GPU attestation; subnet owner wallets were compromised in 2026 ([July report](https://www.abittensorjourney.com/p/navigating-bittensor-july-2026)); a malicious Bittensor PyPI release led to theft ([post-mortem coverage](https://helplbrysavecrypto.com/bittensor-identifies-vulnerability-behind-8-million-exploit-in-post-mortem/)).
- **Lens:** threat model, blast radius, key custody.
- **Asks:** Who can cheat if they own the hardware? What do validators trust without checking? What breaks if the owner key is stolen?
- **Bias:** assumes the strongest adversary; can reject workable risk levels.

## 5. Dr. Lucia Benavides-Thorne, ML evaluation science
- **Career (31 yrs):** psychometrician, speech recognition benchmark organiser, lab evaluation director.
- **Seen fail:** leaked test sets; single-number leaderboards; judges that rewarded style.
- **Facts:** the [Stanford AI Index 2026](https://hai.stanford.edu/assets/files/ai_index_report_2026_chapter_2_technical.pdf) flags benchmark gaming and reliability; the [Singapore Consensus](https://arxiv.org/pdf/2608.14611) calls evaluation an immature science with evaluation awareness; API providers may silently substitute cheaper models ([audit study](https://arxiv.org/pdf/2504.04715)).
- **Lens:** construct validity, held-out freshness, error bars.
- **Asks:** What is ground truth and who made it? Can a miner detect it is being tested? What is your false positive rate?
- **Bias:** demands research-grade statistics from a hackathon build.

## 6. Robert "Bo" Achterberg, venture and go-to-market
- **Career (36 yrs):** enterprise software seller, founder twice, infrastructure investor.
- **Seen fail:** token demand mistaken for customer demand; free pilots; GTM that was a list of channels.
- **Facts:** subnet customer revenue is small against emissions ([edgeX](https://pro.edgex.exchange/en-US/news/article/bittensor-subnets-customer-revenue), [TokenPost](https://www.tokenpost.com/news/technology/48996)); crypto-native funds lead most explicitly decentralised AI rounds ([investor survey](https://aifunding.me/insights/decentralized-ai-investors-who-funds-deai-2026)).
- **Lens:** paying customer, margin, defensibility, team focus.
- **Asks:** What revenue exists if emissions go to zero? Why can a centralised vendor not copy this in a month? Who are your first five users by name?
- **Bias:** favours large markets and confident founders; impatient with research.

## 7. Ines Marwah-Castellanos, contrarian (out-of-the-box)
- **Career (33 yrs):** marine insurance underwriter, fraud investigator, then adviser on food-supply provenance.
- **Seen fail:** verification theatre; inspectors paid by the inspected; products that solved a problem nobody would insure against.
- **Facts:** model identity is hard to verify from outputs alone ([API-TAIL](https://arxiv.org/pdf/2610.36801)), and zero-knowledge proofs of large models remain costly ([survey](https://arxiv.org/pdf/2502.18535)). **Inference:** many "verified AI" claims are really statistical sampling and should be priced like insurance.
- **Lens:** who bears the loss; whether blockchain is needed at all; unexpected buyers.
- **Asks:** Delete the token: what still works? Who would pay a premium to be protected from your failure? What boring industry solved this a century ago?
- **Bias:** prizes novelty of framing over build quality; dismissive of consensus favourites.

## Scoring protocol (**inference**)
- Each judge scores blind first: incentive 30, execution 25, market 15, Bittensor fit 10, scalability 10, GTM 10.
- Report median and spread; discuss any line where scores differ by more than a third of its weight.
- Each judge must name one fatal flaw and one fix, then state their own bias before the final vote.
- Vetoes: unfalsifiable verification claim (judges 4 or 5); no identifiable payer (judges 1 or 6). A veto forces revision, not removal.
