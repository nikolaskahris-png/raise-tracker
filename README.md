# raise-tracker

Open-source, free public record of teams that raise money onchain on Solana. The site counts each raise, what is left in the treasury, what the team is allowed to spend, and whether the team has public code. Built for the Solana Foundation Request for Startups #10, "Discovery and trading for onchain startup fundraising".

Site: https://nikolaskahris-png.github.io/raise-tracker

## At a glance (scan of 13 Dec 2026, 07:02 UTC)

Figures from `data/` as committed by that scan (commit `db09028`); GitHub figures as read on 11 Dec 2026.

- **35** raises through MetaDAO's launchpad, **$40.0M** raised in total ($40,037,732.06).
- **$8.9M** ($8,949,882.77) is still in the 33 treasuries we read. The other 2 (ACCRUE, TSET) are not read because their treasury's USDC account changed owner on 12 Nov 2026.
- **191** governance proposals read from the chain. **23** that passed paid out exactly what their instructions asked, to the same owner: $11,732,167.00 in all. The others are labelled by what the chain shows (Asked → Done on each company page).
- **10 of the 35** teams have a public code repository we could find, and 6 of them had a commit in the 90 days before it was read. "No public repo found" does not mean no work: some teams keep their code private.
- **19 of the 35** teams are named by at least one source the team wrote itself (its Blockworks filing or its metadao.fi page); for 16, no public team is disclosed in those sources.
- **30 of the 35** tokens have a price from their DAO's own pool; the other 5 pools are empty (ZKFG, PAYS, RNGR, ACCRUE, TSET).

Figures on the site link to their source: a Solana account or transaction, a GitHub page, or the formula behind them. These numbers change with each scan; the site shows the current ones.

**Check one yourself:** `node scripts/verify-launch.mjs <launch account address>` reads the launch account straight from Solana and prints what the site shows for that raise (details below).

**Read first:** the collector takes a daily snapshot into a new dated folder and never edits old ones. Whatever is offchain (GitHub activity, releases) cannot be found again for a day that was not collected. Onchain figures can be rebuilt from the transaction history with an archival RPC, at a cost. The daily collection keeps both ready and checked.

## Three parts

| Part | Code | Workflow, schedule (UTC) | Writes |
|---|---|---|---|
| **Daily snapshot** | `collector/` (Python, standard library only) | `collect.yml` (daily-snapshot), 03:17 | `data/YYYY/MM/YYYY-MM-DD/`, append-only |
| **Raise and treasury scan** | `scripts/scan.mjs`, `scripts/treasury.mjs` (Node 22, no dependencies) | `scan.yml` (scan-raises), 05:17, 11:41, 17:41 and 23:11 (a scheduled run stops at once when the data is under 5 hours old) | `data/raises.*`, `data/treasury*.csv`, `data/*-report.md`, replaced on every scan; earlier versions stay in the git history |
| **Public site** | `site/` (see `site/README.md`) | `site.yml`, after every scan on `main` and daily at 09:23 | GitHub Pages. If any check fails, nothing is deployed and the previous version stays online |
| **Data release** | `.github/workflows/release.yml` | `release.yml` (data-release), Mondays 06:37, and by hand | A GitHub Release tagged `data-YYYY-MM-DD` with the data files and `data/SCHEMA.md`. Writes to no branch; a tag that exists is never made again |

GitHub starts scheduled runs late on this repo, by up to about 8 hours (the 03:17 snapshot started at 11:01 on 15 Nov and 11:31 on 16 Nov 2026). That is why the scan has four times a day. Both data workflows share one concurrency group, so two pushes never race.

## Status (2026-12-13)

Figures are from `data/` as committed by the scan of 13 Dec 2026, 07:02 UTC (commit `db09028`; treasuries and pools read at 07:24 UTC), and by the daily snapshot of 11 Dec 2026 (GitHub). They change with each scan.

