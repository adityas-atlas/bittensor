# Graft: pitch and go to market

**Pay to have your own backport attacked.**

## Problem
Teams stay pinned to old releases because upgrading breaks things. When an advisory lands they copy the upstream diff by hand and hope. On 13 real Python advisories, the automatic version of that failed on 8 (5 of 10 when we exclude slots whose fix spans several releases). Even upstream gets it wrong: Jinja2 needed two advisories for one hole.

## Why now
EU Cyber Resilience Act reporting duties [apply since 11 September 2026, and the main obligations from 11 December 2027](https://digital-strategy.ec.europa.eu/en/policies/cra-reporting). They cover products already on the market, and [can extend to vulnerabilities in third-party components](https://www.goodwinlaw.com/en/insights/publications/2026/09/alerts-lifesciences-technology-preparing-for-eu-cyber-resilience-act).

## People already pay
HeroDevs [raised 125 million dollars](https://www.securityweek.com/herodevs-raises-125-million-to-secure-deprecated-oss/) selling supported builds of end-of-life open source. [TuxCare sells patched Python libraries](https://docs.tuxcare.com/els-for-libraries/python-libraries/). Both ask you to trust their engineers. Graft gives you a patch and a replayable record of who failed to break it.

## Why Bittensor
Our fuzzer caught 21 of 40 bad patches. A second breaker that reads code caught all 40, including the 19 the fuzzer missed. The difference was a different way of looking, not more compute. One vendor has one way of looking. An open market pays anyone who looks differently, and pays only when code proves them right.

## First customer
A platform or security team at a company with 50 to 500 engineers, running Python services it cannot upgrade this quarter, with an audit coming.

| Stage | Offer | Price hypothesis, untested |
|---|---|---|
| Entry | Upload **your** backport, strangers attack it for a fixed period, get an evidence pack | 500 USD per patch |
| Core | A slot for your pinned version, patch delivered as a wheel with evidence | 2,000 USD per advisory |
| Recurring | Watch a lockfile, open slots automatically | from 1,500 USD a month |

Revenue buys and burns subnet alpha to fund slots, so rewards can outlive emissions.

## Channels
1. Publish attacked backports for popular end-of-life packages, free, each with its replay command.
2. Direct outreach to teams with public pins on affected versions.
3. Partner with dependency scanners, which find the problem and stop there.

## Roadmap
| When | Milestone | Proof |
|---|---|---|
| Before submission | Testnet NetUID, outside miners invited | public evidence log |
| Month 1 | 50 slots, live advisories, three design partners | signed letters |
| Month 2 to 3 | Separate signer host, independent predicate authors, external review | published report |
| Month 4 | Mainnet if a design partner pays and outside breakers beat the reference fuzzer | both, or no launch |
| Later | JavaScript, then Java | same mechanism |

## Still unproven
No customer interview has been done and no price has been tested. Slot authoring is manual today and needs review by someone other than the patch author.
