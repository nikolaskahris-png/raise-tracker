// One validator per data file. Every field is checked; anything unexpected stops the build.
import { parseCsv, type CsvRow } from './csv.ts';
import { parseMicro, type Micro } from './money.ts';

export class SchemaError extends Error {}

const BASE58 = /^[1-9A-HJ-NP-Za-km-z]{32,44}$/;
const SIGNATURE = /^[1-9A-HJ-NP-Za-km-z]{64,90}$/;
const ISO = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d{3})?Z$/;

function at(file: string, row: CsvRow, col: string, msg: string): SchemaError {
  return new SchemaError(`${file} line ${row.line}, column ${col}: ${msg}`);
}
function req(file: string, row: CsvRow, col: string): string {
  const v = row.get(col);
  if (v === '') throw at(file, row, col, 'is empty');
  return v;
}
function addr(file: string, row: CsvRow, col: string): string {
  const v = req(file, row, col);
  if (!BASE58.test(v)) throw at(file, row, col, `not a base58 address: "${v}"`);
  return v;
}
function optAddr(file: string, row: CsvRow, col: string): string | null {
  return row.get(col) === '' ? null : addr(file, row, col);
}
function money(file: string, row: CsvRow, col: string): Micro {
  try { return parseMicro(req(file, row, col)); } catch (e) { throw at(file, row, col, (e as Error).message); }
}
function tokenAmount(file: string, row: CsvRow, col: string, decimals: number): string {
  const v = req(file, row, col);
  const m = /^\d+(?:\.(\d+))?$/.exec(v);
  if (!m || (m[1]?.length ?? 0) > decimals) throw at(file, row, col, `not a token amount with at most ${decimals} decimals: "${v}"`);
  return v;
}
function optMoney(file: string, row: CsvRow, col: string): Micro | null {
  return row.get(col) === '' ? null : money(file, row, col);
}
function time(file: string, row: CsvRow, col: string): Date {
  const v = req(file, row, col);
  if (!ISO.test(v) || Number.isNaN(Date.parse(v))) throw at(file, row, col, `not an ISO UTC time: "${v}"`);
  return new Date(v);
}
function optTime(file: string, row: CsvRow, col: string): Date | null {
  return row.get(col) === '' ? null : time(file, row, col);
}
function int(file: string, row: CsvRow, col: string): number {
  const v = req(file, row, col);
  if (!/^\d+$/.test(v)) throw at(file, row, col, `not a whole number: "${v}"`);
  return Number(v);
}
function num(file: string, row: CsvRow, col: string): number {
  const v = req(file, row, col);
  if (!/^\d+(\.\d+)?$/.test(v)) throw at(file, row, col, `not a number: "${v}"`);
  return Number(v);
}
function oneOf<T extends string>(file: string, row: CsvRow, col: string, allowed: readonly T[]): T {
  const v = req(file, row, col);
  if (!(allowed as readonly string[]).includes(v)) throw at(file, row, col, `"${v}" is not one of ${allowed.join(', ')}`);
  return v as T;
}
function requireColumns(file: string, header: readonly string[], cols: readonly string[]): void {
  const missing = cols.filter((c) => !header.includes(c));
  if (missing.length) throw new SchemaError(`${file}: missing columns ${missing.join(', ')}`);
}

// ---- raises.csv ---------------------------------------------------------------------------------

export const VERSIONS = ['v041', 'v05', 'v06', 'v07', 'v08'] as const;
export const STATES = ['Initialized', 'Live', 'Closed', 'Complete', 'Refunding'] as const;
export const TRACKS = ['curated', 'permissionless', 'test'] as const;
export type Version = (typeof VERSIONS)[number];
export type LaunchState = (typeof STATES)[number];
export type Track = (typeof TRACKS)[number];

export type UndecodedLaunch = { readonly decoded: false; readonly version: Version; readonly launch: string };
export type Raise = {
  readonly decoded: true;
  readonly version: Version;
  readonly launch: string;
  readonly metadataAccount: string | null; // Metaplex metadata account of the token, null if it has none
  readonly metadataName: string | null; // name the token declares onchain
  readonly metadataSymbol: string | null;
  readonly mint: string;
  readonly state: LaunchState;
  readonly launchAuthority: string;
  readonly track: Track;
  readonly started: Date | null;
  readonly closed: Date | null;
  readonly completed: Date | null;
  readonly durationDays: number;
  readonly minimum: Micro;
  readonly committed: Micro;
  readonly raised: Micro | null;
  readonly oversubscription: string;
  readonly monthlyBudget: Micro;
  readonly budgetWallets: readonly string[];
  readonly tokenDecimals: number; // read from the token's mint
  readonly performanceTokens: string; // exact decimal token amount, using tokenDecimals
  readonly insiderLockMonths: number;
  readonly dao: string | null;
  readonly daoVault: string | null;
  readonly checks: string;
};

const RAISE_COLS = ['version', 'launch', 'decoded', 'metadata_account', 'metadata_name', 'metadata_symbol', 'base_mint', 'state', 'launch_authority', 'track', 'started_utc', 'closed_utc', 'completed_utc', 'duration_days', 'minimum_raise_usd', 'committed_usd', 'raised_usd', 'oversubscription', 'monthly_budget_usd', 'budget_wallets', 'budget_wallet_list', 'token_decimals', 'performance_package_tokens', 'insider_lock_months', 'dao', 'dao_vault', 'team_address', 'bytes', 'checks'] as const;

