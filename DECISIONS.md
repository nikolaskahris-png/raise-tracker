# Decisions

## 2026-12-10: MetaDAO's permission is kept by Nikolas, not copied into the project

Nikolas has MetaDAO's written permission (email, 2026-12) and keeps it in his email. By his decision, no copy or summary of it is saved in `erevna/` or in the repo. The code no longer checks for a saved copy before reading metadao.fi decision pages (`collector/proposal_text.py`). What may be read and shown is unchanged: decision pages only, one request at a time, every field with its exact quote and a link to the page.

## 2026-12-09: proposal text goes to Claude Haiku 5.5 (Anthropic Message Batches API) to fill five fields; code checks every quote

| Service | Used for | Allowed? | Basis |
|---|---|---|---|
| Anthropic API (`api.anthropic.com`), Message Batches, model `claude-haiku-5-5` (`collector/extract.py`) | Sends the text of one proposal (read from its metadao.fi decision page under the 2026-12-08 permission) and gets back five fields (amount, token, recipient, purpose, deadline), each `{value, quote}` | Yes, once `ANTHROPIC_API_KEY` is set (MetaDAO's permission: see 2026-12-10) | Our own account and key (`.env` locally, a GitHub secret in Actions; never in the repo). The model only copies; **code decides what is kept**: a field survives only if its quote occurs word for word in the page text, otherwise it is null. Quotes are 3 to 300 characters. Nothing from the model is shown without its quote and the link to the decision page |

- The page text is kept only in `.cache/proposal-text/` (git-ignored), never in `data/` or `site/`. `registry/proposal-fields.json` holds our fields and short quotes only.
- Incremental: a proposal is sent to the model only when it has no entry or the hash of its text changed; the earlier extraction is kept under `previous`.
- No key = the step is skipped with a message and the scan does not fail.
- "Asked -> Done" (`collector/match.py`) uses only data we already hold. A transfer counts as the proposal's payment only if the amount is within 1%, it came after voting ended, the token is USDC (only "USDC" and "USD Coin" count: "$", "USD" and "US$" do not), and either the chain links the transfer to that proposal, or the transfer pays one single address and the text names it. An equal amount alone, or a transaction that pays several addresses (the amount is their total) without a chain link, is shown as "not confirmed", never as a match. A transfer the chain links to another proposal is never counted. If transfers are linked to the proposal but their total is not within 1% of the amount, the page says so ("transfers linked to this proposal total X USDC (asked Y)") instead of "no transfer found". A recurring or capped amount (per month or year, spending limit, "up to") is "not checked". No judgement and no score.
- What "the chain links the transfer to the proposal" means (2026-12-09, Gemini review of PR #45 checked against `scripts/classify.mjs`): (a) `decision_ref` names the proposal, or (b) the transaction's own proposal passed and `prior_vote_address` names it (`market_decision` = "Passed"). `prior_vote_address` with `market_decision` = "none" is only the most recent passed proposal inside a time window for an admin transaction that has no proposal of its own: a time guess, not a link, and it is not used for a match (9 such rows in `data/treasury-flows.csv` on 2026-12-09, none counted as linked).
- The model's fields are checked harder (2026-12-09): the value must stand alone inside its quote (no letter or digit next to it; "$105" is not found in "$105,000"; an amount also not before ".", "," that continues a number or a k/K/m/M or "thousand"/"million" suffix), the token must appear inside the amount's quote, `purpose` is stored as its checked quote only, and a page over 50,000 characters is not sent.
- Reading metadao.fi (2026-12-09): a page counts as read only if the request ended on `metadao.fi/decisions/...`; HTTP 429 or any 5xx stops the whole run (no further request, `Retry-After` recorded, no automatic retry); a failed request (DNS, timeout, reset) is recorded as an error, not a crash.

## 2026-12-08: token price and pool liquidity from the DAO account onchain

| Source | Used for | Allowed? | Basis |
|---|---|---|---|
| The futarchy `Dao` account we already read (Solana RPC), its spot pool reserves. Method from [`metaDAOproject/futarchy-external-api`](https://github.com/metaDAOproject/futarchy-external-api/blob/master/src/services/priceService.ts) (MIT), `src/services/priceService.ts` | `price_usdc` = the **spot** pool's quote reserve / base reserve, decimals adjusted; `pool_usdc` = the USDC in the pool, **1×** (not their `calculateLiquidityUSD`, which doubles it): the spot pool's USDC reserve, plus the pass pool's while a proposal is live. Written to `data/market.csv` at each scan | ✅ | Public blockchain; the method is MIT-licensed code, read and re-implemented (`collector/decode.py`, `scripts/decode.mjs`), not used as a service. No price comes from a third-party site |
| `jup.ag` (Jupiter) | A **link** "Trade" on each company page, to `jup.ag/tokens/{mint}`. The browser makes no request to Jupiter | ✅ link only | A link is a navigation by the visitor, like the explorer links. Once, by hand (2026-12-08), Jupiter's public price endpoint was read to check our price within 1% for the test fixture; nothing collects from it |

A DAO whose spot pool is empty, or whose quote token is not USDC, gets no price (the row says why). The price is the pool's last state at the scan, not a quote you can trade at.

**While a proposal is live** (`PoolState::Futarchy`, tag 1) the decoder reads the pass pool too, not only the spot pool. Source, `metaDAOproject/programs` develop: `launch_proposal.rs` lines 161–186 move **half** of the spot reserves into the pass/fail pools (`base_to_lp = spot.base_reserves / 2`, `quote_to_lp = …`); the spot pool keeps the other half and is not emptied. `futarchy_amm.rs` `get_total_reserves` counts a DAO's total as spot + conditional. So USDC in pool = `spot.quote_reserves + pass.quote_reserves` (fee balances not counted); the price stays the spot pool's. The page says "a proposal is live" when `pool_state` is `futarchy`. Pinned by a synthetic Futarchy-state Dao in both `tests/test_decode.py` and `scripts/test/market.test.mjs` (same values). Not yet seen live: 0 of 101 DAOs on 8 Dec.

**Label (decision of Nikolas, 2026-12-08):** the page says **"USDC in pool: $Y"** (1×, what you can read straight off the pool, comparable with Jupiter's "liquidity"), not "Pool liquidity" at 2×. The earlier 2× figure was the pool's value at its own price, about twice what Jupiter shows.

## 2026-12-08: proposal text from metadao.fi decision pages, with MetaDAO's permission

| Source | Used for | Allowed? | Basis |
|---|---|---|---|
| `metadao.fi` decision pages (`/decisions/{ticker}-{nnn}`, reached from each on-chain Proposal account), server-rendered HTML | Reading each proposal's text so a model can extract fixed fields (amount, recipient, purpose, deadline), each with a short exact quote that code checks is present word for word in the page | ✅ read, with permission | MetaDAO gave written permission to read the site (received by Nikolas by email, 2026-12; kept by him, see 2026-12-10). Nikolas states (2026-12-08) that the permission allows publishing anything from these pages, including full text; the site shows our own extracted fields, short quotes and a link to the decision page. Polite collection: one request at a time, only pages not already read. No `robots.txt` was found (404, 2026-12-08) |

Changes the "nothing from metadao.fi without written permission" rule for this one use only. Everything else from metadao.fi (prices, holders, launch pages) is still excluded until the permission is read and its scope recorded here.

## 2026-12-07: team names and titles from each team's own Blockworks filing

| Source | Used for | Allowed? | Basis |
|---|---|---|---|
| Blockworks Token Transparency filing, Section 02 "Known Project Team" (`app.blockworks.com/projects/{slug}/disclosures`), read by hand | Each person's name and official title exactly as the team wrote them, with the filing link and the date read | ✅ by hand, names and titles only | The team itself wrote and published this section so that its team is known. Names and titles are declared facts, not copied text. The prior-experience text is **not** copied: the filing link is the source for it (Blockworks terms forbid copying and republishing). No automated collection |

Changes the 2026-11-14 rule "a founder's history is never compiled about them without asking": that rule was written for Colosseum and Superteam, whose terms forbid publishing others' personal information. A team naming itself in its own public disclosure for a public token raise is a different case, and RFS #10 asks for founder history from traceable sources. Still excluded: personal X accounts, LinkedIn, Colosseum, Superteam, metadao.fi, and anything a team did not publish itself. Pseudonyms are written as published. A team with no named people is recorded as such, never guessed.

## 2026-12-06: v0.7 Launch has a new last field; the layout pin moves to 62ce615

MetaDAO added `damm_v2_liquidity_token_amount` (u64, tokens put one-sided into the Meteora pool at completion) to the v0.7 `Launch` in metaDAOproject/programs#509 (commit 26a70f9, 4 Dec 2026) and resized every v0.7 account from 785 to 793 bytes on 5 Dec. Our decoder stopped 8 bytes short, so all v0.7 rows failed `trailing_bytes`; the publication gate held the site at its last good version from 5 Dec 04:35 UTC until this fix. The gate worked as intended.

- The decoder reads the field; snapshots older than the resize (785 bytes) read it as null, not 0.
- `scripts/layouts/launch.json` now pins 62ce615 (newest commit, 5 Dec). Only v0.7's file changed since 74aec75: one new field, and every v0.7 line moved down by 2. v0.6 and v0.8 are unchanged.
- Checked against the stored raw accounts of 1, 4, 5 and 6 Dec: 0 rows fail a check. On 6 Dec, 181 launches hold the default 900,000 tokens and 2 hold 3,000,000.
- `MD_COMMIT` (the futarchy admin-path claims) stays at 74aec75: those claims were checked at that commit.


## 2026-11-17: shipped work from the GitHub API, as counts

| Source | Used for | Allowed? | Basis |
|---|---|---|---|
| `api.github.com`, `/repos/{owner}/{repo}/releases` | For each repository in `registry/projects.json` (not forks): how many releases were published since the raise (drafts never counted, pre-releases apart), and the tag, date and URL of the newest one | ✅ already allowed above | API use within rate limits, public repositories only. Numbers, a tag, a date and a release URL are stored in `data/shipped.csv` |
| `api.github.com`, the commits `collector/commits.py` already reads | How many different people committed to the default branch since the raise: distinct GitHub logins, or the author email when a commit has no login; accounts ending in `[bot]` left out | ✅ counts only | **Only the count is stored.** No username and no email is written to any file, page or log: the schema refuses a cell with an `@`, and a test reads what the collector writes. No new request: the same commits |

## 2026-11-17: new source, a team's own site and X, read by hand, for its GitHub repo

| Source | Used for | Allowed? | Basis |
|---|---|---|---|
| The team's own website and X account, read by hand | Finding which GitHub org or repo the team says is theirs | ✅ link and page only | Published by the team itself to be found. Nothing is copied: `registry/projects.json` keeps only the link to the repo and the page where it was found. No automated collection of these pages |
| Pages read on 17 Nov 2026, each named in `registry/projects.json` as the page where a repo link was found: `www.omnipair.fi`, `askloyal.com`, `laso.finance`, `sanctum.so` | One link each, to the team's GitHub org | ✅ link only | Same row as above; nothing from these pages is stored except the link and the page address |
| Blockworks Token Transparency filings (`blockworks.com/token-transparency/filing/...`), one page per team | What the team itself declares about its GitHub: org, "private", or "open source" | ✅ by hand, link only | Terms forbid scraping and republishing, so no automated or bulk collection and no copying of the filing; `registry/projects.json` keeps the filing's link and the one declared fact. Written permission requested (email 15 Nov) |
| `api.github.com` search (org profile, or the token mint / program ID inside a repo) | Finding the repo when the team's own pages do not link it | ✅ already allowed above | Recorded as source `github-api` and counted separately from the team's own pages, because a search match is not the team saying so |

Purpose: the share of teams with commits 30, 90 and 180 days after the raise. A team with no repo found is recorded as `not_found`, never as "no commits". Sites and pages of metadao.fi, star.fun and Colosseum stay excluded as above.

## 2026-11-16: every source the code or the site uses, and what allows it

Every host the code contacts must be in this table; `site/test/sources.test.ts` fails otherwise.

| Source | Used for | Allowed? | Basis |
|---|---|---|---|
| Solana mainnet RPC (`api.mainnet-beta.solana.com`, `mainnet.helius-rpc.com`) | Every raise, balance, movement, slot; token metadata and decimals | ✅ | Public blockchain. Helius under its free plan's rate limits, key in GitHub Secrets only |
| Token metadata (Metaplex metadata accounts, read over RPC) | Company names and symbols | ✅ | Onchain data. Names are shown as declared by whoever controls the metadata |
| `market-api.metadao.fi` (MetaDAO market API) | Was: names and tickers | ❌ **removed 16 Nov 2026** | metadao.fi's terms forbid robots and spiders "for monitoring or copying" without prior written consent (row above, 14 Nov), and a daily call is monitoring; no written consent. metadao.fi also answers automated requests with HTTP 429. Nothing is lost: every name it gave is in the onchain metadata |
| `github.com/metaDAOproject/programs`, `github.com/Squads-Protocol/v4` | Account layouts; the code lines the methodology links (fixed commits) | ✅ | Public source code, read and linked, not copied into the site |
| `api.github.com` | Repo activity in the collector | ✅ | API use within rate limits |
| SolanaFloor (`solanafloor.com`), "Ranger Finance winds down" (published 15 May 2026) | One sentence, quoted verbatim, for the project name "Ranger Finance" | ✅ as a short quotation with source and link | Read by hand, once. No automated collection. The site publishes no terms of use (only Privacy, Financial Disclosures and Ethics pages, checked 16 Nov 2026); a short attributed quotation is an ordinary citation |
| Solana Compass (`solanacompass.com`), "…ZKFG-008 passes" (published 20 Jun 2026) | **Link only**, for reading, on the ZKFG page. Not quoted, not used for the name or any figure | ✅ link only (changed 16 Nov 2026) | The site has no terms page (`/terms` returns 404) and refuses automated requests, so we cannot show that quoting is allowed. The quote and the project name "Zinc" were removed; the token shows its onchain name "ZKFG" |
| Personal notes on defi-kai.github.io | Was: the name "Paystream" | ❌ removed 16 Nov 2026 | Not a publication, and the page returns 404. The token's onchain metadata names it "Paystream" |
| `explorer.solana.com` | Links from every figure | ✅ | Links only; nothing is fetched |
| Google Fonts (`fonts.googleapis.com`, `fonts.gstatic.com`) | Was: typefaces loaded by the visitor's browser | ❌ **removed 16 Nov 2026** | It sent visitors' IP addresses to Google. Inter, Inter Tight and JetBrains Mono are now served by the site itself (`site/assets/fonts`, SIL Open Font License 1.1, licences published with them) |

## 2026-11-14: sources only where the terms allow automated collection

| Source | Allowed? | Basis |
|---|---|---|
| Solana mainnet (RPC) | ✅ | Public blockchain |
| Metaplex Genesis | ✅ via official API only | Terms forbid scrapers "not provided by us"; the Genesis API is provided |
| GitHub REST API | ✅ | API use within rate limits |
| Electric Capital Open Dev Data | ✅ | CC BY 4.0, with attribution |
| metadao.fi pages | ✅ decision pages only (see 2026-12-08, 2026-12-10); ❌ everything else | Terms forbid robots/spiders "for monitoring or copying" without prior written consent; MetaDAO gave written consent by email (2026-12) |
| star.fun | ❌ until permission | Terms forbid crawlers/bots to "access, obtain, copy or monitor"; permission requested |
| Colosseum | ❌ | Terms forbid screen scraping and republishing content and others' personal information |
| Superteam Earn | ⚠️ aggregates only, or with the person's consent | Terms forbid revealing identifiable information about other users without permission |

Consequence: a founder's history (Superteam, Colosseum, past projects) comes from the founder claiming their own page and adding links, which we then verify. It is never compiled about them without asking.

## 2026-11-14: MetaDAO data read onchain, not from their site

Program IDs come from github.com/metaDAOproject/programs (README, Deployments). The Dao layout comes from programs/futarchy/src/state/dao.rs. Borsh enums/Options are variable length, so the decoder walks the bytes instead of using fixed offsets.

## 2026-11-14: raw is always stored

Proposal and Launch accounts are stored raw before they are decoded, so a decoder bug can be fixed and recomputed without losing history.
