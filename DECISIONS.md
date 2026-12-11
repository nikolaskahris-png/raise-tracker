# Decisions

## 2026-12-11: AI writes words over code facts: one line per proposal and a research file per company (`collector/facts.py`, `collector/summaries.py`)

Decision of Nikolas, 2026-12-10: AI organises the signals (RFS #10 point 4) as (a) one line per proposal and (b) a research file per company (a short report and 3 to 5 questions an investor could ask, every sentence with links), made in the scan. No chatbot. The numbers of Asked -> Done never pass through a model.

| Service | Used for | Allowed? | Basis |
|---|---|---|---|
| Anthropic API (`api.anthropic.com`), Message Batches, model `claude-haiku-5-5` (`collector/summaries.py`), the same host and client as 2026-12-09 (`extract.py`'s `BatchClient`, used as it is) | **Sends** only facts that code made from our own files (`data/proposal-asks.csv`, `treasury.csv`, `raises.csv`, `market.csv`, `commits-monthly.csv`, `shipped.csv`, `registry/team.json`, `projects.json`, `names.json`) and, for a proposal, its on-chain memo. Decision of Nikolas, 2026-12-11: a fact that changes at every scan while nothing happens is **not sent** — the token's price, the pool and the date of the scan (`market.csv`), the slot a balance was read at and the months since the raise; the site shows them itself (`for_model: false` in `data/facts.json`). Each fact is sent as each fact as id, kind, English text and the exact spellings of its values (`display_values`), never a URL. **Gets back** JSON (structured output): per proposal `{line: {text, facts, memo_quote}}`; per company `{report: [{text, facts}], questions: [{text, facts}]}` | Yes, once `ANTHROPIC_API_KEY` is set (`.env` locally, a GitHub secret in Actions) | Our own account and key. **Code decides what is published** (`summaries.py`, one test per rule): every sentence cites existing fact ids; every number, amount, percentage, date, base58 address and ticker in it lies inside a `display_value` of a fact it cites (edges as `extract._stands_alone`: "$5.1M" for "$5.05M" is refused); a memo quote occurs word for word in the memo (3 to 200 characters); no URL or domain; no word of judgement or advice (list in code; "buy", "sell", "sale" are allowed because they describe what a proposal does); a sentence citing an admin-key movement says "not linked"/"does not link"; lengths and counts. A part that fails is dropped alone with its reason; no second call repairs it |

- No new host. The links on the site come from the facts (explorer, the team's filing, GitHub, this site's own pages written as `site:<path>`), put by code from the fact ids; links inside a memo are never opened.
- Stored in `registry/ai-summaries.json`: per item the hash (sha256 of **the facts the model is given** + memo + prompt version + model + system prompt, so a new price or scan slot makes no new request and does not replace text that has been read), model, date, the API's `usage`, what passed and what was rejected with the reason. A new request only when the hash changes; `--max-requests` (default 200) and `--limit N` cap a run. Without the key: a message, exit 0.
- `data/facts.json` (no AI) holds the facts, the fixed "Done" text of every label and each item's hash. The site shows AI text only when its hash equals the current one, and only if every digit in it sits inside a cited value; otherwise only the facts.
- One rule is in the prompt only, with no code behind it (decision of Nikolas, 2026-12-11): a question may ask only about things a fact it cites mentions. Code cannot check it without refusing true questions too; it is read by eye after each run and the methodology page says in public that code does not check it.
- In Actions the id of a batch that has not finished is kept in `registry/ai-batches/` (an id and hashes, no secret), because `.cache/` does not survive a run; the next scan continues it instead of sending a new one.
- 2026-12-11 (g5e), from the review of PR #49, and no new host or service:
  - The **prompt asks for less length than the code allows** (180 characters for a proposal line and a question, 270 for a report sentence, against 200/300 in code), so a sentence a little over the model's target is published instead of dropped. There is still **no second call** that shortens or repairs an answer.
  - A report of **more than 6 sentences** keeps its first 6, checked as always, and every sentence after them is rejected on its own, with its text, instead of the whole report being dropped.
  - `--store PATH` on `collector/summaries.py` and `collector/review_file.py` runs and reviews against another store, so a run can be read before the committed one (`registry/ai-summaries.json`, written by the scan on `main`) is touched.
  - In the scan the facts and the AI text are written **after** the price read, so the `market` fact of `data/facts.json` is the price of the same scan and not of the one before.
  - The site no longer says "No AI text passed the checks" when the facts simply changed and the AI has not been run over them again; those are two different sentences.
- 2026-12-11 (g5f), from the review of PR #50, and no new host or service:
  - The **launch budget and the spending limit are one fact**, not two, whenever both monthly amounts are known: equal amounts read "The spending limit allows the same monthly amount the launch budget set: $X" and amounts that differ give both figures in the one sentence. As two facts side by side they led the model to ask four questions about a change the data does not show (ARL, COPE, SOLO, AVICI). The fact never says the limit "has not changed since launch": code knows the two amounts are **equal**, not that the limit was never moved in between. Its source link is the company's own page, which shows the limit with its Squads account and the launch budget with the launch account. Where only one of the two amounts is known (no limit, or a limit that is not monthly), the launch budget stays its own fact with the launch account as its source.
  - A sentence or question that cites that equal-amounts fact and speaks of the limit **changing** (chang\*, increas\*, decreas\*, reduc\*, rais\*, lower\*, "now") is **refused** with its reason. "the raise" and "raised $X" are left alone: they are the money raised, not a limit that was raised.
  - The site has a **third sentence** for a missing AI text: when the request itself failed (an API error, or an answer that could not be parsed) it says the text could not be written, instead of blaming checks that never ran. The error message itself is never put on a page.

- 2026-12-11 (g5g), from the review of PR #51, and no new host or service:
  - The equal-amounts fact now **says what the data shows about movement**: "The spending limit allows the same monthly amount the launch budget set: $X, and no change to the limit has been recorded since launch." It may say that because `scripts/treasury.mjs` reads the **whole** signature history of the limit account (`spendingLimitChanges` -> `allSignatures`, pages of 1000 until a short page: no cap on the number of transactions, no time window), and the account is a PDA of the multisig and the DAO, so a limit removed and added again stays in the same history. Measured on the chain 2026-12-11 for three companies with equal amounts: ARL 7 transactions, AVICI 37, SOLO 17 &mdash; one page each, all read, and the only `MultisigAddSpendingLimit` in each is that row's own `launch_signature`. It still does not say "never changed": the sentence keeps the word *recorded*.
  - Equal amounts **and a recorded change** (moved and set back, or set again to the same amount) is no longer the same fact: it becomes a plain `budget` fact that gives the date and approval path of that change, so a text may speak of it. Where the amounts **differ**, the one fact gives both figures and the date and path of the last recorded change (or says no transaction that set the limit is recorded).
  - The refusal of a text that calls that limit a change is **wider and narrower at once**: wider in words (adjust\*, revis\*, mov(e|ed|es|ing), rose, higher, "up from", "<set|moved|went> up", "no longer", originally, "used to", and the opposite claims unchanged, stayed, never), and narrower in reach: it fires only where the word stands within **6 words of a "limit"** in the same text, so "what changed after the 4 proposals failed" is no longer refused. A bare "up" is not a listed word ("allows up to $5,000.00" is true). For `rais\*` the determiner exception ("since the raise") holds only when no "limit" follows within 6 words; the amount exception ("raised $8,000,000.00") is unconditional.
  - A **question** is refused when it names an **audit, a milestone, a roadmap, a KPI or a partnership** that no fact it cites mentions. Only these five, which the live runs actually invented; every other noun is still read by eye, and the methodology page says so.
  - One line in the model's own instructions (`SYSTEM_COMPANY`) states the limit rule, so the model is told what the code will refuse.

## 2026-12-10: "Asked -> Done" is read from each proposal's Squads VaultTransaction on the chain; no AI, no metadao.fi (`collector/onchain_asks.py`)

Decision of Nikolas, 2026-12-10: the numbers of "Asked -> Done" (amount, token, recipient) come from the instructions that run if the proposal passes, not from the text and not from a model. The metadao.fi / Haiku code (`proposal_text.py`, `extract.py`, `proposal_fields.py`) stays as it is and runs nowhere. AI is for a later step (a one-line summary per proposal, a research file per company), never for these numbers.

| Source | Used for | Allowed? | Basis |
|---|---|---|---|
| Solana RPC `getProgramAccounts` (futarchy `Proposal` accounts) and `getMultipleAccounts` (Squads `Proposal` and `VaultTransaction`, address lookup tables, token accounts, mints) | The list of futarchy proposals (the same list `scripts/treasury.mjs` indexes), whether the Squads proposal was executed, the instructions, the mint and owner of every token account in a transfer, the decimals | ✅ | Public blockchain, ~15 reads per run (batched), `RPC_URL` / the Helius key in GitHub Secrets only. Result: `data/proposal-asks.csv` |

Layouts and names, each read from the program's own source at a fixed commit (code reads, nothing is copied into the site):
- Squads v4 `3a39735d0c56249bf2ce4b16b3229d7be87ad55f`: [`state/proposal.rs`](https://github.com/Squads-Protocol/v4/blob/3a39735d0c56249bf2ce4b16b3229d7be87ad55f/programs/squads_multisig_program/src/state/proposal.rs) (status enum), [`state/vault_transaction.rs`](https://github.com/Squads-Protocol/v4/blob/3a39735d0c56249bf2ce4b16b3229d7be87ad55f/programs/squads_multisig_program/src/state/vault_transaction.rs) (the message; every Vec length is a Borsh u32; the first version of the probe read them as u8 and failed), [`state/seeds.rs`](https://github.com/Squads-Protocol/v4/blob/3a39735d0c56249bf2ce4b16b3229d7be87ad55f/programs/squads_multisig_program/src/state/seeds.rs) (the transaction and vault addresses), [`utils/executable_transaction_message.rs`](https://github.com/Squads-Protocol/v4/blob/3a39735d0c56249bf2ce4b16b3229d7be87ad55f/programs/squads_multisig_program/src/utils/executable_transaction_message.rs) (how lookup-table accounts are numbered: static keys, then the writable indexes of every lookup in order, then the readonly ones; the same as Solana's v0 message, [`loaded.rs`](https://github.com/anza-xyz/solana-sdk/blob/8f35636d7459dc5f221a03963c21fdbe33138c4e/message/src/versions/v0/loaded.rs)).
- Address lookup table account: 56-byte header, then 32-byte addresses ([`state.rs`](https://github.com/anza-xyz/solana-sdk/blob/8f35636d7459dc5f221a03963c21fdbe33138c4e/address-lookup-table-interface/src/state.rs), `LOOKUP_TABLE_META_SIZE`).
- SPL Token / Token-2022 at `7c6235d9e7f392129046fabc20ff51e6da1992ab` ([`state.rs`](https://github.com/solana-labs/solana-program-library/blob/7c6235d9e7f392129046fabc20ff51e6da1992ab/token/program/src/state.rs): token account `mint` = bytes 0-32, `owner` = bytes 32-64, mint `decimals` = byte 44; [`instruction.rs`](https://github.com/solana-labs/solana-program-library/blob/7c6235d9e7f392129046fabc20ff51e6da1992ab/token/program/src/instruction.rs): instruction numbers).
- **Jupiter DCA** (`DCA265Vj8a9CEuX1eb1LWRnDT7uK6q1xMipnNyatn23M`): the program's own publisher, `jup-ag/dca-cpi` at `545c5ee7ac1324054157a04e028d6d5e512cc756`: [`src/lib.rs`](https://github.com/jup-ag/dca-cpi/blob/545c5ee7ac1324054157a04e028d6d5e512cc756/src/lib.rs) states the program id and [`idl.json`](https://github.com/jup-ag/dca-cpi/blob/545c5ee7ac1324054157a04e028d6d5e512cc756/idl.json) the instructions, their arguments and accounts. Used only to read `open_dca` / `open_dca_v2`: `in_amount` of the input mint is what the instruction deposits (the arguments end with `Option`s, so an instruction is 43 bytes with none set and 51 with one set; a DCA instruction that does not parse exactly is `not_decoded`, never guessed). The recipient is the owner of the DCA's `in_ata` read from the chain (its DCA account if that token account is gone).
- Instruction names of Squads, futarchy and DAMM v2 are `sha256("global:<function name>")[:8]` of a function in the program's own `lib.rs` at a fixed commit (Squads above; futarchy and `damm_v2_cpi` in `metaDAOproject/programs` at `594f8fdd9ea60617822276cc09972e7074fd8a53`). Program names: only those in `PROGRAMS` in the code, each with the line of its own source that states the address (SPL Token, Token-2022, associated-token, Memo v3, System, ComputeBudget, Squads, futarchy, DAMM v2, Jupiter DCA, Metaplex Token Metadata, Lighthouse). Any other program stays an address.

Rules:
- A transfer is **USDC only if the mint read from the token account on the chain is `EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v`**; never because of where it came from. It is a treasury ask only if the source token account's owner is the vault address of the proposal's own multisig.
- Linking to `data/treasury-flows.csv` is only by `decision_ref` (`#N address`) or `prior_vote_address` with `market_decision` = "Passed", and only for the same ticker. `counterparty` in that file is the **owner** of the other USDC account (`scripts/classify.mjs`), so it is compared with the owner of the destination token account. `prior_vote_address` with `market_decision` = "none" is the time-window guess of 2026-12-09: it is kept as `link_kind` = `time_window` and never confirms an ask.
- Label (one per proposal): `as_asked`, `linked_differs`, `asked_not_found`, `moved_without_transfer_in_proposal` (only for a hard link: `decision_ref`, or `prior_vote` with `market_decision` Passed), `failed_nothing_moved`, `failed_but_moved`, `no_money`, `not_decoded`, and four added because the 191 proposals include cases the first nine do not cover: `not_launched` (Draft), `pending`, `treasury_not_tracked` (the DAO is not one of the treasuries the site reads), `other_asset_only` (asks for a token other than USDC and nothing else). A fifth was added after the Opus review of PR #48 (2026-12-10 23:30): `admin_move_in_time_window` = no USDC transfer from the treasury in the instructions and the only connected movement is a soft link (`link_kind` = `time_window`: an admin-key movement after the vote, guessed from a time window, see 2026-12-09). It does not say the movement belongs to the proposal, which `moved_without_transfer_in_proposal` does; that name is kept for a hard link only. The 7 rows that first carried it (FUTARDIO-1, FUTARDIO-4, LOYAL-4, PAYS-4, RNGR-4, UMBRA-4, ZKFG-8) are all `time_window`. `not_decoded` always says why in `label_reason`.
- A transfer that shares its transaction with an inflow into the same treasury account (for example a liquidity withdrawal) is **netted** by `treasury.mjs`, which records the net change of the account per transaction. `asked_not_found` therefore means "no outflow is linked", not "not paid": the row says so when the proposal was executed.
- The label looks only at USDC and at what the instructions say; it makes no judgement about the proposal.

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
