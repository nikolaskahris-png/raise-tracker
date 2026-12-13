# raise-tracker data: what each file and column is

This file describes the files published in each `data-YYYY-MM-DD` release of this repository (`.github/workflows/release.yml`). Every description says what the code that writes the file does, and nothing more. Licence: CC BY 4.0 (see `LICENSE`); credit "raise-tracker" and link to the repository.

**Where a value comes from**, in the "Source" column:

- **chain**: read from Solana mainnet through an RPC provider, or computed by code from values read there.
- **GitHub**: read from the GitHub REST API (`api.github.com`), public repositories only.
- **by hand**: written into the file by a person who read a page in a browser; it does not update itself. The page and the day it was read are in the file.
- **code**: a rule of this project (for example a threshold in `constants.json`), applied by the code named.

**When a file changes.** The *scan* (workflow `scan-raises`, `scan.yml`) is scheduled four times a day; a scheduled run stops at once when the data is less than five hours old, and GitHub often starts scheduled runs hours late. The *daily snapshot* (workflow `daily-snapshot`, `collect.yml`) is scheduled once a day. A file is replaced as a whole on each run that writes it; earlier versions stay in the git history. A file that needs every item to be read (`commits-monthly.csv`, `shipped.csv`) is not replaced at all when one read fails.

**Formats.** Times are UTC, ISO 8601 (`2026-12-13T07:25:00.000Z` or `…:00Z`); days are `YYYY-MM-DD`. Addresses and signatures are base58. A list inside one CSV cell is separated by spaces unless the column says otherwise. An empty cell means "not set" or "not read", as the column says, and never zero. Amounts named `_usd` are amounts of the raise's quote token (USDC) divided by 10^6; they are USDC, not a conversion to dollars.

## `raises.csv`

One row per launch account of MetaDAO's launchpad programs (every version, every state, test launches included). Written by `scripts/scan.mjs` on each scan. Rows of the versions that are not decoded (`v05`, `v041`) carry only `version`, `launch`, `decoded` and `bytes`.