export function parseRaises(text: string): (Raise | UndecodedLaunch)[] {
  const F = 'raises.csv';
  const { header, rows } = parseCsv(text, F);
  requireColumns(F, header, RAISE_COLS);
  return rows.map((r) => {
    const version = oneOf(F, r, 'version', VERSIONS);
    const launch = addr(F, r, 'launch');
    const decoded = oneOf(F, r, 'decoded', ['yes', 'no', 'error'] as const);
    if (decoded === 'error') throw at(F, r, 'decoded', 'a launch account failed to decode');
    if (decoded === 'no') return { decoded: false, version, launch };
    const wallets = r.get('budget_wallet_list') === '' ? [] : r.get('budget_wallet_list').split(' ');
    wallets.forEach((w) => { if (!BASE58.test(w)) throw at(F, r, 'budget_wallet_list', `bad address ${w}`); });
    if (wallets.length !== int(F, r, 'budget_wallets')) throw at(F, r, 'budget_wallets', 'count does not match the list');
    return {
      decoded: true,
      version,
      launch,
      metadataAccount: optAddr(F, r, 'metadata_account'),
      metadataName: r.get('metadata_name') || null,
      metadataSymbol: r.get('metadata_symbol') || null,
      mint: addr(F, r, 'base_mint'),
      state: oneOf(F, r, 'state', STATES),
      launchAuthority: addr(F, r, 'launch_authority'),
      track: oneOf(F, r, 'track', TRACKS),
      started: optTime(F, r, 'started_utc'),
      closed: optTime(F, r, 'closed_utc'),
      completed: optTime(F, r, 'completed_utc'),
      durationDays: num(F, r, 'duration_days'),
      minimum: money(F, r, 'minimum_raise_usd'),
      committed: money(F, r, 'committed_usd'),
      raised: optMoney(F, r, 'raised_usd'),
      oversubscription: r.get('oversubscription'),
      monthlyBudget: money(F, r, 'monthly_budget_usd'),
      budgetWallets: wallets,
      tokenDecimals: int(F, r, 'token_decimals'),
      performanceTokens: tokenAmount(F, r, 'performance_package_tokens', int(F, r, 'token_decimals')),
      insiderLockMonths: int(F, r, 'insider_lock_months'),
      dao: optAddr(F, r, 'dao'),
      daoVault: optAddr(F, r, 'dao_vault'),
      checks: req(F, r, 'checks'),
    };
  });
}

// ---- treasury.csv -------------------------------------------------------------------------------

export type TreasuryRow = {
  readonly label: string;
  readonly mint: string;
  readonly launch: string;
  readonly dao: string;
  readonly daoVault: string;
  readonly track: Track;
  readonly raised: Micro;
  readonly balanceNow: Micro;
  readonly cols: Readonly<Record<FlowClass, Micro>>;
  readonly periodsStarted: number;
  readonly monthlyBudget: Micro;
  readonly spendingLimitNow: Micro | null;
  readonly limitChanged: 'yes' | 'no' | 'unknown';
  readonly reconciles: boolean;
  readonly usdcAccount: string;
  readonly multisig: string;
  readonly spendingLimitAccount: string | null;
  /** Slot at which the scan read this treasury's balance: at that slot the balance equals the sum of the movements. */
  readonly balanceSlot: number;
  /** The launch transaction, and the USDC it sent to accounts other than this treasury (exact, from its balance changes). */
  readonly launchSignature: string;
  readonly launchOther: Micro;
  readonly launchRecipients: readonly { readonly owner: string; readonly account: string; readonly amount: Micro }[];
  /** Every transaction that set the team-budget limit after launch, oldest first: the monthly amount it set, and
   *  whether MetaDAO's admin key or a passed futarchy proposal approved it. */
  readonly limitChanges: readonly LimitChange[];
};
/** `set`: the transaction set the limit to `amount` per `period`. `removed`: it removed the limit, leaving none. */
export type LimitChange =
  | { readonly time: Date; readonly signature: string; readonly path: 'admin' | 'proposal' | 'other'; readonly action: 'set'; readonly amount: Micro; readonly period: string }
  | { readonly time: Date; readonly signature: string; readonly path: 'admin' | 'proposal' | 'other'; readonly action: 'removed'; readonly amount: null; readonly period: '' };

export const FLOW_CLASSES = ['launch_funding', 'inflow_other', 'team_budget', 'market_approved', 'admin_after_vote', 'admin_vote_passed_after', 'admin_vote_no_finalize', 'admin_no_vote_found', 'admin_against_market', 'liquidation', 'other_out'] as const;
export type FlowClass = (typeof FLOW_CLASSES)[number];
/**
 * Movements approved through MetaDAO's admin path. How each relates in time to a passed proposal on the same DAO:
 * after_vote: a proposal's FinalizeProposal came before the movement · vote_passed_after: it came after the movement ·
 * vote_no_finalize: a Passed proposal whose FinalizeProposal was not found · no_vote_found: no Passed proposal in the window ·
 * against_market: the movement's own proposal did not pass.
 */
export const ADMIN_CLASSES = ['admin_after_vote', 'admin_vote_passed_after', 'admin_vote_no_finalize', 'admin_no_vote_found', 'admin_against_market'] as const satisfies readonly FlowClass[];
export const isAdmin = (c: FlowClass): boolean => (ADMIN_CLASSES as readonly FlowClass[]).includes(c);
const CLASS_COLUMN: Record<FlowClass, string> = {
  launch_funding: 'launch_funding_usd', inflow_other: 'inflow_other_usd', team_budget: 'team_budget_usd',
  market_approved: 'market_approved_usd', admin_after_vote: 'admin_after_vote_usd', admin_vote_passed_after: 'admin_vote_passed_after_usd',
  admin_vote_no_finalize: 'admin_vote_no_finalize_usd', admin_no_vote_found: 'admin_no_vote_found_usd',
  admin_against_market: 'admin_against_market_usd', liquidation: 'liquidation_usd', other_out: 'other_out_usd',
};

