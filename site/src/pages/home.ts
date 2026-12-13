// The home page: one sentence of what the site holds, then the companies table (desktop) or one line per company (phone).
// Every number on it goes through fig(), with its source in the link and the exact amount in the link's title.
import { date, esc, fig, label } from '../fig.ts';
import { fmtCompact, fmtInt, fmtUsd, pctWhole, sum, type Micro } from '../money.ts';
import { page, url, type Ctx } from '../layout.ts';
import { displayName } from './company.ts';
import { type Company, type Site } from '../model.ts';
import { codeBars, codeText } from './code.ts';
import { C } from '../constants.ts';
import { ADMIN_CLASSES, isAdmin } from '../schema.ts';
import { TREASURY_MOVED } from '../invariants.ts';
import { noTeamDisclosed } from './team.ts';
import { EMPTY_RESEARCH } from '../research.ts';

const usd2 = (v: Micro) => fmtUsd(v, { decimals: 2 });

export type Tag = { readonly kind: 'admin' | 'removed' | 'changed' | 'launch' | 'unclassified'; readonly html: string };

/** The On record lines that hold for this company: facts only, in a fixed order. If nothing holds, none. */
export function tagsOf(ctx: Ctx, c: Company): Tag[] {
  const t = c.treasury;
  if (!t) return [];
  const page = (anchor: string) => url(ctx, `company/${c.raise.mint}/#${anchor}`);
  const out: Tag[] = [];
  const admin = t.flows.filter((f) => isAdmin(f.cls));
  if (admin.length > 0) {
    const total = sum(ADMIN_CLASSES.map((k) => t.byClass[k]));
    out.push({ kind: 'admin', html: `<a href="${page('decisions')}">Admin-key transfer${admin.length > 1 ? 's' : ''}</a> ${fig(fmtCompact(total), { kind: 'sum', what: `${c.displayName}: movements approved with MetaDAO's admin key`, rows: { flows: admin } }, { exact: usd2(total) })}` });
  }
  const changes = t.row.limitChanges;
  if (changes.some((x) => x.action === 'removed')) out.push({ kind: 'removed', html: `<a href="${page('limit-changes')}">Spending limit removed</a>` });
  else if (changes.length > 0 || t.row.limitChanged === 'yes') out.push({ kind: 'changed', html: `<a href="${page('limit-changes')}">Spending limit changed</a>` });
  const unlabeled = sum(t.row.launchRecipients.filter((x) => x.owner !== c.raise.dao).map((x) => x.amount));
  if (unlabeled > 0n) out.push({ kind: 'launch', html: `${fig(fmtCompact(unlabeled), { kind: 'tx', signature: t.row.launchSignature }, { exact: usd2(unlabeled) })} <a href="${page('launch')}">at launch</a> to accounts not yet labeled` });
  if (t.byClass.other_out > 0n) {
    out.push({ kind: 'unclassified', html: `<a href="${page('decisions')}">Unclassified movement</a> ${fig(fmtCompact(t.byClass.other_out), { kind: 'sum', what: `${c.displayName}: movements not classified yet`, rows: { flows: t.flows.filter((f) => f.cls === 'other_out') } }, { exact: usd2(t.byClass.other_out) })}` });
  }
  return out;
}

/**
 * How long the balance lasts at the monthly limit, in words: "treasury empty", "no limit", "under 1 month", "≈ N months",
 * "over 5 years" (more than the cap in constants.json), "limit too low to estimate runway" (limit under 1% of the balance). The phrase with a number in it is the figure: its formula is on the Methodology page.
 */
export function runway(ctx: Ctx, t: NonNullable<Company['treasury']>): string {
  const removed = t.row.limitChanges.some((x) => x.action === 'removed');
  const now = t.row.spendingLimitNow;
  if (t.net <= 0n) return 'treasury empty';
  if (removed || now === null || now <= 0n) return 'no limit';
  // A limit under runway_min_limit_pct of the balance says nothing about how long the money lasts: the team can ask the market
  // for more, or the limit is a token amount. No length of time is claimed.
  if (now * 100n < t.net * BigInt(C.runway_min_limit_pct)) return fig('limit too low to estimate runway', { kind: 'formula', href: url(ctx, 'methodology/#runway'), formula: 'monthly team limit is under the set share of the treasury balance' });
  const months = t.net / now; // whole months, rounded down
  const text = months < 1n ? 'under 1 month' : months > BigInt(C.runway_cap_months) ? 'over 5 years' : `≈ ${months} month${months === 1n ? '' : 's'}`;
  return fig(text, { kind: 'formula', href: url(ctx, 'methodology/#budget'), formula: 'treasury balance / monthly team limit, rounded down' });
}

function leftCell(ctx: Ctx, c: Company): { top: string; sub: string; bar: string; sort: string } {
  const r = c.raise, t = c.treasury;
  if (!t) {
    // A DAO whose USDC account changed owner (a liquidated DAO) says so; any other unread treasury says "not read". Never "… left".
    const m = c.problem ? TREASURY_MOVED.exec(c.problem) : null;
    return { top: `<span class="muted">${m && m[2] ? 'account changed owner' : 'not read'}</span>`, sub: '', bar: '', sort: '-1' };
  }
  const top = fig(fmtCompact(t.net), { kind: 'account', address: t.row.usdcAccount }, { exact: usd2(t.net) });
  const more = r.raised !== null && t.net > r.raised;
  const sub = r.raised === null || r.raised <= 0n ? '' : more ? 'more than raised' : fig(pctWhole(t.net, r.raised), { kind: 'formula', href: url(ctx, 'methodology/#categories'), formula: 'treasury balance / amount raised' });
  const width = r.raised === null || r.raised <= 0n ? 0 : more ? 100 : Number((t.net * 100n) / r.raised);
  return { top, sub, bar: `<div class="lbar"><i style="width:${width}%"></i></div>`, sort: t.net.toString() };
}

function limitCell(ctx: Ctx, t: NonNullable<Company['treasury']>): { html: string; sort: string } {
  const removed = t.row.limitChanges.some((x) => x.action === 'removed');
  const now = t.row.spendingLimitNow;
  const main = !removed && now !== null && t.row.spendingLimitAccount
    ? `${fig(fmtCompact(now), { kind: 'account', address: t.row.spendingLimitAccount }, { exact: usd2(now) })}<span class="muted"> / month</span>` : '—';
  return { html: `<div>${main}</div><div class="sub">${runway(ctx, t)}</div>`, sort: !removed && now !== null ? now.toString() : '-1' };
}

/**
 * What the reader can filter the table by. Every value is a field the site already shows (the Public code column, the Team
 * section, the price line and Asked -> Done of the company page); none is a label of ours, and nothing ranks the companies.
 * `price` and `passed` are "unknown" when the file they come from (market.csv, facts.json) is not there: never "no".
 */
export type Facets = {
  readonly code: 'active' | 'quiet' | 'declared' | 'none' | 'unchecked';
  readonly team: 'named' | 'none';
  readonly price: 'yes' | 'no' | 'unknown';
  readonly passed: number | null;
};

export function facetsOf(site: Site, c: Company): Facets {
  const k = c.code.kind;
  const code = k === 'private' || k === 'open_declared' ? 'declared' : k;
  const research = site.inputs.research;
  const known = research !== undefined && research !== EMPTY_RESEARCH;
  const passed = known && c.name.kind === 'onchain' ? research.proposals.filter((p) => p.ticker === (c.name.kind === 'onchain' ? c.name.symbol : '') && p.state === 'Passed').length : null;
  const price = site.inputs.market.length === 0 ? 'unknown' : c.market?.price ? 'yes' : 'no';
  return { code, team: noTeamDisclosed(c.team) ? 'none' : 'named', price, passed };
}

/** The share of what the launch limit allowed that the team drew: the two figures of the company page's Team budget, divided. */
export function budgetShare(c: Company): { readonly drawn: Micro; readonly allowed: Micro } | null {
  const t = c.treasury, start = c.raise.completed ?? c.raise.closed;
  if (!t || !start) return null;
  const allowed = c.raise.monthlyBudget * BigInt(t.row.periodsStarted);
  return allowed > 0n ? { drawn: t.byClass.team_budget, allowed } : null;
}

function drawnCell(ctx: Ctx, c: Company): { html: string; sort: string } {
  const b = budgetShare(c);
  if (!b) return { html: '<div>—</div>', sort: '-1' };
  const f = fig(pctWhole(b.drawn, b.allowed), { kind: 'formula', href: url(ctx, 'methodology/#budget'), formula: 'team budget draws / (spending-limit periods started × monthly limit at launch)' }, { exact: `${usd2(b.drawn)} drawn of ${usd2(b.allowed)} allowed at the launch limit` });
  return { html: `<div>${f}</div><div class="sub">of what the launch limit allowed</div>`, sort: ((b.drawn * 1_000_000n) / b.allowed).toString() };
}

function passedCell(ctx: Ctx, site: Site, c: Company, n: number | null): { html: string; sort: string } {
  if (n === null) return { html: '<div>—</div>', sort: '-1' };
  const sym = c.name.kind === 'onchain' ? c.name.symbol : '';
  const any = (site.inputs.research ?? EMPTY_RESEARCH).proposals.some((p) => p.ticker === sym);
  const href = url(ctx, `company/${c.raise.mint}/${any ? '#asked-done' : ''}`);
  return { html: `<div>${fig(fmtInt(n), { kind: 'formula', href, formula: 'proposals of this company\'s DAO marked Passed on the chain' })}</div>`, sort: String(n) };
}

/** The attributes the filters read, on a table row and on the phone's line alike. */
function facetAttrs(f: Facets): string {
  return ` data-code="${f.code}" data-team="${f.team}" data-price="${f.price}" data-passed="${f.passed === null ? 'unknown' : f.passed > 0 ? 'some' : 'none'}"`;
}

const trackOf = (c: Company): string => (c.raise.track === 'permissionless' ? 'permissionless' : 'curated');

function nameBits(c: Company): { tag: string; sub: string; when: string } {
  const r = c.raise;
  const tag = c.name.kind === 'none' ? ' <span class="badge">Name pending</span>' : c.name.press ? ` <span class="badge">Name from ${esc(c.name.press.publisher)}</span>` : '';
  const sub = c.name.kind === 'onchain' ? c.name.symbol : `${r.mint.slice(0, 8)}…`;
  const w = r.completed ?? r.closed ?? r.started;
  return { tag, sub, when: w ? date(w, 'month') : '' };
}

function companyRow(ctx: Ctx, site: Site, c: Company): string {
  const r = c.raise, t = c.treasury;
  const facets = facetsOf(site, c);
  const drawn = drawnCell(ctx, c), passed = passedCell(ctx, site, c, facets.passed);
  const href = url(ctx, `company/${r.mint}/`);
  const { tag, sub, when } = nameBits(c);
  const left = leftCell(ctx, c);
  const lim = t ? limitCell(ctx, t) : { html: '<div>—</div>', sort: '-1' };
  const code = codeText(c);
  const tags = tagsOf(ctx, c);
  const codeSort = c.code.kind === 'active' || c.code.kind === 'quiet' ? String(c.code.lastCommit?.getTime() ?? 0) : '-1';
  const raised = r.raised === null ? '—' : fig(fmtCompact(r.raised), { kind: 'account', address: r.launch }, { exact: usd2(r.raised) });
  return `<tr data-track="${trackOf(c)}" data-search="${esc(`${c.displayName} ${sub}`.toLowerCase())}"${facetAttrs(facets)}>
<td class="co" data-v="${esc(c.displayName.toLowerCase())}"><a href="${href}" class="coname">${displayName(c)}</a>${tag}<div class="sub"><span class="mono">${label(sub, `Ticker or token mint ${r.mint}`)}</span>${when ? ` · raised ${when}` : ''}</div></td>
<td class="r num" data-v="${(r.raised ?? 0n).toString()}"><div class="v">${raised}</div></td>
<td class="num" data-v="${left.sort}"><div>${left.top} <span class="muted" style="font-size:12px">${left.sub}</span></div>${left.bar}</td>
<td class="num" data-v="${lim.sort}">${lim.html}</td>
<td class="r num drawn" data-v="${drawn.sort}">${drawn.html}</td>
<td class="r num passed" data-v="${passed.sort}">${passed.html}</td>
<td data-v="${codeSort}"><div class="code-v${code.dim ? ' dim' : ''}">${code.html}</div>${codeBars(c)}</td>
<td class="rec">${tags.map((x) => `<div>${x.html}</div>`).join('')}</td>
</tr>`;
}

/** A column header that sorts. `num`: its cells' data-v are numbers (the script reads data-num, not the column's place). */
const sortBtn = (text: string, num: boolean, right = num) => `<th scope="col" class="${right ? 'r ' : ''}sortable" aria-sort="none"${num ? ' data-num' : ''}><button type="button" class="sortbtn">${text}</button></th>`;

function table(ctx: Ctx, site: Site, cs: readonly Company[]): string {
  return `<div class="tblbox cotbl-d"><table class="tbl cotbl" id="cotbl"><thead><tr>${sortBtn('Company', false)}${sortBtn('Raised', true)}${sortBtn('Left in treasury', true, false)}${sortBtn('Team can spend', true, false)}${sortBtn('Budget drawn', true)}${sortBtn('Passed proposals', true)}${sortBtn('Public code', true, false)}<th scope="col">On record</th></tr></thead><tbody>${cs.map((c) => companyRow(ctx, site, c)).join('')}</tbody></table></div>`;
}

/** The phone's version: one line per company, opening below on tap with <details>, no JavaScript. */
function list(ctx: Ctx, site: Site, cs: readonly Company[]): string {
  return `<div class="colist" id="colist">${cs.map((c) => {
    const r = c.raise, t = c.treasury;
    const facets = facetsOf(site, c);
    const { tag, sub, when } = nameBits(c);
    const left = leftCell(ctx, c);
    const code = codeText(c);
    const tags = tagsOf(ctx, c);
    const raised = r.raised === null ? '—' : fig(fmtCompact(r.raised), { kind: 'account', address: r.launch }, { exact: usd2(r.raised) });
    const lim = t ? limitCell(ctx, t).html : '<div>—</div>';
    return `<details data-track="${trackOf(c)}" data-search="${esc(`${c.displayName} ${sub}`.toLowerCase())}"${facetAttrs(facets)}>
<summary><div class="l"><div class="nm">${displayName(c)}${tag}</div><div class="st">${code.html.replace(/ · <a [^>]*>filing<\/a>/, '')}</div></div><div class="rt"><div class="a">${raised}</div><div class="b">${t ? `${left.top} left` : left.top}</div></div></summary>
<div class="more">${left.bar}
<dl><div><dt>Raised</dt><dd>${raised}<div class="sub"><span class="mono">${label(sub, `Ticker or token mint ${r.mint}`)}</span>${when ? ` · raised ${when}` : ''}</div></dd></div><div><dt>Left in treasury</dt><dd>${left.top} <span class="muted">${left.sub}</span></dd></div>
<div><dt>Team can spend</dt><dd>${lim}</dd></div><div><dt>Public code</dt><dd>${code.html}${codeBars(c)}</dd></div>
<div><dt>Budget drawn</dt><dd>${drawnCell(ctx, c).html}</dd></div><div><dt>Passed proposals</dt><dd>${passedCell(ctx, site, c, facets.passed).html}</dd></div></dl>
${tags.length ? `<div class="recs"><div class="eyebrow" style="margin-bottom:4px">On record</div>${tags.map((x) => `<div>${x.html}</div>`).join('')}</div>` : ''}
<a class="open" href="${url(ctx, `company/${r.mint}/`)}">Open ${label(c.displayName, 'Company name')}’s page →</a></div>
</details>`;
  }).join('')}</div>`;
}

/**
 * Search, filters and column sorting. Without JavaScript the table is all there, sorted by Raised, with every column visible and
 * the launch-authority tabs working (CSS only); the search box and the filters stay hidden, because they need the script.
 * A filter keeps a row only when the row's own data-* value equals the one chosen; "Any" keeps every row.
 */
const TABLE_JS = `<script>(function(){var tb=document.getElementById('cotbl');if(!tb)return;var body=tb.tBodies[0];var q=document.getElementById('q');var s=document.getElementById('qbox');var fb=document.getElementById('fbar');var none=document.getElementById('fnone');
function sortBy(i,dir,num){var rows=[].slice.call(body.rows);rows.sort(function(a,b){var x=a.cells[i].getAttribute('data-v'),y=b.cells[i].getAttribute('data-v');var c=num?(Number(x)-Number(y)):x.localeCompare(y);return dir*(c||a.cells[0].getAttribute('data-v').localeCompare(b.cells[0].getAttribute('data-v')));});rows.forEach(function(r){body.appendChild(r);});}
[].forEach.call(tb.querySelectorAll('.sortbtn'),function(b,i){b.addEventListener('click',function(){var th=b.parentNode;var d=th.getAttribute('aria-sort')==='descending'?1:-1;if(th.getAttribute('aria-sort')==='none'&&i===0)d=1;[].forEach.call(tb.querySelectorAll('th'),function(h){h.setAttribute('aria-sort','none');});th.setAttribute('aria-sort',d===1?'ascending':'descending');sortBy(i,d,th.hasAttribute('data-num'));});});
var sel=fb?[].slice.call(fb.querySelectorAll('select[data-f]')):[];
function apply(){var v=q?q.value.trim().toLowerCase():'';var t=document.querySelector('input[name=trk]:checked');var tk=t&&t.id==='t-perm'?'permissionless':t&&t.id==='t-not'?'curated':'';var shown=0;
[].forEach.call(document.querySelectorAll('[data-search]'),function(r){var ok=v===''||r.getAttribute('data-search').indexOf(v)>=0;sel.forEach(function(x){if(x.value!==''&&r.getAttribute('data-'+x.getAttribute('data-f'))!==x.value)ok=false;});r.classList.toggle('nomatch',!ok);if(ok&&r.tagName==='TR'&&(tk===''||r.getAttribute('data-track')===tk))shown++;});
if(none)none.hidden=shown>0;}
if(q){s.hidden=false;q.hidden=false;q.addEventListener('input',apply);}
if(fb){fb.hidden=false;sel.forEach(function(x){x.addEventListener('change',apply);});}
[].forEach.call(document.querySelectorAll('input[name=trk]'),function(x){x.addEventListener('change',apply);});
})();</script>`;

/** The filter controls: one choice per field, with the words the site already uses for each value. Hidden until the script runs. */
export const FILTERS: readonly { readonly key: string; readonly label: string; readonly options: readonly (readonly [string, string])[] }[] = [
  { key: 'code', label: 'Public code', options: [['active', 'Active'], ['quiet', 'Repo found, no recent public commits'], ['declared', 'Private or open source, as the team states'], ['none', 'No public repo found'], ['unchecked', 'Not checked yet']] },
  { key: 'team', label: 'Team', options: [['named', 'A source names people'], ['none', 'No public team disclosed']] },
  { key: 'price', label: 'Pool price', options: [['yes', 'Price at the scan'], ['no', 'No price at the scan']] },
  { key: 'passed', label: 'Passed proposals', options: [['some', 'At least one'], ['none', 'None']] },
];

function filterBar(ctx: Ctx): string {
  const one = (f: (typeof FILTERS)[number]) => `<label class="fsel">${esc(f.label)} <select data-f="${f.key}"><option value="">Any</option>${f.options.map(([v, t]) => `<option value="${v}">${esc(t)}</option>`).join('')}</select></label>`;
  return `<div class="fbar" id="fbar" role="group" aria-label="Filter the companies" hidden>${FILTERS.map(one).join('')}<a class="fhow" href="${url(ctx, 'methodology/#table')}">What each filter reads →</a></div>
<p class="fnone" id="fnone" hidden>No company matches these filters.</p>`;
}

/** The repository's Releases page, where data-YYYY-MM-DD releases carry the data files (.github/workflows/release.yml). */
export const releasesUrl = (ctx: Ctx): string => `https://github.com/${ctx.repo}/releases`;
/** The data licence's name holds digits, so it is shown as a link to the licence file it is read from. */
export const licenceLink = (ctx: Ctx): string => fig('CC BY 4.0', { kind: 'declared', href: `https://github.com/${ctx.repo}/blob/main/data/LICENSE`, by: 'this project, in data/LICENSE' });

export function homePage(ctx: Ctx, site: Site): string {
  const meth = (a: string) => url(ctx, `methodology/#${a}`);
  const cs = site.companies;
  const read = cs.filter((c) => c.treasury);
  const notRead = cs.filter((c) => !c.treasury);
  const raised = sum(cs.map((c) => c.raise.raised ?? 0n));
  const left = sum(read.map((c) => c.treasury?.net ?? 0n));
  const count = fig(fmtInt(cs.length), { kind: 'sum', what: 'completed raises with a DAO', rows: { companies: cs } });
  const totalRaised = fig(fmtCompact(raised), { kind: 'sum', what: 'completed raises with a DAO', rows: { raises: cs.map((c) => c.raise) } }, { exact: usd2(raised) });
  const totalLeft = fig(fmtCompact(left), { kind: 'sum', what: 'treasuries read', rows: { companies: read } }, { exact: usd2(left) });
  const readFig = fig(fmtInt(read.length), { kind: 'sum', what: 'treasuries read', rows: { companies: read } });
  const where = notRead.length === 0 ? 'their treasuries' : `the ${readFig} treasuries we could read`;
  const unread = notRead.length === 0 ? '' : ` ${fig(fmtInt(notRead.length), { kind: 'sum', what: 'treasuries not read', rows: { companies: notRead } })} could not be read in the latest scan.`;
  const filters = `<div class="filters"><div class="tabbar" role="group" aria-label="Launch authority"><label for="t-all">All ${count}</label><label for="t-perm">Permissionless</label><label for="t-not">Not permissionless</label></div>
<label class="srch" id="qbox" hidden>Find <input id="q" type="search" placeholder="Name or ticker" autocomplete="off" hidden></label></div>
${filterBar(ctx)}`;
  const body = `
<section class="wrap"><div class="hero">
<h1>What teams raised on MetaDAO, what they have left, and what their public code shows</h1>
<p>${count} raises through MetaDAO's launchpad. Together they raised ${totalRaised}; ${totalLeft} is still in ${where}.${unread}</p>
</div></section>
<section id="companies" class="wrap tabs" style="padding-bottom:8px">
<input type="radio" name="trk" id="t-all" checked><input type="radio" name="trk" id="t-perm"><input type="radio" name="trk" id="t-not">
<div class="tabhead">${filters}</div>
<h2 class="sr">Companies</h2>
<div class="panels">${table(ctx, site, cs)}${list(ctx, site, cs)}</div>
<div class="notes2">
<p><b>Public code.</b> “No public repo found” does not mean no work: some teams keep their code private. Bars show public commits per month since the raise. <a href="${meth('public-code')}">How it is counted →</a></p>
<p><b>Download the data.</b> The data files behind this site, with a description of every column (SCHEMA.md) and the licence (${licenceLink(ctx)}), are published as dated releases on GitHub: <a href="${releasesUrl(ctx)}" rel="noopener">Download the data →</a></p>
<p><b>Not in this table:</b> MetaDAO, Omnipair, Sanctum and Flash.Trade. They have a MetaDAO DAO but no launchpad raise we can read. <a href="${meth('not-in-table')}">How we check →</a></p>
</div>
${TABLE_JS}
</section>`;
  return page(ctx, { title: 'raise-tracker: what teams raised on MetaDAO, what they have left, and what their public code shows', description: 'What teams raised on MetaDAO, what they have left in their treasuries and what their public code shows. Every figure links to its source.', active: 'companies', body });
}