| Column | What it is | Unit | Source |
|---|---|---|---|
| `version` | The launchpad program version that owns the account: `v06`, `v07`, `v08` (decoded), `v05`, `v041` (counted, not decoded) | text | chain |
| `launch` | The launch account's address | address | chain |
| `decoded` | `yes`; `no` (a version whose layout is not decoded); `error` (decoding failed; the error is in `scan-report.md`) | text | code |
| `metadata_account` | The token's Metaplex metadata account; empty when it does not exist | address | chain |
| `metadata_name` | The name the token's metadata declares (chosen by whoever controls the metadata); empty when none | text | chain |
| `metadata_symbol` | The symbol the token's metadata declares; empty when none | text | chain |
| `base_mint` | The token's mint | address | chain |
| `state` | The launch state stored in the account: `Initialized`, `Live`, `Closed`, `Complete` or `Refunding` | text | chain |
| `launch_authority` | The key that started the raise | address | chain |
| `track` | `test` when `minimum_raise_usd` is under `min_real_raise_usd` in `constants.json`; otherwise `permissionless` when `launch_authority` is `permissionless_authority` in `constants.json` (our identification of MetaDAO's permissionless platform, not declared onchain); otherwise `curated`, which only means "another launch authority": we do not know who controls those keys or how their raises were chosen | text | code |
| `started_utc` | When the raise started (the account's timestamp); empty when not set | time | chain |
| `closed_utc` | When the raise closed; empty when not set | time | chain |
| `completed_utc` | When the raise completed; empty when not set | time | chain |
| `duration_days` | The raise length set in the account (`seconds_for_launch` / 86,400) | days | chain |
| `minimum_raise_usd` | The minimum raise set in the account | USDC | chain |
| `committed_usd` | The total investors committed | USDC | chain |
| `raised_usd` | The amount raised: `final_raise_amount` for `v06`; for `v07` and later, `total_approved_amount` when `state` is `Complete`, else empty | USDC | chain |
| `oversubscription` | `committed_usd` / `raised_usd`, two decimals; empty when nothing was raised | ratio | code |
| `monthly_budget_usd` | The team's monthly spending limit set at launch | USDC per month | chain |
| `budget_wallets` | How many wallets may draw on that limit | count | chain |
| `budget_wallet_list` | Those wallets | addresses | chain |
| `token_decimals` | The token's decimals, read from its mint account; empty when not readable | count | chain |
| `performance_package_tokens` | The performance package set in the account, in whole tokens (`token_decimals` applied) | tokens | chain |
| `insider_lock_months` | Months until insiders can unlock, as set in the account | months | chain |
| `dao` | The futarchy DAO account recorded in the launch account; empty when not set | address | chain |
| `dao_vault` | The DAO's vault recorded in the launch account; empty when not set | address | chain |
| `team_address` | The team address recorded in the launch account | address | chain |
| `bytes` | The size of the account's data | bytes | chain |
| `checks` | `OK`, or the checks the row fails, space-separated: `discriminator` (the first 8 bytes are not a Launch account's), `quote_not_usdc` (the quote mint is not USDC, so `_usd` amounts are not USDC), `trailing_bytes` (non-zero bytes after the decoded fields), `budget_over_1_6` (six months of `monthly_budget_usd` exceed `minimum_raise_usd`) | text | code |

## `raises.json`

The same rows as `raises.csv`, written by `scripts/scan.mjs` in the same run. Top level: `scanned_at` (when the file was written, time), `scanned_slot` (the slot at the start of the scan), `programs` (each version and its program address), `counts` (launch accounts found per version) and `rows`. Each row has the columns of `raises.csv` and one more field, `performance_package_raw`: the performance package in the token's base units, as an integer string.

## `treasury.csv`

One row per **company**: a raise whose `state` is `Complete`, whose minimum is at least `min_real_raise_usd` and that has a DAO, and whose treasury USDC account could be read and is owned by the DAO's vault. A company whose account could not be read is not in the file; the reason is in `treasury-report.md`. Written by `scripts/treasury.mjs` on each scan. Amounts are summed from the movements in `treasury-flows.csv`, as absolute values, two decimals.

| Column | What it is | Unit | Source |
|---|---|---|---|
| `ticker` | The token's onchain symbol, else the first 8 characters of its mint | text | chain |
| `base_mint` | The token's mint | address | chain |
| `launch` | The launch account | address | chain |
| `dao` | The futarchy DAO | address | chain |
| `dao_vault` | The DAO's vault | address | chain |
| `track` | As in `raises.csv` | text | code |
| `raised_usd` | As in `raises.csv` | USDC | chain |
| `start_treasury_usd` | The USDC the launch transaction put into the treasury (equals `launch_funding_usd`) | USDC | chain |
| `balance_now_usd` | The treasury USDC account's balance at `balance_slot` | USDC | chain |
| `launch_funding_usd` | Sum of movements of class `launch_funding` | USDC | chain |
| `inflow_other_usd` | Sum of movements of class `inflow_other` | USDC | chain |
| `team_budget_usd` | Sum of movements of class `team_budget` (draws through the monthly limit) | USDC | chain |
| `market_approved_usd` | Sum of movements of class `market_approved` | USDC | chain |
| `admin_after_vote_usd` | Sum of movements of class `admin_after_vote` | USDC | chain |
| `admin_vote_passed_after_usd` | Sum of movements of class `admin_vote_passed_after` | USDC | chain |
| `admin_vote_no_finalize_usd` | Sum of movements of class `admin_vote_no_finalize` | USDC | chain |
| `admin_no_vote_found_usd` | Sum of movements of class `admin_no_vote_found` | USDC | chain |
| `admin_against_market_usd` | Sum of movements of class `admin_against_market` | USDC | chain |
| `liquidation_usd` | Sum of movements of class `liquidation` | USDC | chain |
| `other_out_usd` | Sum of movements of class `other_out` | USDC | chain |
| `months_since_raise` | Time from `completed_utc` (else `closed_utc`) to the moment of the scan, divided by `average_month_days` in `constants.json`, two decimals | months | code |
| `periods_started` | Spending-limit periods of `spending_limit_period_days` (`constants.json`) started since the raise, at least 1 | count | code |
| `monthly_budget_usd` | As in `raises.csv`: the monthly limit at launch | USDC per month | chain |
| `budget_allowed_usd` | `monthly_budget_usd` × `periods_started` | USDC | code |
| `spending_limit_now_usd` | The amount the team's Squads spending-limit account holds now; empty when the account does not exist or did not match the DAO | USDC per period | chain |
| `spending_limit_period` | That account's period (for example `Month`); empty when there is no account | text | chain |
| `limit_changed` | `yes` when `spending_limit_now_usd` differs from `monthly_budget_usd` by more than half a cent, `no` when not, `unknown` when no limit account was read | text | code |
| `max_30day_team_draw_usd` | The largest sum of `team_budget` draws inside any window of `spending_limit_period_days` days | USDC | code |
| `team_budget_used_pct` | 100 × `team_budget_usd` / `budget_allowed_usd`, one decimal; can pass 100 when the limit was raised after launch; empty when `budget_allowed_usd` is 0 | percent | code |
| `reconciles` | `yes` when the sum of every movement equals `balance_now_usd` within $0.01, else `NO` | text | code |
| `treasury_usdc_account` | The vault's associated USDC token account | address | chain |
| `squads_multisig` | The DAO's Squads multisig | address | chain |
| `spending_limit_account` | The team's Squads spending-limit account | address | chain |
| `balance_slot` | The slot at which `balance_now_usd` was read | slot | chain |
| `launch_signature` | The transaction that funded the treasury at launch | signature | chain |
| `launch_other_usdc` | The USDC that launch transaction paid to accounts other than the treasury, six decimals | USDC | chain |
| `launch_other_recipients` | Those payments, each `owner:token_account:amount` | text | chain |
| `spending_limit_changes` | Each transaction after launch that set or removed the limit, each `time\|signature\|path\|action\|amount\|period`: `path` is `admin` (MetaDAO's admin path approved it), `proposal` (a passed futarchy proposal approved it) or `other` (not identified); `action` is `set` or `removed` (no amount then) | text | chain |

## `treasury-flows.csv`

One row per successful transaction that changed the USDC balance of a treasury in `treasury.csv`. Written by `scripts/treasury.mjs` (classification in `scripts/classify.mjs`) on each scan.

| Column | What it is | Unit | Source |
|---|---|---|---|
| `ticker` | As in `treasury.csv` | text | chain |
| `base_mint` | The token's mint | address | chain |
| `track` | As in `raises.csv` | text | code |
| `time_utc` | The transaction's block time | time | chain |
| `usdc` | The change of the treasury USDC account in this transaction: positive in, negative out, six decimals | USDC | chain |
| `class` | `launch_funding` (an inflow in a launchpad transaction); `inflow_other` (any other inflow); `team_budget` (an outflow through Squads `SpendingLimitUse`); `liquidation` (an outflow in a transaction running a liquidation instruction); for an outflow through a Squads vault transaction: `market_approved` (its futarchy proposal Passed and that proposal's `FinalizeProposal` approved it), `admin_after_vote`, `admin_vote_passed_after`, `admin_vote_no_finalize`, `admin_no_vote_found` (approved through MetaDAO's admin path; the four say when a Passed proposal on the same DAO passed relative to the movement, see `prior_vote_*`), `admin_against_market` (admin path, and its own proposal is not Passed); `other_out` (any other outflow) | text | code |
| `approval` | For a Squads vault transaction: how its Squads proposal was approved (`market_approved`, `admin_approved` or `unknown` with the instructions seen), `by` the keys that signed the admin-path transactions, `(executed via admin key)` when so, and `proposal=` the Squads proposal; empty for other movements | text | chain |
| `market_decision` | The state of the futarchy proposal linked to that Squads proposal (for example `Passed`), or `none` when no futarchy proposal is linked; empty for other movements | text | chain |
| `decision_ref` | That futarchy proposal as `#number address`; empty when none | text | chain |
| `prior_vote_number` | For the admin-path classes: the number of the proposal shown with the movement: its own proposal when that Passed, else the Passed proposal on the same DAO picked by time (within `admin_vote_window_days` of `constants.json`). When `market_decision` is `none`, this is a **time window, not a link** the chain makes | count | chain |
| `prior_vote_address` | That proposal's address | address | chain |
| `prior_vote_finalize_signature` | That proposal's `FinalizeProposal` transaction; empty when not found | signature | chain |
| `prior_vote_finalized_utc` | That transaction's block time; empty when not found | time | chain |
| `counterparty` | The owners of the other USDC accounts in the transaction whose balance moved the opposite way (owner wallets, not token accounts) | addresses | chain |
| `signature` | The transaction | signature | chain |
| `instructions` | The `program:instruction` names in the transaction's logs, each once | text | chain |

## `market.csv`

One row per company (the raises of `treasury.csv`'s rule, whether or not the treasury could be read). Written by `scripts/market.mjs` on each scan, from the DAO account's pools; no price comes from a third-party site. Method from `metaDAOproject/futarchy-external-api` (MIT), `src/services/priceService.ts`.

| Column | What it is | Unit | Source |
|---|---|---|---|
| `ticker` | As in `treasury.csv` | text | chain |
| `mint` | The token's mint | address | chain |
| `price_usdc` | The spot pool's quote reserve / base reserve, decimals applied, 12 decimals; empty when there is no price (`note` says why) | USDC per token | chain |
| `pool_usdc` | The USDC in the pool, counted once: the spot pool's USDC reserve, plus the pass pool's while a proposal is live; fee balances not counted; two decimals | USDC | chain |
| `scanned_at` | When the DAO accounts were read | time | code |
| `dao` | The DAO account read | address | chain |
| `slot` | The slot of that read | slot | chain |
| `pool_state` | `spot`, or `futarchy` while a proposal is live (half of the spot reserves are then in the pass and fail pools); empty when the account was not decoded | text | chain |
| `base_reserves_raw` | The spot pool's token reserve, in base units | integer | chain |
| `quote_reserves_raw` | The spot pool's USDC reserve, in base units | integer | chain |
| `pass_quote_reserves_raw` | The pass pool's USDC reserve, in base units, only while a proposal is live | integer | chain |
| `note` | Why there is no price: for example `spot pool is empty (a reserve is zero)`, the quote token is not USDC, the DAO account was not found or not decoded; empty when there is a price | text | code |

## `proposal-asks.csv`

"Asked → Done": one row per futarchy proposal account on the chain (every DAO, every state). What its Squads vault transaction's instructions ask, set next to the treasury movements the chain links to it. Written by `collector/onchain_asks.py` on each scan, only after the treasury step of the same run succeeded. No AI and no website: Solana RPC only.

| Column | What it is | Unit | Source |
|---|---|---|---|
| `ticker` | The symbol of the company the DAO belongs to; else the symbol of any raise recorded with this DAO; else empty | text | chain |
| `number` | The proposal's number on its DAO | count | chain |
| `proposal` | The futarchy proposal account | address | chain |
| `state` | The proposal's state on the chain (for example `Draft`, `Passed`, `Failed`, `Removed`) | text | chain |
| `vault_transaction` | The Squads vault transaction the proposal would execute; empty when not found | address | chain |
| `executed` | `yes` when the Squads proposal's status is `Executed`, `no` for any other status, `unknown` when it was not read | text | chain |
| `label` | What the chain shows, one of: `as_asked` (Passed; a USDC transfer from the treasury in the instructions, and a linked movement of the same amount to the same owner); `linked_differs` (a linked movement with another amount or owner; `label_reason` says what differs); `asked_not_found` (a USDC transfer in the instructions, no linked movement); `moved_without_transfer_in_proposal` (no such transfer in the instructions, yet a linked movement); `admin_move_in_time_window` (no such transfer; an admin-key movement follows the vote only in a time window, which is not a link); `failed_nothing_moved` / `failed_but_moved` (Failed or Removed, without / with a linked movement); `other_asset_only` (only transfers of other assets); `no_money` (no transfer and no linked movement); `not_decoded` (something could not be decoded; `label_reason` says what); `not_launched` (Draft: never launched for trading); `pending` (trading still open); `treasury_not_tracked` (the DAO is not a company's in `treasury.csv`) | text | code |
| `label_reason` | The reason, in words, with the amounts it compared | text | code |
| `ask_mint` | The mint of each token transfer in the instructions, read from the source token account on the chain (`?` when not readable) | addresses | chain |
| `ask_amount` | The amount of each of those transfers, in whole tokens (the mint's decimals), same order | tokens | chain |
| `ask_recipient_owner` | The owner of each destination token account, same order (`?` when not readable) | addresses | chain |
| `done_usdc` | The sum of the treasury outflows **linked** to this proposal, as a positive number, six decimals; empty when none. Linked means: the movement's `decision_ref` names this proposal, or its `prior_vote_address` names it with `market_decision` `Passed`. A time-window match is not counted | USDC | chain |
| `done_signatures` | Those movements' transactions | signatures | chain |
| `memo` | The text of the memo instructions in the vault transaction, one per line. Written by whoever made the proposal; on the chain | text | chain |
| `memo_links` | The links found in the memo. They are never opened | text | code |
| `programs` | The programs the instructions call: a name only where the program's own published source gives it, else the address | text | chain |
| `decode_status` | `ok`, or `not_decoded:` and the reasons | text | code |
| `dao` | The proposal's DAO | address | chain |
| `tracked` | `yes` when the DAO belongs to a company (the rule of `treasury.csv`), else `no` | text | code |
| `squads_status` | The Squads proposal's status (for example `Active`, `Approved`, `Rejected`, `Executed`); empty when not read | text | chain |
| `link_kind` | `decision_ref` when a linked movement exists, `time_window` when only a time-window match exists, else empty | text | code |

## `commits-monthly.csv`

One row per public repository and month, from the month of the raise to the month it was read, zero months included. Written by `collector/commits.py` in the daily snapshot. Repositories: the GitHub owners of `registry/projects.json` entries with status `found`, forks left out.

| Column | What it is | Unit | Source |
|---|---|---|---|
| `ticker` | The project's ticker, as in `registry/projects.json` | text | by hand |
| `base_mint` | The project's token mint | address | by hand |
| `repo` | `owner/name` | text | GitHub |
| `month` | `YYYY-MM` | month | code |
| `commits` | Commits on the repository's default branch in that month, by committer date, UTC, from the raise on. A repository last pushed before the raise is counted as zero without reading its commits | count | GitHub |
| `last_commit` | The newest commit since the raise on the default branch (the same on every row of the repository); empty when none | time | GitHub |
| `contributors_repo` | Different people who committed to this repository's default branch since the raise: GitHub logins, or the author email when a commit has no login; accounts ending in `[bot]` left out. Only the count is stored | count | GitHub |
| `contributors_project` | The same, across all the project's repositories (one person in two repositories counts once) | count | GitHub |
| `read_at` | The day it was read | day | code |

## `shipped.csv`

One row per repository of `commits-monthly.csv`. Written by `collector/shipped.py` in the daily snapshot.

| Column | What it is | Unit | Source |
|---|---|---|---|
| `ticker` | As in `commits-monthly.csv` | text | by hand |
| `base_mint` | As in `commits-monthly.csv` | address | by hand |
| `repo` | `owner/name` | text | GitHub |
| `releases_since_raise` | Published releases since the raise that are not pre-releases (drafts never count) | count | GitHub |
| `prereleases_since_raise` | Published pre-releases since the raise | count | GitHub |
| `latest_release_tag` | The tag of the newest published release that is not a pre-release; empty when none | text | GitHub |
| `latest_release_date` | Its publication day | day | GitHub |
| `latest_release_url` | Its page on GitHub | URL | GitHub |
| `contributors_since_raise` | `contributors_repo` of `commits-monthly.csv` | count | GitHub |
| `contributors_project_since_raise` | `contributors_project` of `commits-monthly.csv` | count | GitHub |
| `read_at` | The day it was read | day | code |

## `facts.json`

The facts the site shows in "Asked → Done" and in each company's "Research file", made by code (`collector/facts.py`) from the files above and the registry, on each scan. No AI writes them. Top level: `_about`, `proposals` (every row of `proposal-asks.csv` except `not_launched`) and `companies` (every company the site shows).

- A **proposal** has `id` (`TICKER-N`, or the first 8 characters of the proposal address and `-N` when there is no ticker), `ticker`, `number`, `proposal`, `state`, `label`, `vault_transaction`, `ask_mint`, `ask_amount`, `done_usdc`, `done_signatures` and `memo` (as in `proposal-asks.csv`, lists as arrays), `done_text` (the fixed English wording of the label, set in code), `hash` and `facts`.
- A **company** has `mint`, `symbol`, `name`, `hash` and `facts`.
- A **fact** has `id`, `kind`, `text` (English, written by code), `display_values` (the exact spellings of its numbers, dates, addresses and tickers), `url` (where a reader checks it: the explorer, GitHub, the team's filing or page, or a page of the site, written `site:` and the path) and `for_model` (`false` for facts that change at every scan: the price and pool, a balance's slot, the months since the raise).
- `hash` is a sha256 over exactly what the model is given (the facts with `for_model` true, without their links, and the memo), the prompt version, the model and its system prompt (`collector/summaries.py` `item_hash`). The site shows a text written by the model only beside the facts with the same hash. Those texts are not in this release.

## `team.json` (from `registry/`)

Each team as it describes itself, in two sources kept apart, both **read by hand**; nothing in it is checked by this project. Keyed by token mint.

- Top-level fields, from the team's own Blockworks Token Transparency filing: `company`, `ticker`, `status` (`named`, `none_named`, `no_filing_found`, `not_checked`), `filing` (link), `filing_version`, `people` (each `name`, `title` and `table`, as the filing gives them), `note`, `read` (day read) and `checked` (day checked again). Past work from the filing is not copied: follow the link.
- `metadao`: the team's own company page on metadao.fi (About), read by hand with MetaDAO's written permission: `source`, `read`, `status` (`named`, `none_named`, `page_not_found`), `page`, `page_name`, `tried` (addresses tried when no page was found), `people` (each `name`, `role` or null, and `links` the team put on the page), `says` (what the team says it has done, summarised in English, each with `who` and `text`; **as stated by the team**), `links` (the team's own links) and `note`.
- `_rules` repeats these rules.

## `projects.json` (from `registry/`)

Where each team's public code is, **by hand**, from a source that allows it. `projects` is a list; each entry has `name`, `ticker`, `base_mint`, `github` (GitHub owners), `status` (`found`; `not_found`, which never means "no commits"; `private_declared`, the team's own filing says the code is private; `open_declared_not_found`, the filing says it is open but no repository was found), `source` (`kind`, `page` and `note`: the page where the link was found), `confidence` (`A`: linked from the team's own page; `B`: found through the GitHub API and counted apart; empty otherwise), `checked` (day) and `note`. `_rules` repeats the rules.

## `names.json` (from `registry/`)

Every company's name comes from its token's onchain metadata. An entry here, keyed by token mint, either adds a project name quoted word for word from a published article (`project`, `quote`, `source`, `publisher`, `published`, `read`), or only links an article for reading (`reading`), which never changes a name and is never quoted. **By hand.**

## `LICENSE`

The data licence: Creative Commons Attribution 4.0 International (CC BY 4.0).