export function parseTreasury(text: string): TreasuryRow[] {
  const F = 'treasury.csv';
  const { header, rows } = parseCsv(text, F);
  requireColumns(F, header, ['ticker', 'base_mint', 'launch', 'dao', 'dao_vault', 'track', 'raised_usd', 'balance_now_usd', ...Object.values(CLASS_COLUMN), 'periods_started', 'monthly_budget_usd', 'spending_limit_now_usd', 'limit_changed', 'reconciles', 'treasury_usdc_account', 'squads_multisig', 'spending_limit_account', 'balance_slot', 'launch_signature', 'launch_other_usdc', 'launch_other_recipients', 'spending_limit_changes']);
  return rows.map((r) => {
    const limitChanges = r.get('spending_limit_changes') === '' ? [] : r.get('spending_limit_changes').split(' ').map((x): LimitChange => {
      const parts = x.split('|');
      if (parts.length !== 6) throw at(F, r, 'spending_limit_changes', `expected 6 fields in ${x}`);
      const [t = '', signature = '', path = '', action = '', amount = '', period = ''] = parts;
      const time = new Date(t);
      if (!/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d+)?Z$/.test(t) || Number.isNaN(time.getTime())) throw at(F, r, 'spending_limit_changes', `bad time in ${x}`);
      if (!SIGNATURE.test(signature)) throw at(F, r, 'spending_limit_changes', `bad signature in ${x}`);
      if (path !== 'admin' && path !== 'proposal' && path !== 'other') throw at(F, r, 'spending_limit_changes', `bad path in ${x}`);
      if (action === 'removed') {
        if (amount !== '' || period !== '') throw at(F, r, 'spending_limit_changes', `a removal sets no amount: ${x}`);
        return { time, signature, path, action, amount: null, period: '' };
      }
      if (action !== 'set') throw at(F, r, 'spending_limit_changes', `bad action in ${x}`);
      if (!['OneTime', 'Day', 'Week', 'Month'].includes(period)) throw at(F, r, 'spending_limit_changes', `bad period in ${x}`);
      try { return { time, signature, path, action, amount: parseMicro(amount), period }; } catch (e) { throw at(F, r, 'spending_limit_changes', (e as Error).message); }
    });
    for (let i = 1; i < limitChanges.length; i++) if ((limitChanges[i]?.time.getTime() ?? 0) < (limitChanges[i - 1]?.time.getTime() ?? 0)) throw at(F, r, 'spending_limit_changes', 'not oldest first');
    const cols = {} as Record<FlowClass, Micro>;
    for (const c of FLOW_CLASSES) cols[c] = money(F, r, CLASS_COLUMN[c]);
    return {
      label: req(F, r, 'ticker'),
      mint: addr(F, r, 'base_mint'),
      launch: addr(F, r, 'launch'),
      dao: addr(F, r, 'dao'),
      daoVault: addr(F, r, 'dao_vault'),
      track: oneOf(F, r, 'track', TRACKS),
      raised: money(F, r, 'raised_usd'),
      balanceNow: money(F, r, 'balance_now_usd'),
      cols,
      periodsStarted: int(F, r, 'periods_started'),
      monthlyBudget: money(F, r, 'monthly_budget_usd'),
      spendingLimitNow: optMoney(F, r, 'spending_limit_now_usd'),
      limitChanged: oneOf(F, r, 'limit_changed', ['yes', 'no', 'unknown'] as const),
      reconciles: oneOf(F, r, 'reconciles', ['yes', 'NO'] as const) === 'yes',
      usdcAccount: addr(F, r, 'treasury_usdc_account'),
      multisig: addr(F, r, 'squads_multisig'),
      spendingLimitAccount: optAddr(F, r, 'spending_limit_account'),
      balanceSlot: int(F, r, 'balance_slot'),
      launchSignature: (() => { const s = req(F, r, 'launch_signature'); if (!SIGNATURE.test(s)) throw at(F, r, 'launch_signature', 'not a base58 signature'); return s; })(),
      launchOther: money(F, r, 'launch_other_usdc'),
      launchRecipients: r.get('launch_other_recipients') === '' ? [] : r.get('launch_other_recipients').split(' ').map((x) => {
        const [owner = '', account = '', amount = ''] = x.split(':');
        if (!BASE58.test(owner) || !BASE58.test(account)) throw at(F, r, 'launch_other_recipients', `bad recipient ${x}`);
        try { return { owner, account, amount: parseMicro(amount) }; } catch (e) { throw at(F, r, 'launch_other_recipients', (e as Error).message); }
      }),
      limitChanges,
    };
  });
}

// ---- treasury-flows.csv -------------------------------------------------------------------------

export type Flow = {
  readonly mint: string;
  readonly label: string;
  readonly time: Date;
  readonly usdc: Micro;
  readonly cls: FlowClass;
  readonly decisionNumber: number | null; // linked proposal (market_approved)
  readonly decisionAddress: string | null;
  /** For an admin-key movement: the proposal on the same DAO shown with it, and when it passed (its FinalizeProposal). */
  readonly prior: { readonly number: number; readonly address: string; readonly finalizeSignature: string | null; readonly finalizedAt: Date | null } | null;
  readonly adminKeys: readonly string[];
  /** Who approved the Squads transaction: its own proposal's FinalizeProposal, an admin key, or not found ('' when the movement had no Squads approval). */
  readonly approvalHow: ApprovalHow;
  readonly counterparty: readonly string[];
  readonly signature: string;
  /** Program instructions the transaction ran, as program:Instruction names (from its logs). */
  readonly instructions: readonly string[];
};

