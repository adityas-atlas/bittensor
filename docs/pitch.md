# Antipode: pitch and go to market

**The backup your AI agent cannot delete. Light proves the copies are on different continents.**

## Thirty seconds
"In April an AI agent deleted a company's database and all its backups in nine seconds. It had the password. Every backup you own today obeys whoever holds your password. Ours does not. Three strangers on three continents each hold a locked copy, and they ignore any deletion for 30 days unless your offline key agrees. How do you know the copies are really far apart? We ask for random pieces and time the answer. Nothing outruns light. No AI release will ever change that."

## Why now
| Event | What it shows |
|---|---|
| April 2026: a coding agent used a token it found and [deleted a production database and its backups in nine seconds](https://ia.acs.org.au/article/2026/gone-in-9-seconds--ai-agent-deletes-company-database.html). The host later added a 48 hour delay | Backups that obey live credentials are not backups |
| September 2026: AWS said data in one zone hit by drone strikes [cannot be restored](https://www.computing.co.uk/news/2026/aws-admits-permanent-data-loss-after-middle-east-datacentre-strikes) | "Several zones" can still be one disaster |
| September 2025: one fire destroyed [858 TB of South Korean government files](https://www.techspot.com/news/109799-858tb-gone-forever-south-korea-data-center-fire.html), no second copy | Nobody checks until it burns |

## First customer
A software company of 5 to 50 people whose agents hold production credentials, and whose database and backups sit with one host.

| Offer | Price hypothesis, untested |
|---|---|
| Up to 500 GB, 30 day hold, daily distance receipt and restore test | $49 a month, 90 days prepaid |
| Beyond that | $20 per TB and month |
| Later: the audit alone, sold to storage providers | per provider |

At 1,000 customers this is about $590,000 a year. That is a good small business. It becomes large only if insurers or auditors start asking for measured separation.

## Why not something you already have?
| Alternative | Honest comparison |
|---|---|
| S3 Object Lock | Strong and cheap. No user can delete, not even root. The gap: [closing the account deletes locked objects after 90 days](https://repost.aws/knowledge-center/s3-object-lock-delete), and one provider holds everything. A second account at a second provider closes most of that gap. **This is our real competitor** |
| Rubrik Agent Rewind | Undoes what an agent did. For large companies, one vendor |
| Hippius (Bittensor subnet 75), Filecoin, Storj | Storage networks. We found no proof of distance on Hippius. It could add one, or buy ours |
| Doing nothing | The most common choice |

We will not win on price per terabyte.

## Why Bittensor
- **Independence is the product.** One company, however honest, is one breach, one court order and one unpaid invoice.
- Miners need a disk and an address, not a GPU.
- Validators measure from their own servers, and customers can repeat the measurement from theirs. Nobody has to trust the subnet.

Limit: we cannot prove that three miners are three people. See the README.

## Token
A fixed price per proved megabyte. An empty network pays nobody and burns the rest, so there is nothing to farm. Set the price below the customer's fee and storing your own junk loses money.

## Roadmap
| When | Milestone | Stop if |
|---|---|---|
| Before 19 January | Testnet NetUID, servers on three continents, ten sales calls | |
| Month 1 | Two paying pilots, large files | fewer than 2 of 10 prepay |
| Month 3 | Fees paid and checked on chain, several operators | |
| Later | Distance audits for other storage networks | |