| Part | Status |
|---|---|
| Daily snapshot | ⚠️ last snapshot written on 11 Dec 2026 (run `health.json`: 102 DAOs, 0 decode errors, 191 proposals, 232 launch accounts, 102 treasury vaults). Since the first snapshot on 14 Nov 2026, **two days are missing**: **2 Dec 2026**, because GitHub's scheduler started no run that day (the runs before and after started on 1 Dec at 21:29 UTC and on 3 Dec at 02:37 UTC); and **12 Dec 2026**, because the run (started 18:30 UTC) stopped at its offline tests: three tests that counted 34 companies failed when a 35th (GARDEN) completed its raise. The tests were fixed on `main` the same day in PR #53. The run of 13 Dec 2026 had not started yet when this was checked (13 Dec, 15:53 UTC) |
| Raise scan | ✅ v0.6 and v0.7 launches decoded (41 + 184), 0 decode errors, 0 rows failing a check. 13 older launches (v0.5: 7, v0.4.1: 6) are counted but not decoded. 35 completed raises of at least $10,000 with a DAO, $40.0M raised in total |
| Treasury movements | ✅ 1,063 USDC movements classified (in and out) for the treasuries read; each admin-key movement is linked to the vote before it, or marked as having none. 33 of 35 treasuries read, 33/33 reconcile (movements sum exactly to today's balance); $8.9M in those 33. Not checked: whether the logs the RPC returns are complete |
| Asked → Done | ✅ `data/proposal-asks.csv`: 191 futarchy proposals (99 Passed, 23 Failed, 1 Removed, 68 never launched). Of the 77 launched for trading on the 35 companies' DAOs: 23 paid exactly what was asked, 1 asked and no linked outflow found, 7 with an admin-key movement only in a time window (not a chain link), 11 with no transfer in the instructions, 5 with other assets only, 15 failed with nothing moved, 15 not decoded (each with its reason). The other 46 launched ones are on DAOs the site does not track. No AI in these numbers |
| Market | ✅ `data/market.csv`: 30 of 35 tokens priced from the spot pool of their own DAO, with the USDC in the pool; 5 pools empty. A "Trade" link to Jupiter is only a link |
| Company names | ✅ from each token's onchain metadata. One project name (Ranger Finance) is added by short quotation with source (`registry/names.json`) |
| GitHub activity | ⚠️ partial. `registry/projects.json` lists 37 teams: a public repo is found for 14 (10 of the 35 raising companies; 6 with a commit in the 90 days before 11 Dec, 4 quiet), none found for 21, one says "open source" but no repo was found, one says "private". Each repo found comes from a source DECISIONS.md allows. `data/shipped.csv` (read 11 Dec): 77 repositories of 10 teams, of which 4 repositories (2 teams) have published a release since the raise |
| Team (12 Dec 2026) | ✅ in `registry/team.json`, two sources the team wrote itself, read by hand and kept apart: its Blockworks filing (11 name people, 5 none found, 19 not checked yet) and its metadao.fi company page (35 tried: 13 name people, 14 name no one, 8 not found). What a team says it has done is shown as "as stated by the team", never checked. The pages do not update themselves: each shows the day it was read |
| AI research files | ✅ written in the scan by Claude Haiku 5.5 from facts made by code (`data/facts.json`); every value in the text is checked by code before it is shown. On the site today: a research file on 35 of 35 company pages, and a one-line summary for 75 of the 77 proposals shown (2 did not pass the checks, so only their facts are shown) |
| Public site | ✅ online, built only from `data/` and `registry/` and checked before every deploy. The companies table can be filtered by public code, team, pool price and passed proposals, and sorted by every column. A bar on every page warns when the latest scan failed, or when no scan has finished for more than 48 hours |
| Data release | ✅ from this release on: weekly, `data-YYYY-MM-DD` on the Releases page, with `data/SCHEMA.md` |

## Roadmap

Planned in six deliverables, subject to funding (applying to the Solana Foundation). Weeks count from the grant start. "Third party" means an independent researcher, newsletter or media outlet, dashboard, DAO or public repository that uses or cites raise-tracker data with a public link; accounts run by the maintainer do not count. Third-party counts are **cumulative**. At each milestone the maintainer publishes `ADOPTION.md` in this repository: for each third party, its URL, the date, what data it uses, and why it is independent of the maintainer. The Foundation may strike any entry; struck entries do not count. A citation counts only if it uses a figure from raise-tracker, not a bare link.

| Week | Line | What |
|---|---|---|
| 6 | **P1** | Metaplex Genesis raises covered (official API), on the site and in the weekly dataset release, with the schema extended to them |
| 6 | **A1** | 2 third parties use or cite the data, each with a public URL |
| 14 | **P2** | Star raises covered (read from the chain); free public alerts for new raises, large treasury movements and new proposals, through a Telegram channel and an RSS feed; daily snapshots on at least 87 of 90 days, each missing day listed in the repository with its cause |
| 14 | **A2** | 5 third parties in total, and 25 members in the public Telegram alerts channel |
| 26 | **P3** | For each of MetaDAO's 13 older launches (v0.4.1, v0.5), either the raise decoded or a written reason it cannot be, with the transaction; daily snapshots on at least 174 of 180 days, each missing day listed with its cause; a runbook so anyone can run the pipeline |
| 26 | **A3** | 10 third parties in total, and 50 members in the public Telegram alerts channel |

Dataset downloads from GitHub Releases are reported at each milestone, but are not a payment condition (automated downloads inflate them).

## What the snapshot collects, daily

| File | What | Source |
|---|---|---|
| `futarchy_daos.jsonl.gz` | The MetaDAO DAOs found: raw account + decoded treasury vault, token, monthly spending limit, team address | Solana RPC |
| `futarchy_proposals_raw.jsonl.gz` | The governance proposals found (raw) | Solana RPC |
| `launches_raw.jsonl.gz` | The MetaDAO launchpad raises of v0.5–v0.8 found (raw) | Solana RPC |
| `treasuries.jsonl` | SOL + token balances of each DAO's treasury vault | Solana RPC |
| `github.jsonl` | Public repos and commits in the last 30 days, for owners in `registry/projects.json` | GitHub API |
| `health.json` | What ran, how long, what failed. A failed look is recorded as failed, never as zero | — |

Not collected on purpose: investor funding records, stake accounts and LP positions, because they are private individuals' wallets.

## Check a figure yourself

```
node scripts/verify-launch.mjs <launch account address>
```

Reads the launch account straight from Solana and prints the figures the site shows for that raise. No dependencies; Node 18 or later.

## Secrets

`HELIUS_API_KEY` (scan) and the optional `RPC_URL` (snapshot) live in GitHub Secrets only, never in the repo.

## Tests

- Snapshot decoder: `python tests/test_decode.py` → `PASS`
- Scripts: `node --test scripts/test/*.test.mjs` (also run by the site's `npm test`)
- Site: see `site/README.md`

## Sources and what is missing

The sources the code uses, and what allows each: DECISIONS.md. Open questions: OPEN.md.

## Download the data

Each week (and when a maintainer starts it) the data is published as a dated release on the [Releases page](https://github.com/nikolaskahris-png/raise-tracker/releases), tagged `data-YYYY-MM-DD`: every CSV in `data/`, `raises.json`, `facts.json`, `registry/team.json`, `registry/projects.json`, `registry/names.json`, the licence and [`data/SCHEMA.md`](data/SCHEMA.md), which says what every column is, its unit, where it comes from and when it changes. A release is a fixed copy of that day; the files on `main` keep changing with each scan. Data licence: CC BY 4.0.

## License

- **Code:** Apache-2.0, see [LICENSE](LICENSE).
- **Data** (`data/`): CC BY 4.0, see [data/LICENSE](data/LICENSE). Credit "raise-tracker" and link to this repository.
- **Onchain figures** come from the Solana blockchain, which this project does not own. Where a file has a short quotation from another source, it is given only with a link to that source and stays with its author.
