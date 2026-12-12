// Loads every input file and joins them into the shape the pages render.
import { existsSync, readFileSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { join } from 'node:path';
import { sum, type Micro } from './money.ts';
import {
  FLOW_CLASSES, parseCommits, parseFlows, parseProjects, parseShipped, parseNames, parseReadings, parseMarket, parseRaises, parseScanReport, parseTeams, parseTreasury, parseTreasuryReport,
  type CommitRow, type MarketRow, type Project, type ShippedRow, type Team, type PressName, type Reading, type Flow, type FlowClass, type Raise, type ScanReport, type TreasuryReport, type TreasuryRow, type UndecodedLaunch,
} from './schema.ts';

export { MIN_REAL_RAISE } from './constants.ts';
import { C, MIN_REAL_RAISE } from './constants.ts';
import { readResearch, type Research } from './research.ts';

export type Inputs = {
  readonly raises: readonly (Raise | UndecodedLaunch)[];
  readonly treasury: readonly TreasuryRow[];
  readonly flows: readonly Flow[];
  readonly scanReport: ScanReport;
  readonly treasuryReport: TreasuryReport;
  readonly names: ReadonlyMap<string, PressName>;
  readonly readings: ReadonlyMap<string, Reading>;
  readonly commits: readonly CommitRow[];
  readonly shipped: readonly ShippedRow[];
  /** Token price and pool liquidity per company (market.csv); empty when the scan has not written the file yet. */
  readonly market: readonly MarketRow[];
  readonly projects: readonly Project[];
  /** registry/team.json: each team as its Blockworks filing and its metadao.fi company page give it; empty when the file is not there. */
  readonly teams?: ReadonlyMap<string, Team>;
  /** data/facts.json + registry/ai-summaries.json (Asked -> Done, research files); empty when the files are not there. */
  readonly research?: Research;
  /** sha256 of raises.csv exactly as the site read it (line endings normalised to LF, as the scan wrote it). */
  readonly raisesCsvSha: string;
};

export function readInputs(dataDir: string, registryDir: string): Inputs {
  const f = (name: string) => readFileSync(join(dataDir, name), 'utf8');
  return {
    raises: parseRaises(f('raises.csv')),
    raisesCsvSha: createHash('sha256').update(f('raises.csv').replace(/\r\n?/g, '\n')).digest('hex'),
    treasury: parseTreasury(f('treasury.csv')),
    flows: parseFlows(f('treasury-flows.csv')),
    scanReport: parseScanReport(f('scan-report.md')),
    treasuryReport: parseTreasuryReport(f('treasury-report.md')),
    names: parseNames(readFileSync(join(registryDir, 'names.json'), 'utf8')),
    readings: parseReadings(readFileSync(join(registryDir, 'names.json'), 'utf8')),
    commits: parseCommits(f('commits-monthly.csv')),
    shipped: parseShipped(f('shipped.csv')),
    market: existsSync(join(dataDir, 'market.csv')) ? parseMarket(f('market.csv')) : [],
    projects: parseProjects(readFileSync(join(registryDir, 'projects.json'), 'utf8')),
    teams: existsSync(join(registryDir, 'team.json')) ? parseTeams(readFileSync(join(registryDir, 'team.json'), 'utf8')) : new Map(),
    research: readResearch(dataDir, registryDir),
  };
}

/**
 * A company name. "onchain": the name and symbol the token declares in its Metaplex metadata account
 * (verifiable onchain, but set by whoever controls the metadata). "press" adds a project name quoted verbatim from an article.
 */
export type Name =
  | { readonly kind: 'onchain'; readonly name: string; readonly symbol: string; readonly account: string; readonly press: PressName | null }
  | { readonly kind: 'none' };

export type Treasury = {
  readonly row: TreasuryRow;
  readonly flows: readonly Flow[]; // newest first
  readonly byClass: Readonly<Record<FlowClass, Micro>>; // absolute amounts, summed exactly from flows
  readonly totalIn: Micro;
  readonly totalOut: Micro;
  readonly net: Micro;
};

/**
 * What a company's public code shows. `active` and `quiet` come from the public commits we read; `private` and `open_declared`
 * are what the team's own filing says (we do not measure them); `none`: a search found no repository; `unchecked`: nobody has looked yet.
 */
export type CodeInfo =
  | { readonly kind: 'active' | 'quiet'; readonly repos: readonly string[]; readonly lastCommit: Date | null; readonly lastRepo: string | null; readonly readAt: Date; readonly daysAgo: number | null; readonly months: readonly { readonly month: string; readonly commits: number }[] }
  | { readonly kind: 'private' | 'open_declared'; readonly filing: string }
  | { readonly kind: 'none' | 'unchecked' };

export function codeOf(mint: string, projects: readonly Project[], commits: readonly CommitRow[]): CodeInfo {
  const p = projects.find((x) => x.mint === mint);
  if (!p) return { kind: 'unchecked' };
  if (p.status === 'not_found') return { kind: 'none' };
  if (p.status === 'private_declared') return { kind: 'private', filing: p.sourcePage ?? '' };
  if (p.status === 'open_declared_not_found') return { kind: 'open_declared', filing: p.sourcePage ?? '' };
  const rows = commits.filter((c) => c.mint === mint);
  const readAt = rows[0]?.readAt ?? new Date(0);
  const byMonth = new Map<string, number>();
  for (const r of rows) byMonth.set(r.month, (byMonth.get(r.month) ?? 0) + r.commits);
  const months = [...byMonth.entries()].sort(([a], [b]) => a.localeCompare(b)).map(([month, n]) => ({ month, commits: n }));
  const last = rows.filter((r) => r.lastCommit).sort((a, b) => (b.lastCommit as Date).getTime() - (a.lastCommit as Date).getTime())[0];
  const lastCommit = last?.lastCommit ?? null;
  // Whole UTC days between the commit's day and the day it was read (a commit made later on the read day is 0 days ago).
  const day = (d: Date): number => Math.floor(d.getTime() / 86_400_000);
  const daysAgo = lastCommit ? Math.max(0, day(readAt) - day(lastCommit)) : null;
  const repos = [...new Set(rows.map((r) => r.repo))].sort();
  const active = daysAgo !== null && daysAgo <= C.public_code_quiet_days;
  return { kind: active ? 'active' : 'quiet', repos, lastCommit, lastRepo: last?.repo ?? null, readAt, daysAgo, months };
}

/** What a company's repositories show as numbers: releases and how many people committed, since the raise. */
export type Shipped = {
  readonly repos: readonly ShippedRow[]; // one per repository, by name
  readonly releases: number; // all repositories together
  readonly prereleases: number;
  readonly people: number; // different people across all repositories (not the sum of the per-repository counts)
  readonly latest: ShippedRow | null; // the repository whose latest release is the newest
  readonly owner: string;
  readonly readAt: Date;
};

export function shippedOf(mint: string, rows: readonly ShippedRow[]): Shipped | null {
  const repos = rows.filter((r) => r.mint === mint).sort((a, b) => a.repo.localeCompare(b.repo));
  const first = repos[0];
  if (!first) return null;
  const withLatest = repos.filter((r) => r.latestDate !== null).sort((a, b) => (b.latestDate as Date).getTime() - (a.latestDate as Date).getTime());
  return {
    repos, releases: repos.reduce((a, r) => a + r.releases, 0), prereleases: repos.reduce((a, r) => a + r.prereleases, 0),
    people: first.contributorsProject, latest: withLatest[0] ?? null, owner: first.repo.split('/')[0] ?? '', readAt: first.readAt,
  };
}

export type Company = {
  readonly raise: Raise;
  readonly name: Name;
  readonly displayName: string;
  readonly treasury: Treasury | null; // null: the treasury could not be read (see problems)
  readonly problem: string | null;
  /** An article only linked for reading (names.json "reading"): never quoted, never used for the name. */
  readonly reading: Reading | null;
  readonly code: CodeInfo;
  readonly shipped: Shipped | null;
  readonly market: MarketRow | null; // null: no market.csv row for this company
  readonly team: Team | null; // null: team.json has no entry for this company
};

export type Site = {
  readonly inputs: Inputs;
  readonly decoded: readonly Raise[];
  readonly undecoded: readonly UndecodedLaunch[];
  readonly real: readonly Raise[]; // minimum >= $10,000
  readonly companies: readonly Company[]; // completed real raises with a DAO
  readonly allFlows: readonly Flow[];
};

export function nameOf(r: Raise, names: ReadonlyMap<string, PressName>): Name {
  if (r.metadataAccount && r.metadataName && r.metadataSymbol) {
    return { kind: 'onchain', name: r.metadataName, symbol: r.metadataSymbol, account: r.metadataAccount, press: names.get(r.mint) ?? null };
  }
  return { kind: 'none' };
}

/** Every name, symbol and mint prefix the data gives: the only texts a label may show with digits in them. */
export function identifiersOf(site: Site): Set<string> {
  const out = new Set<string>();
  for (const r of site.decoded) {
    for (const s of [r.metadataName, r.metadataSymbol]) if (s) out.add(s);
    out.add(`${r.mint.slice(0, 8)}…`);
  }
  for (const c of site.companies) {
    out.add(c.displayName);
    if (c.name.kind === 'onchain' && c.name.press) out.add(c.name.press.project);
  }
  return out;
}

/** "Project (SYMBOL)" when a press name adds the project, else the onchain name, else the mint prefix. */
export function displayNameOf(r: Raise, name: Name): string {
  if (name.kind === 'onchain') return name.press ? `${name.press.project} (${name.symbol})` : name.name;
  return `${r.mint.slice(0, 8)}…`;
}

export function buildSite(inputs: Inputs): Site {
  const decoded = inputs.raises.filter((r): r is Raise => r.decoded);
  const undecoded = inputs.raises.filter((r): r is UndecodedLaunch => !r.decoded);
  const real = decoded.filter((r) => r.minimum >= MIN_REAL_RAISE);
  const treasuryByMint = new Map(inputs.treasury.map((t) => [t.mint, t]));
  const flowsByMint = new Map<string, Flow[]>();
  for (const f of inputs.flows) {
    const list = flowsByMint.get(f.mint) ?? [];
    list.push(f);
    flowsByMint.set(f.mint, list);
  }
  const problemFor = (label: string) => inputs.treasuryReport.problems.find((p) => p.startsWith(`${label}:`)) ?? null;

  const companies: Company[] = real
    .filter((r) => r.state === 'Complete' && r.dao !== null)
    .map((r) => {
      const name = nameOf(r, inputs.names);
      const displayName = displayNameOf(r, name);
      const row = treasuryByMint.get(r.mint);
      let treasury: Treasury | null = null;
      if (row) {
        const flows = [...(flowsByMint.get(r.mint) ?? [])].sort((a, b) => b.time.getTime() - a.time.getTime());
        const byClass = {} as Record<FlowClass, Micro>;
        for (const c of FLOW_CLASSES) byClass[c] = sum(flows.filter((f) => f.cls === c).map((f) => (f.usdc < 0n ? -f.usdc : f.usdc)));
        const totalIn = sum(flows.filter((f) => f.usdc > 0n).map((f) => f.usdc));
        const totalOut = -sum(flows.filter((f) => f.usdc < 0n).map((f) => f.usdc));
        treasury = { row, flows, byClass, totalIn, totalOut, net: totalIn - totalOut };
      }
      return { raise: r, name, displayName, treasury, reading: inputs.readings.get(r.mint) ?? null, code: codeOf(r.mint, inputs.projects, inputs.commits), shipped: shippedOf(r.mint, inputs.shipped), market: inputs.market.find((m) => m.mint === r.mint) ?? null, team: inputs.teams?.get(r.mint) ?? null, problem: row ? null : problemFor(r.metadataSymbol ?? r.mint.slice(0, 8)) ?? problemFor(r.mint.slice(0, 8)) };
    })
    .sort((a, b) => Number((b.raise.raised ?? 0n) - (a.raise.raised ?? 0n)) || a.raise.mint.localeCompare(b.raise.mint));

  return { inputs, decoded, undecoded, real, companies, allFlows: inputs.flows };
}