const REF = /^#(\d+) ([1-9A-HJ-NP-Za-km-z]{32,44})$/;

export const APPROVAL_HOWS = ['market_approved', 'admin_approved', 'unknown', ''] as const;
export type ApprovalHow = (typeof APPROVAL_HOWS)[number];

export function parseFlows(text: string): Flow[] {
  const F = 'treasury-flows.csv';
  const { header, rows } = parseCsv(text, F);
  requireColumns(F, header, ['ticker', 'base_mint', 'time_utc', 'usdc', 'class', 'approval', 'decision_ref', 'prior_vote_number', 'prior_vote_address', 'prior_vote_finalize_signature', 'prior_vote_finalized_utc', 'counterparty', 'signature', 'instructions']);
  return rows.map((r) => {
    const cls = oneOf(F, r, 'class', FLOW_CLASSES);
    const usdc = money(F, r, 'usdc');
    const incoming = cls === 'launch_funding' || cls === 'inflow_other';
    if (usdc === 0n || (incoming ? usdc < 0n : usdc > 0n)) throw at(F, r, 'usdc', `sign does not match class ${cls}`);
    const sig = req(F, r, 'signature');
    if (!SIGNATURE.test(sig)) throw at(F, r, 'signature', 'not a base58 signature');
    let decisionNumber: number | null = null, decisionAddress: string | null = null;
    if (r.get('decision_ref') !== '') {
      const m = REF.exec(r.get('decision_ref'));
      if (!m) throw at(F, r, 'decision_ref', 'unexpected format');
      decisionNumber = Number(m[1]); decisionAddress = m[2] ?? null;
    }
    let prior: Flow['prior'] = null;
    if (r.get('prior_vote_number') !== '') {
      const finalizeSignature = r.get('prior_vote_finalize_signature') || null;
      if (finalizeSignature !== null && !SIGNATURE.test(finalizeSignature)) throw at(F, r, 'prior_vote_finalize_signature', 'not a base58 signature');
      const finalizedAt = optTime(F, r, 'prior_vote_finalized_utc');
      if ((finalizeSignature === null) !== (finalizedAt === null)) throw at(F, r, 'prior_vote_finalized_utc', 'a finalize time needs its signature, and the reverse');
      prior = { number: int(F, r, 'prior_vote_number'), address: addr(F, r, 'prior_vote_address'), finalizeSignature, finalizedAt };
    }
    if (cls === 'market_approved' && decisionAddress === null) throw at(F, r, 'decision_ref', 'a market-approved movement needs its proposal');
    if ((cls === 'admin_after_vote' || cls === 'admin_vote_passed_after') && !prior?.finalizedAt) throw at(F, r, 'prior_vote_finalized_utc', `a ${cls} movement needs the proposal and when it passed`);
    if (cls === 'admin_vote_no_finalize' && (prior === null || prior.finalizedAt !== null)) throw at(F, r, 'prior_vote_number', 'an admin_vote_no_finalize movement needs a proposal without a finalize');
    if ((cls === 'admin_no_vote_found' || !isAdmin(cls)) && prior !== null) throw at(F, r, 'prior_vote_number', `a ${cls} movement has no prior vote`);
    const approval = r.get('approval');
    const by = /admin_approved by ([1-9A-HJ-NP-Za-km-z ]+?)(?: \(| proposal=)/.exec(approval);
    const how = approval.split(' ')[0] ?? '';
    if (!(APPROVAL_HOWS as readonly string[]).includes(how)) throw at(F, r, 'approval', `unknown approval path ${how}`);
    const approvalHow = how as ApprovalHow;
    const adminKeys = by?.[1] ? by[1].split(' ').filter((k) => BASE58.test(k)) : [];
    const counterparty = r.get('counterparty') === '' ? [] : r.get('counterparty').split(' ');
    counterparty.forEach((c) => { if (!BASE58.test(c)) throw at(F, r, 'counterparty', `bad address ${c}`); });
    return {
      mint: addr(F, r, 'base_mint'), label: req(F, r, 'ticker'), time: time(F, r, 'time_utc'), usdc, cls,
      decisionNumber, decisionAddress, prior, adminKeys, approvalHow, counterparty, signature: sig, instructions: (r.get('instructions') || '').split(' ').filter(Boolean),
    };
  });
}

// ---- reports (markdown written by the scripts) ---------------------------------------------------

export type ScanReport = {
  readonly at: Date;
  /** Slot the scan started at. */
  readonly slot: number;
  /** sha256 of the raises.json and raises.csv the scan wrote. */
  readonly raisesJsonSha: string;
  readonly raisesCsvSha: string;
  readonly failingChecks: number;
  readonly decodeErrors: number;
  readonly tracks: Readonly<Record<Track, { raises: number; complete: number; refunding: number; other: number }>>;
};

/** Reports may be checked out with CRLF (Windows); read them exactly like LF. */
const lf = (s: string): string => s.replace(/\r\n?/g, '\n');

export function parseScanReport(raw: string): ScanReport {
  const md = lf(raw);
  const at = /^# Scan report — (\S+)$/m.exec(md)?.[1];
  const slot = /^Slot at the start of the scan: (\d+)$/m.exec(md)?.[1];
  const jsonSha = /^raises\.json sha256: ([0-9a-f]{64})$/m.exec(md)?.[1];
  const csvSha = /^raises\.csv sha256: ([0-9a-f]{64})$/m.exec(md)?.[1];
  const failing = /^## Rows failing a check: (\d+)$/m.exec(md)?.[1];
  const errors = /^## Decode errors: (\d+)$/m.exec(md)?.[1];
  if (!at || slot === undefined || !jsonSha || !csvSha || failing === undefined || errors === undefined) throw new SchemaError('scan-report.md: unexpected format');
  const tracks = {} as Record<Track, { raises: number; complete: number; refunding: number; other: number }>;
  for (const t of TRACKS) {
    const m = new RegExp(`^- ${t}: (\\d+) raises, (\\d+) complete, (\\d+) refunding, (\\d+) other`, 'm').exec(md);
    if (!m) throw new SchemaError(`scan-report.md: no line for track ${t}`);
    tracks[t] = { raises: Number(m[1]), complete: Number(m[2]), refunding: Number(m[3]), other: Number(m[4]) };
  }
  return { at: new Date(at), slot: Number(slot), raisesJsonSha: jsonSha, raisesCsvSha: csvSha, failingChecks: Number(failing), decodeErrors: Number(errors), tracks };
}

/** `read`: the raises.json the treasury step read (its sha256 and scan slot). */
export type TreasuryReport = { readonly at: Date; readonly problems: readonly string[]; readonly read: { readonly sha256: string; readonly slot: number } };

export function parseTreasuryReport(raw: string): TreasuryReport {
  const md = lf(raw);
  const at = /^# Treasury report — (\S+)$/m.exec(md)?.[1];
  const lines = md.split('\n');
  const head = lines.findIndex((l) => /^## Problems: \d+$/.test(l));
  const read = /^Read raises\.json sha256: ([0-9a-f]{64}), from the scan at slot (\d+)$/m.exec(md);
  if (!at || head < 0 || !read?.[1] || !read[2]) throw new SchemaError('treasury-report.md: unexpected format');
  const count = Number(/\d+/.exec(lines[head] ?? '')?.[0]);
  const problems: string[] = [];
  for (const l of lines.slice(head + 1)) {
    if (!l.startsWith('- ')) break;
    problems.push(l.slice(2));
  }
  if (problems.length !== count) throw new SchemaError('treasury-report.md: problem count does not match the list');
  return { at: new Date(at), problems, read: { sha256: read[1], slot: Number(read[2]) } };
}

// ---- registry/names.json ------------------------------------------------------------------------

/** A project name quoted verbatim from a published article. Dates are YYYY-MM-DD. */
export type PressName = {
  readonly project: string;
  readonly quote: string;
  readonly source: string;
  readonly publisher: string;
  readonly published: string;
  readonly read: string;
};

const DAY = /^\d{4}-\d{2}-\d{2}$/;

/** An article only linked for reading: never quoted, never used for a name or a figure. */
export type Reading = { readonly source: string; readonly publisher: string; readonly published: string; readonly read: string };

export function parseReadings(json: string): ReadonlyMap<string, Reading> {
  const raw = JSON.parse(json) as Record<string, unknown>;
  const out = new Map<string, Reading>();
  for (const [k, v] of Object.entries(raw)) {
    if (k.startsWith('_')) continue;
    const r = (v as Record<string, unknown> | null)?.['reading'] as Record<string, unknown> | undefined;
    if (r === undefined) continue;
    if (!BASE58.test(k)) throw new SchemaError(`names.json: key ${k} is not a mint`);
    const s = (f: string): string => { const x = r[f]; if (typeof x !== 'string' || x.trim() === '') throw new SchemaError(`names.json: ${k} reading needs ${f}`); return x; };
    const e: Reading = { source: s('source'), publisher: s('publisher'), published: s('published'), read: s('read') };
    if (!/^https:\/\//.test(e.source)) throw new SchemaError(`names.json: ${k} reading source must be an https URL`);
    for (const d of ['published', 'read'] as const) if (!DAY.test(e[d]) || Number.isNaN(Date.parse(e[d]))) throw new SchemaError(`names.json: ${k} reading ${d} must be YYYY-MM-DD`);
    out.set(k, e);
  }
  return out;
}

export function parseNames(json: string): ReadonlyMap<string, PressName> {
  const raw = JSON.parse(json) as Record<string, unknown>;
  const out = new Map<string, PressName>();
  for (const [k, v] of Object.entries(raw)) {
    if (k.startsWith('_')) continue;
    if (!BASE58.test(k)) throw new SchemaError(`names.json: key ${k} is not a mint`);
    const o = (v ?? {}) as Record<string, unknown>;
    if ('reading' in o) {
      if (Object.keys(o).length !== 1) throw new SchemaError(`names.json: ${k} is a reading and cannot also quote or name anything`);
      continue;
    }
    const s = (f: string): string => {
      const x = o[f];
      if (typeof x !== 'string' || x.trim() === '') throw new SchemaError(`names.json: ${k} needs ${f}`);
      return x;
    };
    const entry: PressName = { project: s('project'), quote: s('quote'), source: s('source'), publisher: s('publisher'), published: s('published'), read: s('read') };
    if (!/^https:\/\//.test(entry.source)) throw new SchemaError(`names.json: ${k} source must be an https URL`);
    for (const d of ['published', 'read'] as const) if (!DAY.test(entry[d]) || Number.isNaN(Date.parse(entry[d]))) throw new SchemaError(`names.json: ${k} ${d} must be YYYY-MM-DD`);
    if (entry.quote.length > 300) throw new SchemaError(`names.json: ${k} quote is longer than a short excerpt`);
    out.set(k, entry);
  }
  return out;
}

// ---- commits-monthly.csv --------------------------------------------------------------------------

export type CommitRow = {
  readonly ticker: string;
  readonly mint: string;
  readonly repo: string; // owner/name
  readonly month: string; // YYYY-MM
  readonly commits: number;
  /** The newest commit on the default branch since the raise (the same on every row of a repo); null if none. */
  readonly lastCommit: Date | null;
  /** The UTC day the commits were read from GitHub. */
  readonly readAt: Date;
};

export function parseCommits(text: string): readonly CommitRow[] {
  const F = 'commits-monthly.csv';
  const { header, rows } = parseCsv(text, F);
  requireColumns(F, header, ['ticker', 'base_mint', 'repo', 'month', 'commits', 'last_commit', 'read_at']);
  const seen = new Set<string>();
  return rows.map((r) => {
    const repo = req(F, r, 'repo');
    if (!/^[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+$/.test(repo)) throw at(F, r, 'repo', `not owner/name: "${repo}"`);
    const month = req(F, r, 'month');
    if (!/^\d{4}-(0[1-9]|1[0-2])$/.test(month)) throw at(F, r, 'month', `not YYYY-MM: "${month}"`);
    const mint = addr(F, r, 'base_mint');
    if (seen.has(`${mint}|${repo}|${month}`)) throw at(F, r, 'month', `${repo} ${month} appears twice`);
    seen.add(`${mint}|${repo}|${month}`);
    const day = req(F, r, 'read_at');
    if (!DAY.test(day) || Number.isNaN(Date.parse(day))) throw at(F, r, 'read_at', `not YYYY-MM-DD: "${day}"`);
    return { ticker: req(F, r, 'ticker'), mint, repo, month, commits: int(F, r, 'commits'), lastCommit: optTime(F, r, 'last_commit'), readAt: new Date(`${day}T00:00:00Z`) };
  });
}

// ---- registry/projects.json -----------------------------------------------------------------------

export const CODE_STATUSES = ['found', 'not_found', 'private_declared', 'open_declared_not_found'] as const;
export type CodeStatus = (typeof CODE_STATUSES)[number];
export type Project = {
  readonly name: string;
  readonly ticker: string;
  readonly mint: string;
  readonly status: CodeStatus;
  readonly github: readonly string[];
  /** The page where the repo (or the team's declaration) was found; null when nothing was found. */
  readonly sourcePage: string | null;
  readonly sourceKind: 'team-site' | 'filing' | 'github-api' | null;
};

export function parseProjects(json: string): readonly Project[] {
  const raw = JSON.parse(json) as { projects?: unknown };
  if (!Array.isArray(raw.projects)) throw new SchemaError('projects.json: no projects list');
  return raw.projects.map((p: Record<string, unknown>, i: number): Project => {
    const where = `projects.json #${i + 1}`;
    const name = typeof p['name'] === 'string' ? p['name'] : '';
    const status = p['status'] as CodeStatus;
    if (!name) throw new SchemaError(`${where}: no name`);
    if (!(CODE_STATUSES as readonly string[]).includes(status)) throw new SchemaError(`${where} (${name}): unknown status "${String(p['status'])}"`);
    const mint = String(p['base_mint'] ?? '');
    if (!BASE58.test(mint)) throw new SchemaError(`${where} (${name}): base_mint is not a mint`);
    const github = Array.isArray(p['github']) ? (p['github'] as unknown[]).map(String) : [];
    if (status === 'found' && github.length === 0) throw new SchemaError(`${where} (${name}): found without a GitHub owner`);
    if (status !== 'found' && github.length > 0) throw new SchemaError(`${where} (${name}): ${status} but lists a GitHub owner`);
    const src = p['source'] as { kind?: string; page?: string } | null;
    const needsSource = status !== 'not_found';
    if (needsSource && !(src && typeof src.page === 'string' && /^https:\/\//.test(src.page))) throw new SchemaError(`${where} (${name}): ${status} needs a source page`);
    if ((status === 'private_declared' || status === 'open_declared_not_found') && src?.kind !== 'filing') throw new SchemaError(`${where} (${name}): ${status} is a declaration and needs a filing as its source`);
    return { name, ticker: String(p['ticker'] ?? ''), mint, status, github, sourcePage: src?.page ?? null, sourceKind: (src?.kind as Project['sourceKind']) ?? null };
  });
}

// ---- registry/team.json ----------------------------------------------------------------------------

/** Two sources, kept apart (DECISIONS.md 2026-12-07 and 2026-12-12). Nothing in them is checked by this site. */
export const FILING_STATUSES = ['named', 'none_named', 'no_filing_found', 'not_checked'] as const;
export const PAGE_STATUSES = ['named', 'none_named', 'page_not_found'] as const;
export type FilingPerson = { readonly name: string; readonly title: string; readonly table: string };
/** The team's own Blockworks Token Transparency filing, Section 02, read by hand. */
export type Filing = {
  readonly status: (typeof FILING_STATUSES)[number];
  readonly url: string | null;
  readonly version: string | null;
  readonly people: readonly FilingPerson[];
  readonly note: string | null;
  readonly read: Date | null;
};
export type PagePerson = { readonly name: string; readonly role: string | null; readonly links: readonly string[] };
export type TeamSays = { readonly who: string | null; readonly text: string };
/** The team's own company page on metadao.fi (About), read by hand under MetaDAO's permission. */
export type TeamPage = {
  readonly status: (typeof PAGE_STATUSES)[number];
  readonly url: string | null;
  readonly tried: readonly string[];
  readonly read: Date;
  readonly people: readonly PagePerson[];
  readonly says: readonly TeamSays[];
  readonly links: readonly { readonly label: string; readonly url: string }[];
  readonly note: string | null;
};
export type Team = { readonly mint: string; readonly filing: Filing; readonly page: TeamPage | null };

export const METADAO_COMPANY_PAGE = 'https://metadao.fi/companies/';

export function parseTeams(json: string): ReadonlyMap<string, Team> {
  const raw = JSON.parse(json) as { teams?: Record<string, Record<string, unknown>> };
  if (!raw.teams || typeof raw.teams !== 'object') throw new SchemaError('team.json: no teams');
  const out = new Map<string, Team>();
  const str = (v: unknown): string | null => (typeof v === 'string' && v.trim() !== '' ? v : null);
  const day = (where: string, v: unknown): Date => {
    if (typeof v !== 'string' || !DAY.test(v) || Number.isNaN(Date.parse(v))) throw new SchemaError(`${where}: date must be YYYY-MM-DD`);
    return new Date(`${v}T00:00:00Z`);
  };
  const https = (where: string, v: unknown): string => {
    if (typeof v !== 'string' || !/^https:\/\/[^\s"<>]+$/.test(v)) throw new SchemaError(`${where}: not an https link: ${String(v)}`);
    return v;
  };
  for (const [mint, t] of Object.entries(raw.teams)) {
    const where = `team.json ${String(t['ticker'] ?? mint)}`;
    if (!BASE58.test(mint)) throw new SchemaError(`team.json: key ${mint} is not a mint`);
    const status = t['status'] as Filing['status'];
    if (!(FILING_STATUSES as readonly string[]).includes(status)) throw new SchemaError(`${where}: unknown status "${String(t['status'])}"`);
    const people = (Array.isArray(t['people']) ? t['people'] : []) as Record<string, unknown>[];
    const fp = people.map((p): FilingPerson => {
      const name = str(p['name']), title = str(p['title']);
      if (!name || !title) throw new SchemaError(`${where}: a filing person needs a name and a title`);
      return { name, title, table: str(p['table']) ?? '' };
    });
    const hasFiling = status === 'named' || status === 'none_named';
    if (status === 'named' && fp.length === 0) throw new SchemaError(`${where}: named but no people`);
    if (status !== 'named' && fp.length > 0) throw new SchemaError(`${where}: ${status} but lists people`);
    const filing: Filing = {
      status, people: fp, note: str(t['note']),
      url: hasFiling ? https(`${where} filing`, t['filing']) : null,
      version: hasFiling ? str(t['filing_version']) : null,
      read: status === 'not_checked' ? null : day(`${where} read`, t['read']),
    };
    let page: TeamPage | null = null;
    const m = t['metadao'] as Record<string, unknown> | undefined;
    if (m) {
      const w = `${where} metadao`;
      const ps = m['status'] as TeamPage['status'];
      if (!(PAGE_STATUSES as readonly string[]).includes(ps)) throw new SchemaError(`${w}: unknown status "${String(m['status'])}"`);
      const url = ps === 'page_not_found' ? null : https(`${w} page`, m['page']);
      if (url && !url.startsWith(METADAO_COMPANY_PAGE)) throw new SchemaError(`${w}: page is not a metadao.fi company page: ${url}`);
      const tried = (Array.isArray(m['tried']) ? m['tried'] : []).map((u) => https(`${w} tried`, u));
      if (ps === 'page_not_found' && tried.length === 0) throw new SchemaError(`${w}: page_not_found needs the addresses tried`);
      const pp = ((Array.isArray(m['people']) ? m['people'] : []) as Record<string, unknown>[]).map((p): PagePerson => {
        const name = str(p['name']);
        if (!name) throw new SchemaError(`${w}: a person without a name`);
        return { name, role: str(p['role']), links: (Array.isArray(p['links']) ? p['links'] : []).map((u) => https(`${w} ${name}`, u)) };
      });
      if (ps === 'named' && pp.length === 0) throw new SchemaError(`${w}: named but no people`);
      if (ps !== 'named' && pp.length > 0) throw new SchemaError(`${w}: ${ps} but lists people`);
      const names = new Set(pp.map((p) => p.name));
      const says = ((Array.isArray(m['says']) ? m['says'] : []) as Record<string, unknown>[]).map((s): TeamSays => {
        const text = str(s['text']), who = str(s['who']);
        if (!text) throw new SchemaError(`${w}: an empty "says"`);
        if (who !== null && !names.has(who)) throw new SchemaError(`${w}: "says" about ${who}, who is not among the people of the page`);
        return { who, text };
      });
      if (ps === 'page_not_found' && says.length > 0) throw new SchemaError(`${w}: no page, so nothing the team says on it`);
      const links = ((Array.isArray(m['links']) ? m['links'] : []) as Record<string, unknown>[]).map((l) => {
        const label = str(l['label']);
        if (!label) throw new SchemaError(`${w}: a link without a label`);
        return { label, url: https(`${w} ${label}`, l['url']) };
      });
      page = { status: ps, url, tried, read: day(`${w} read`, m['read']), people: pp, says, links, note: str(m['note']) };
    }
    out.set(mint, { mint, filing, page });
  }
  return out;
}

// ---- shipped.csv -----------------------------------------------------------------------------------

export type ShippedRow = {
  readonly ticker: string;
  readonly mint: string;
  readonly repo: string; // owner/name
  readonly releases: number; // published releases since the raise (drafts never, pre-releases apart)
  readonly prereleases: number;
  readonly latestTag: string | null; // the newest published release that is not a pre-release
  readonly latestDate: Date | null;
  readonly latestUrl: string | null;
  /** How many different people committed to this repo's default branch since the raise, bots left out. A number only. */
  readonly contributors: number;
  /** The same for all the project's repos together. */
  readonly contributorsProject: number;
  readonly readAt: Date;
};

export function parseShipped(text: string): readonly ShippedRow[] {
  const F = 'shipped.csv';
  const { header, rows } = parseCsv(text, F);
  requireColumns(F, header, ['ticker', 'base_mint', 'repo', 'releases_since_raise', 'prereleases_since_raise', 'latest_release_tag', 'latest_release_date', 'latest_release_url', 'contributors_since_raise', 'contributors_project_since_raise', 'read_at']);
  const seen = new Set<string>();
  return rows.map((r) => {
    for (const h of header) if (r.get(h).includes('@')) throw at(F, r, h, 'contains an @: this file holds numbers only, never an email or a username');
    const repo = req(F, r, 'repo');
    if (!/^[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+$/.test(repo)) throw at(F, r, 'repo', `not owner/name: "${repo}"`);
    const mint = addr(F, r, 'base_mint');
    if (seen.has(`${mint}|${repo}`)) throw at(F, r, 'repo', `${repo} appears twice`);
    seen.add(`${mint}|${repo}`);
    const tag = r.get('latest_release_tag'), day = r.get('latest_release_date'), href = r.get('latest_release_url');
    if ((tag === '') !== (day === '') || (tag === '') !== (href === '')) throw at(F, r, 'latest_release_tag', 'tag, date and url are all given or all empty');
    if (tag !== '' && (!DAY.test(day) || Number.isNaN(Date.parse(day)))) throw at(F, r, 'latest_release_date', `not YYYY-MM-DD: "${day}"`);
    if (tag !== '' && !href.startsWith(`https://github.com/${repo}/releases/`)) throw at(F, r, 'latest_release_url', `not a release page of ${repo}: "${href}"`);
    const readDay = req(F, r, 'read_at');
    if (!DAY.test(readDay) || Number.isNaN(Date.parse(readDay))) throw at(F, r, 'read_at', `not YYYY-MM-DD: "${readDay}"`);
    return {
      ticker: req(F, r, 'ticker'), mint, repo, releases: int(F, r, 'releases_since_raise'), prereleases: int(F, r, 'prereleases_since_raise'),
      latestTag: tag === '' ? null : tag, latestDate: tag === '' ? null : new Date(`${day}T00:00:00Z`), latestUrl: tag === '' ? null : href,
      contributors: int(F, r, 'contributors_since_raise'), contributorsProject: int(F, r, 'contributors_project_since_raise'), readAt: new Date(`${readDay}T00:00:00Z`),
    };
  });
}

// ---- market.csv ------------------------------------------------------------------------------------

/**
 * A company's token price and pool liquidity as read from its DAO account at one scan (scripts/market.mjs).
 * `price` and `liquidity` are exact decimal strings, null when the chain shows none (the row's `note` says why).
 */
export type MarketRow = {
  readonly ticker: string;
  readonly mint: string;
  readonly price: string | null; // USDC per token, 12 decimals
  readonly poolUsdc: Micro | null; // the USDC in the pool, 1x: the spot pool's USDC reserve plus the pass pool's while a proposal is live
  readonly poolState: 'spot' | 'futarchy' | ''; // futarchy = a proposal is live; '' = the account was not decoded
  readonly scannedAt: Date;
  readonly dao: string;
  readonly slot: number;
  readonly note: string;
};

export function parseMarket(text: string): readonly MarketRow[] {
  const F = 'market.csv';
  const { header, rows } = parseCsv(text, F);
  requireColumns(F, header, ['ticker', 'mint', 'price_usdc', 'pool_usdc', 'scanned_at', 'dao', 'slot', 'pool_state', 'note']);
  const seen = new Set<string>();
  return rows.map((r) => {
    const mint = addr(F, r, 'mint');
    if (seen.has(mint)) throw at(F, r, 'mint', `${mint} appears twice`);
    seen.add(mint);
    const price = r.get('price_usdc'), liq = r.get('pool_usdc'), poolState = r.get('pool_state');
    if (poolState !== '' && poolState !== 'spot' && poolState !== 'futarchy') throw at(F, r, 'pool_state', `unknown pool state "${poolState}"`);
    if ((price === '') !== (liq === '')) throw at(F, r, 'price_usdc', 'price and liquidity are both given or both empty');
    if (price !== '' && !/^\d+\.\d{12}$/.test(price)) throw at(F, r, 'price_usdc', `not a decimal with 12 places: "${price}"`);
    if (price !== '' && /^0\.0{12}$/.test(price)) throw at(F, r, 'price_usdc', 'a price of zero is written as empty');
    if (price === '' && r.get('note') === '') throw at(F, r, 'note', 'no price and no reason');
    return {
      ticker: req(F, r, 'ticker'), mint, price: price === '' ? null : price, poolUsdc: liq === '' ? null : money(F, r, 'pool_usdc'), poolState,
      scannedAt: time(F, r, 'scanned_at'), dao: addr(F, r, 'dao'), slot: int(F, r, 'slot'), note: r.get('note'),
    };
  });
}
