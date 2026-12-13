import { methodologyAi } from '../research.ts';
import { readFileSync } from 'node:fs';
import { addrUrl, chip, date, esc, fig } from '../fig.ts';
import { fmtInt } from '../money.ts';
import { startedSentence } from '../tracks.ts';
import { allFormulas } from '../lists.ts';
import type { ListRows } from '../lists.ts';
import { page, url, type Ctx } from '../layout.ts';
import type { Site } from '../model.ts';
import { checksSection } from './checks.ts';
import { licenceLink, releasesUrl } from './home.ts';
import { fmtInt as fmtIntM } from '../money.ts';

export { PERMISSIONLESS_AUTHORITY } from '../constants.ts';
import { PERMISSIONLESS_AUTHORITY, constant } from '../constants.ts';

/** A launchpad version, shown as a chip that opens its program account. `code` is the data's form (v06, v041). */
export function programChip(code: string): string {
  const p = PROGRAMS.find((x) => x.code === code);
  return p ? chip(p.id, 'address', p.v) : esc(code);
}
export const PROGRAMS: readonly { code: string; v: string; id: string; decoded: boolean }[] = [
  { code: 'v08', v: 'v0.8', id: 'moonDJUoHteKkGATejA5bdJVwJ6V6Dg74gyqyJTx73n', decoded: true },
  { code: 'v07', v: 'v0.7', id: 'moontUzsdepotRGe5xsfip7vLPTJnVuafqdUWexVnPM', decoded: true },
  { code: 'v06', v: 'v0.6', id: 'MooNyh4CBUYEKyXVnjGYQ8mEiJDpGvJMdvrZx1iGeHV', decoded: true },
  { code: 'v05', v: 'v0.5', id: 'mooNhciQJi1LqHDmse2JPic2NqG2PXCanbE3ZYzP3qA', decoded: false },
  { code: 'v041', v: 'v0.4.1', id: 'AfJJJ5UqxhBKoE3grkKAZZsoXDE9kncbMKvqSHGsCNrE', decoded: false },
];
// The launch account layouts, pinned to a commit: field names and lines only (scripts/layouts/launch.json), shared with
// the decoder's test so the page and the code cannot drift apart.
type LayoutField = { name: string; line: number };
type Layouts = { commit: string; versions: Record<string, { path: string; struct_line: number; fields: LayoutField[] }> };
export const LAYOUTS: Layouts = JSON.parse(readFileSync(new URL('../../../scripts/layouts/launch.json', import.meta.url), 'utf8')) as Layouts;
const layoutUrl = (v: string, line: number): string => { const l = LAYOUTS.versions[v]; return l ? `https://github.com/metaDAOproject/programs/blob/${LAYOUTS.commit}/${l.path}#L${line}` : ''; };
const fieldLink = (v: string, field: string): string => {
  const l = LAYOUTS.versions[v]; const f = l?.fields.find((x) => x.name === field);
  if (!l || !f) throw new Error(`no field ${field} in ${v}`);
  return `<a class="chip" href="${layoutUrl(v, f.line)}" rel="noopener">${l.path.split('/').slice(-1)[0]}#L${f.line}</a>`;
};
const SRC = `https://github.com/metaDAOproject/programs/tree/${LAYOUTS.commit}/programs`;
// Every claim about MetaDAO's or Squads' code links the exact line at a fixed commit.
export const MD_COMMIT = '74aec758b5c8b5363b94ecce0a45bcd426c9746e';
export const SQUADS_COMMIT = '3a39735d0c56249bf2ce4b16b3229d7be87ad55f';
const ADMIN_ENQUEUE = '6awyHMshBGVjJ3ozdSJdyyDE1CTAXUwrpNMaRGMsb4sf';
const ADMIN_EXECUTE = 'CWGawadYU8CzRVBecnJymNw97H7E3ndDinV5sMzesgY2';
export const codeUrl = (file: string, line: number): string => `https://github.com/metaDAOproject/programs/blob/${MD_COMMIT}/programs/futarchy/src/instructions/${file}#L${line}`;
const code = (file: string, line: number): string => `<a class="chip" href="${codeUrl(file, line)}" rel="noopener">${file}#L${line}</a>`;
const squadsIx = (file: string, line: number): string => `<a class="chip" href="https://github.com/Squads-Protocol/v4/blob/${SQUADS_COMMIT}/programs/squads_multisig_program/src/instructions/${file}#L${line}" rel="noopener">squads ${file}#L${line}</a>`;
const squadsCode = (line: number): string => `<a class="chip" href="https://github.com/Squads-Protocol/v4/blob/${SQUADS_COMMIT}/programs/squads_multisig_program/src/state/spending_limit.rs#L${line}" rel="noopener">squads spending_limit.rs#L${line}</a>`;

/** What this build was made from: the scan's slot and the data commit. They are here, not at the top of every page. */
function buildSection(ctx: Ctx): string {
  const commit = ctx.commit ? ` The data commit is <a class="chip" href="https://github.com/${ctx.repo}/tree/${ctx.commit}/data" rel="noopener">${esc(ctx.commit.slice(0, 7))}</a>.` : '';
  return `<section id="build" class="wrap" style="padding-top:28px">
<div class="eyebrow" style="margin-bottom:8px">This build</div>
<p class="soft" style="max-width:760px">Every page shows the data of the scan of ${date(ctx.scanAt, 'minute')}, which started at slot ${fig(fmtIntM(ctx.scanSlot), { kind: 'block', slot: ctx.scanSlot })}.${commit} If a check fails, nothing is published and the previous version stays up.</p>
</section>`;
}

export function methodologyPage(ctx: Ctx, site: Site): string {
  const csv = (f: string) => url(ctx, `data/${f}`);
  const permFirst = site.decoded.filter((r) => r.launchAuthority === PERMISSIONLESS_AUTHORITY && r.started).map((r) => r.started as Date).sort((a, b) => a.getTime() - b.getTime())[0];
  const example = site.companies.find((c) => c.treasury) ?? null;
  const otherAuthorities = new Set(site.real.filter((r) => r.track === 'curated').map((r) => r.launchAuthority)).size;
  const n = (v: number, what: string, rows: ListRows) => fig(fmtInt(v), { kind: 'sum', what, rows });
  const day = (d: Date | undefined) => (d ? `<time datetime="${d.toISOString()}">${d.getUTCDate()} ${['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'][d.getUTCMonth()]} ${d.getUTCFullYear()}</time>` : '');

  const body = `
<section class="wrap" style="padding-top:64px">
<div class="eyebrow" style="margin-bottom:16px">Methodology</div>
<h1 style="font-size:clamp(34px,5vw,56px);line-height:1.05;font-weight:600;max-width:880px">How every number is read, checked and published.</h1>
<p class="soft" style="font-size:18px;line-height:1.6;max-width:720px;margin-top:20px">Every figure on this site comes from the Solana blockchain, from a list of records that are each on the blockchain, or from a formula over those. Nothing onchain is typed in by hand; team and repository links are read by hand, as below. This page says exactly where each kind of number comes from, what we do not know yet, and how to check any number yourself.</p>
</section>
${buildSection(ctx)}
${checksSection(site)}

<section class="wrap prose" style="padding-top:8px">

<h2 id="sources">Sources</h2>
<ul>
<li><b>Solana mainnet</b>, read through a standard RPC provider. Every raise, balance and movement comes from here.</li>
<li><b>MetaDAO's open-source programs</b> (<a href="https://github.com/metaDAOproject/programs" rel="noopener">github.com/metaDAOproject/programs</a>). We decode accounts with the field layouts in that code, one layout per program version.</li>
<li><b>Each token's onchain metadata</b> (its Metaplex metadata account), for the company's name and symbol. It is onchain and anyone can read it, but whoever controls the token's metadata chose it, so names are marked as declared.</li>
<li><b>GitHub</b> (<code>api.github.com</code>): the public repositories of the organisations in the registry, and their commits, within the API's rate limits. Teams' own sites and Blockworks Token Transparency filings are read by hand, one page per team, for the link to a repository or the declaration that the code is private or open; only that link and the page are kept.</li>
<li><b>What each team wrote about itself</b>, read by hand: the "Known Project Team" section of its Blockworks Token Transparency filing (names and titles), and its company page on metadao.fi (names, roles, the team's own links and what it says it has done). See <a href="#team">Team</a>.</li>
<li><b>Published articles</b>, only to add a project name that the onchain metadata does not give. We quote the sentence word for word, with the article's date and the day we read it, and take nothing else from it.</li>
</ul>
<p>We do not collect from websites whose terms forbid automated collection, and we never compile information about a person from other people's pages. What a page says about a team comes from what that team published about itself, with the source and the day it was read.</p>

<h2 id="download">Download the data</h2>
<p>The files this site is built from are published as dated releases of the repository, tagged <code>data-</code> and the date, once a week and when a maintainer starts one: every CSV in <code>data/</code>, <code>raises.json</code>, <code>facts.json</code>, the registry files of teams, repositories and names, the licence, and <code>SCHEMA.md</code>, which says what each column is, its unit, where it comes from and when it changes. The data is under ${licenceLink(ctx)}: credit "raise-tracker" and link to the repository. <a href="${releasesUrl(ctx)}" rel="noopener">Download the data →</a></p>

<h2 id="raise">How a raise is read</h2>
<p>Every raise on the MetaDAO launchpad has a <b>launch account</b>, an address derived from the token's mint. It records the raise's terms and state: the minimum, how much investors committed, how much was raised, when it opened and closed, the team's monthly budget and who can spend it, the insider lock and the performance package. Each figure in a raise card links to that account.</p>
<p>The launchpad program has been upgraded several times and each version stores the account differently. Decoding every version with one layout gives wrong numbers, so each version is decoded with its own layout from the published code:</p>
<div class="card tblbox" style="margin:8px 0 18px"><table class="tbl" style="min-width:560px"><thead><tr><th scope="col">Version</th><th scope="col">Program</th><th scope="col">Decoded</th></tr></thead><tbody>
${PROGRAMS.map((p) => `<tr><td>${chip(p.id, 'address', p.v)}</td><td>${chip(p.id, 'address')}</td><td>${p.decoded ? '<span class="badge b-v">Yes</span>' : '<span class="badge b-p">Counted only: its code is not in the current version of the repository</span>'}</td></tr>`).join('')}
</tbody></table></div>
<p>Each layout is the <code>Launch</code> struct at commit ${chip(LAYOUTS.commit, 'address', LAYOUTS.commit.slice(0, 7))} of the published code: ${(['v06', 'v07', 'v08'] as const).map((v) => `${programChip(v)} <a class="chip" href="${layoutUrl(v, LAYOUTS.versions[v]?.struct_line ?? 0)}" rel="noopener">${v}_launchpad/src/state/launch.rs#L${LAYOUTS.versions[v]?.struct_line}</a>`).join(', ')}. The decoder reads exactly these fields in this order, and a test checks it against the list.</p>
<p><b>Raised.</b> Version ${programChip('v06')} stores the final amount directly (${fieldLink('v06', 'final_raise_amount')}). Versions ${programChip('v07')} and later store the approved amount (${fieldLink('v07', 'total_approved_amount')}), which is the amount raised once the raise is complete. <b>Oversubscription</b> is committed divided by raised.</p>

<h2 id="tracks">Raises by launch authority</h2>
<p>Each launch account records the <b>launch authority</b>, the key that started the raise. It is the only split of raises the chain gives us. One authority, ${chip(PERMISSIONLESS_AUTHORITY, 'address')}, started its first raise on ${day(permFirst)}, the platform's own FUTARDIO token among them. It started ${startedSentence(site, 'permissionless')} We identify it as MetaDAO's permissionless platform, launched as Futardio and renamed Backable. That identification is ours, from the chain; it is not declared onchain.</p>
<p>Every other authority (${n(otherAuthorities, 'launch authorities other than the permissionless one, among real raises', { authorities: [...new Set(site.real.filter((r) => r.track === 'curated').map((r) => r.launchAuthority))] })} of them among real raises) is grouped as <b>other launch authorities</b>. We do not know who controls those keys or how their raises were chosen, so the site does not call them curated or selected. The home page lists every authority with its own counts.</p>
<p>A raise with a minimum under ${constant('min_real_raise_usd')} is treated as a <b>test launch</b> and left out of every rate and total. The <b>completion rate</b> is completed raises divided by finished raises, where finished means Complete or Refunding.</p>
<p><b>Uncertainty.</b> Each rate is shown with its ${constant('confidence')} <b>Wilson score interval</b> and the number of finished raises it rests on (n). With few raises the interval is wide. The title on the All raises page names a direction only when the two groups' intervals do not overlap, and it never states a ratio between the rates: with these sample sizes a ratio is far too uncertain.</p>
<h2 id="categories">What a treasury is, and how each movement is classified</h2>
<p>When a raise completes, the launchpad sends most of the USDC to the DAO's treasury: a Squads multisig vault controlled by the DAO's futarchy program. We read the vault's USDC account and the transactions that changed its balance; the reconciliation below checks that their sum equals the balance, and a treasury is shown only if it does. Each movement goes into exactly one category:</p>
<ul>
<li><b>Launch deposit</b>: the launchpad's deposit when the raise completed. The same transaction also sends part of the raise elsewhere; each company page shows how much went where (see below).</li>
<li><b>Other inflow</b>: any later payment into the treasury. The amount and sender are onchain; what it was for is not identified yet, so these are marked pending.</li>
<li><b>Team budget</b>: a draw through the monthly spending limit set at launch (a Squads <code>SpendingLimitUse</code>).</li>
<li><b>Market vote</b>: a vault transaction that was itself the subject of a futarchy proposal that passed, and that the proposal's own FinalizeProposal approved. If an admin key approved it, it is an admin-key movement even when its proposal passed, and the publication gate refuses any market-vote movement with an admin approval.</li>
<li><b>Admin key</b>: a vault transaction approved through MetaDAO's admin path, not by a vote on that transaction. Described below, with the code it rests on.</li>
<li><b>Unclassified</b>: anything else. Shown, with its instructions, until it can be classified.</li>
</ul>

<h2 id="admin-key">The admin key</h2>
<p>MetaDAO's futarchy program has an admin path next to the market vote. What follows is what the published source says at commit ${chip(MD_COMMIT, 'address', MD_COMMIT.slice(0, 7))} of <a href="https://github.com/metaDAOproject/programs" rel="noopener">metaDAOproject/programs</a>. DAOs created by earlier versions of the program may differ, and we have not checked each version.</p>
<p id="unpublished"><b>Not everything the program runs on the chain is in that commit.</b> Two instructions we read in these DAOs' transactions are not in it. <code>AdminApproveMultisigProposal</code>, which approved some of the admin-key movements on this site, is in other <a href="https://github.com/metaDAOproject/programs/branches/all" rel="noopener">branches</a> of the repository and in no tagged release. <code>ExecuteSpendingLimitChange</code> is in the tags <a class="chip" href="https://github.com/metaDAOproject/programs/tree/v0.6.0" rel="noopener">v0.6.0</a> and <a class="chip" href="https://github.com/metaDAOproject/programs/tree/v0.6.1" rel="noopener">v0.6.1</a> and in other branches. So the program deployed on the chain is not exactly the source at this commit. For these instructions we go by what the transactions show on the chain, not by what their code checks.</p>
<ul>
<li>A key fixed in the code, ${chip(ADMIN_ENQUEUE, 'address')}, can queue the approval of a pending vault transaction of a DAO (${code('admin_enqueue_multisig_proposal_approval.rs', 6)}, checked at ${code('admin_enqueue_multisig_proposal_approval.rs', 82)}). On a DAO that has been liquidated, the liquidator's key takes its place (${code('admin_enqueue_multisig_proposal_approval.rs', 73)}). Nothing in this path checks a market vote.</li>
<li>Anyone can then carry out the queued approval, which approves the vault transaction as the DAO (${code('execute_multisig_proposal_approval.rs', 85)}).</li>
<li>A second fixed key, ${chip(ADMIN_EXECUTE, 'address')}, can execute an approved vault transaction (${code('admin_execute_multisig_proposal.rs', 7)}, checked at ${code('admin_execute_multisig_proposal.rs', 64)}, executed at ${code('admin_execute_multisig_proposal.rs', 89)}).</li>
<li>The DAO's multisig is created with no time lock (${code('initialize_dao.rs', 143)}), so an approved transaction can execute at once.</li>
</ul>
<p>Executing is not approving. We decide how a vault transaction was approved from the instruction that called Squads <code>ProposalApprove</code> in its proposal's history: <code>FinalizeProposal</code> is the market path; an <code>Admin</code> instruction, or <code>ExecuteMultisigProposalApproval</code>, is the admin path. A market vote that the second key only executed stays a market vote.</p>
<p>For each movement approved this way we take the proposals on the same DAO that are marked Passed and find when each one passed: the block time of its <b>FinalizeProposal</b> transaction. We never use the time a proposal was opened. Each movement then falls into exactly one case, and its page links the proposal and its FinalizeProposal transaction:</p>
<ul>
<li><b>After a vote passed</b>: a proposal on the DAO passed before the movement, at most ${constant('admin_vote_window_days')} days earlier. The nearest one is shown.</li>
<li><b>Before the vote passed</b>: no proposal had passed yet; one that was already open passed after the movement.</li>
<li><b>Vote time not found</b>: a proposal is marked Passed, but we did not find its FinalizeProposal transaction.</li>
<li><b>No recent vote</b>: no proposal on the DAO passed in that window. <b>Against a vote</b>: the movement's own proposal did not pass.</li>
</ul>
<p><b>This is timing, not proof.</b> The chain shows which proposal passed and when. It does not tell us whether that proposal covers the exact payment; for that, read the proposal.</p>
<h2 id="budget">Team budget</h2>
<p>The team's monthly allowance is a Squads spending limit that the DAO creates at launch with the period <code>Month</code> (${code('initialize_dao.rs', 169)}), which Squads defines as ${constant('spending_limit_period_days')} days (${squadsCode(104)}). <b>Allowed at the launch limit</b> is the number of periods started since the raise times the monthly limit set at launch. A limit can be changed or removed after launch, so we also read the current limit and the changes recorded in the limit account's history. A change is a transaction that runs Squads <code>MultisigAddSpendingLimit</code>: the amount it set is read from the instruction's arguments (${squadsIx('multisig_add_spending_limit.rs', 7)}). A removal is one that runs only <code>MultisigRemoveSpendingLimit</code>, which closes the account (${squadsIx('multisig_remove_spending_limit.rs', 23)}). Each is shown with its transaction and the path that approved it, decided as for a movement: from the Squads proposal the change executed, by the instruction that called <code>ProposalApprove</code> (the admin path, or a passed futarchy proposal's <code>FinalizeProposal</code>). The publication gate checks that the last change matches the chain today: the amount the account holds, or no account after a removal. The figures still measure draws against the limit at launch. If a limit differs from launch and no change is found, the page marks it as pending.</p>

<h2 id="reconcile">Reconciliation</h2>
<p>For each treasury we add up every movement, positive in and negative out, and compare the total with the balance read in the same scan. A treasury is shown only if they agree. Amounts are added as whole numbers of micro-USDC (USDC has six decimals), never as floating-point numbers, so no amount is lost to rounding.</p>
<p>The data keeps the slot the scan started at (shown at the top of every page, linked to its block) and, for each treasury, the slot at which its balance was read (<code>balance_slot</code> in treasury.csv). A balance on this site is the balance at that slot; the explorer shows today's.</p>

<h2 id="public-code">Public code</h2>
<p>The <b>Public code</b> column says what a team's public GitHub repositories show, and nothing about the work that is not public. Where the repository comes from is written in <code>registry/projects.json</code>, with the page where it was found: the team's own website or X account, a filing the team wrote itself, or, when neither links it, a search of the GitHub API (kept apart from the rest in that file). A repository is never guessed.</p>
<ul>
<li><b>Active</b>: the newest commit is within the last ${constant('public_code_quiet_days')} days of the day the commits were read. The small chart shows commits per month, from the month of the raise to that day.</li>
<li><b>No public commits in ${constant('public_code_quiet_days')} days</b>: a repository was found, and its newest commit is older.</li>
<li><b>Private, as the team states</b> and <b>Says open source; no repo found</b>: what the team's own filing says, with a link to it. We do not measure these.</li>
<li><b>No public commits since the raise</b>: a repository was found and has no commit since the raise. <b>No public repo found</b>: we looked and found none. <b>Not checked yet</b>: nobody has looked for this company's repository.</li>
</ul>
<p>Commits are counted on each repository's <b>default branch</b> only, by commit date in UTC, from the date the raise completed. Other branches are not read, and forks are left out. The count is read from the GitHub API once a day into <a href="${csv('commits-monthly.csv')}">commits-monthly.csv</a>: if any repository cannot be read, the file is not replaced. <b>No public commits does not mean no work</b>: some teams keep their code private.</p>

<h2 id="table">How to read the companies table</h2>
<p><b>Permissionless</b> is our identification, not something declared onchain: a raise counts as permissionless when its launch authority is the key that runs MetaDAO's permissionless platform (Futardio, now Backable; ${chip(PERMISSIONLESS_AUTHORITY, 'address')}). Every other raise is "not permissionless"; we do not know who controls those authorities or how their raises were chosen. See <a href="#tracks">Raises by launch authority</a>.</p>
<p><b>Rounded amounts.</b> The table rounds amounts to millions, thousands or dollars. The exact amount is in the figure's title and on the company's page, and a total opens the list whose exact amounts add up to it.</p>
<p><b>Left in treasury</b> is the USDC in the DAO's vault at the scan, with its share of the amount raised and a thin bar for that share. If the balance is more than the raise, the table says "more than raised" and the bar is full. <b>Team can spend</b> is the monthly limit now (see <a href="#budget">Team budget</a>) and how many whole months the balance lasts at it: "treasury empty" when the balance is zero, "no limit" when the limit was removed or is not read, "under one month" below one month, and "over five years" above ${constant('runway_cap_months')} months. When the monthly limit is under ${constant('runway_min_limit_pct')} of the balance, the table says <b>limit too low to estimate runway</b> instead of a length of time. <span id="runway"></span>A limit that small tells nothing about how long the money lasts: it is a rule of the team's multisig, not a promise about spending, and the team can change it (a change is shown on the company page). Dividing the balance by it would give a figure such as "over five years" that nothing supports, so we give none.</p>
<p><b>Budget drawn</b> is what the team drew through the monthly limit, as a share of what the limit set at launch allowed: the two figures of the company page's <a href="#budget">Team budget</a> section ("Drawn so far" over "Allowed at the launch limit"). It can be more than the whole allowance when the limit was raised after launch, because the allowance is counted at the launch limit; the company page shows each change. <b>Passed proposals</b> counts the proposals of the company's DAO that are marked Passed on the chain, the same proposals its Asked → Done table lists; "—" means the file they come from was not there for this build, never zero.</p>
<p><b>Filters.</b> With JavaScript on, the table can be narrowed by fields it already shows: launch authority (the tabs, which work without JavaScript too), Public code, whether a source names people in the team (see <a href="#team">Team</a>), whether the DAO's pool gave a price at the scan, and whether any proposal passed. Each column can be sorted, the treasury balance, Budget drawn and Passed proposals included. Every raise in the table is a company that raised through MetaDAO's launchpad. The site does not put companies into categories of its own and does not rank them: a filter only hides the rows whose value differs from the one chosen.</p>

<h2 id="not-in-table">What is not in the companies table</h2>
<p>The table holds every raise that completed through MetaDAO's launchpad programs and has a DAO we can read. MetaDAO, Omnipair, Sanctum and Flash.Trade use MetaDAO's decision markets, but there is no launch account for them in the launchpad programs we decode: no raise amount, no raise date, and no treasury whose history starts at a raise. We do not show them rather than invent those figures. Their names are in the registry; nothing about them is guessed.</p>

<h2 id="team">Team</h2>
<p>Each company page has a <b>Team</b> section with two sources, both written by the team itself, kept apart and never merged. Names, titles and roles are copied exactly as each source gives them, and pseudonyms as published. When the two sources name different people, or spell a name differently, both are shown, each with its source; we do not choose. Nothing in this section is checked by this site. Both sources are in <code>registry/team.json</code>.</p>
<ul>
<li><b>Blockworks filing</b>: the "Known Project Team" section of the team's own Token Transparency filing, read by hand, with the filing's version and the day it was read. Only names and titles are kept. What the filing says about each person's past work is not copied: Blockworks' terms forbid copying and republishing, so the page links the filing instead. "No filing found" means the issuer is not in Blockworks' list of issuer-filed disclosures; that list was not shown in full when we read it, so this is not certain. "Not checked yet" means nobody has looked for a filing.</li>
<li><b>metadao.fi company page</b>: the About section of the team's own company page on metadao.fi, read by hand with MetaDAO's written permission, with the day it was read. metadao.fi refuses automated requests, so these pages are not read by a program and the section does not update itself: the date on the page is the day a person read it. The section shows the names and roles the page gives, the personal links the team put on it, and a short English summary of what the team says it has done (past jobs, companies, backers, users and revenue). Every line of that summary is marked <b>as stated by the team</b> and links to the page: it is the team's word, not a fact this site has checked. When no page is found, the addresses tried are listed.</li>
</ul>
<p>When neither source names anyone, the section says <b>No public team disclosed</b> in the sources checked, with the day of each check. That says only what those two sources show; a team can still be known elsewhere.</p>
<p>The research file written by the model gets these as facts of their own: the names each source gives, and what the team says, in a fact that begins "The team says" and that has no figure the model may copy. Code refuses a sentence that cites what the team says without saying that the team says it ("says", "stated", "according to"). See <a href="#ai">AI</a>.</p>

<h2 id="shipped">Releases and people who committed</h2>
<p>On a company's page, <b>Public code</b> adds two counts for each public repository the registry lists for the team, read from the GitHub API once a day. They count what was published since the raise, and say nothing about work that is not public.</p>
<ul>
<li><b>Releases since the raise</b>: releases published on or after the day the raise completed. A draft is never counted. Pre-releases are counted apart. The latest release shown is the newest one that is not a pre-release, with its tag, its date and a link to it. Publishing releases is optional: many teams ship without them, so zero releases does not mean that nothing was shipped.</li>
<li><b>People who committed since the raise</b>: how many different people committed to the repository's default branch since the raise. A person is a GitHub account; a commit with no account counts by the author email it carries. Accounts whose name ends in [bot] are left out. For a team with several repositories the number counts a person once across all of them, so it is not the sum of the per-repository numbers. One person who commits both with and without a GitHub account is counted twice, so the number can be higher than the people involved.</li>
</ul>
<p>Only the counts are stored (<a href="${csv('shipped.csv')}">shipped.csv</a>) and shown: no account name and no email is kept in the data or on any page. The same limits as for commits apply: default branch only, forks left out, and either every repository is read or the file is not replaced. These numbers describe public activity and make no judgement about a team.</p>

<h2 id="names">Names</h2>
<p>Two kinds of declaration are kept apart from facts. <b>Declared onchain</b>: written onchain, so anyone can read it, but chosen by whoever controls it, like a token's name in its metadata. <b>Declared offchain</b>: stated outside the chain, like a sentence quoted from an article.</p>
<p>A company's name and symbol are read from its token's <b>onchain metadata</b>, the Metaplex metadata account derived from the token's mint. Each company page links that account. The metadata is set by whoever controls it, usually the team or the launchpad, so a name is a declaration, not a verified fact.</p>
<p>When an article names the project behind a token more fully than the metadata does, the page shows the article's sentence <b>word for word</b>, the publisher, the date it was published and the day we read it. The build refuses a quote unless it names the token's onchain symbol, so a quote cannot be attached to the wrong token. We do not take amounts, dates or any other fact from articles: every figure comes from the chain.</p>
<p>A token without onchain metadata is shown by its mint address, with the name marked as pending.</p>

<h2 id="gate">The publication gate</h2>
<p>A scan is scheduled four times a day, at ${constant('scan_times_utc.0')}, ${constant('scan_times_utc.1')}, ${constant('scan_times_utc.2')} and ${constant('scan_times_utc.3')} UTC. GitHub starts scheduled runs late on this repository, by six to nine hours so far, and has dropped some, so four times keep a scan within about fifteen hours; a scheduled run that finds data less than five hours old stops without scanning. The site is rebuilt after every scan, and once a day on its own. The bar at the top of every page says when the data was scanned and says that the site rebuilt itself only when a scheduled scan started that build. It warns in two cases only. <b>The latest scan failed</b>: GitHub reports that the newest finished scan ended in failure, and no newer data has replaced it. <b>No scan has finished for more than ${constant('stale_hours')} hours</b>: then we know only that the data is old, not why. A scan that is merely late, or still running, triggers neither; your browser checks the age again when you open the page.</p>
<p>The site is built only from data that passes every check below. If any check fails, nothing is published and the previous version stays online:</p>
<ul>
<li>every row of every file matches its schema (addresses, signatures, dates, amounts);</li>
<li>the scan reports no failed check and no decode error;</li>
<li>counts per track recomputed from the raises file equal the scan report;</li>
<li>every treasury reconciles, and every total and balance equals the exact sum of its movements, to the cent;</li>
<li>the treasury step read the very <code>raises.json</code> the scan wrote: the treasury report records a hash of its exact bytes and its scan slot, and both must equal the ones in the scan report; the <code>raises.csv</code> the site reads must have the hash the scan recorded for it; and the treasury step ran after the scan, within ${constant('max_report_gap_hours')} hours;</li>
<li>any problem the scan reports is a known kind, shown on the site as "not read" and never as zero;</li>
<li>after the build, every digit on every page is a linked figure, a date, an address, a labelled rule of the method or a verbatim quote;</li>
<li>the chain is read again before publishing. For ${constant('sample_treasuries')} treasuries picked at random, the USDC account is read now; every successful transaction on it after the slot at which the scan read it is subtracted; the result must equal the balance shown, to the micro-USDC. ${constant('sample_movements')} movements picked at random are read again and must match to the micro-USDC. If the chain cannot be reached, nothing is published.</li>
</ul>

<h3 id="follow">What we follow, and what we do not</h3>
<p>We follow <b>only the USDC in the DAO's treasury vault</b> (its USDC account). The launch transaction moves the whole amount raised: part goes to the treasury, and the rest to other accounts. Each company page lists those amounts and the accounts that received them, read from the transaction's balance changes. An amount sent to an account owned by the DAO itself is called liquidity only when that same transaction runs futarchy <code>ProvideLiquidity</code>; any other recipient is shown as not identified. We do not follow those amounts afterwards, and we do not follow tokens other than USDC.</p>

${methodologyAi(ctx)}
<h2 id="limits">What we do not know yet</h2>
<ul>
<li>Where the USDC that left in the launch transaction to accounts other than the treasury went afterwards, and every token other than USDC.</li>
<li>What each <b>other inflow</b> was for.</li>
<li>Whether each <b>admin-key movement</b> matches the proposal shown before it.</li>
<li>Raises on launchpad ${programChip('v05')} and ${programChip('v041')}, which are counted but not decoded: their code is not in the current version of MetaDAO's repository.</li>
<li>Treasuries whose USDC account is not owned by the DAO vault, shown as not read.</li>
<li>Whether what a team says about its people and its past work is true: the <a href="#team">Team</a> section shows it as the team states it, and nothing in it is checked. The code of teams whose repository we could not find, until founders claim their pages.</li>
<li>Whether the transaction logs the RPC returns are complete. Providers can cut long logs short, and the publication gate does not check for it yet.</li>
</ul>

<h2 id="verify">Check a number yourself</h2>
<p>Every figure is a link with a thin dotted underline, and its title says what it opens. A figure that opens a transaction or an account is read from there, on the <a href="${addrUrl(PERMISSIONLESS_AUTHORITY).replace(/\/address\/.*$/, '')}" rel="noopener">Solana Explorer</a>. A figure that opens a list is a total of exactly the rows in that list. A figure that opens a formula is calculated, and the formula is written out in the list below. The data files are published with the site (<a href="${csv('raises.csv')}">raises.csv</a>, <a href="${csv('treasury.csv')}">treasury.csv</a>, <a href="${csv('treasury-flows.csv')}">treasury-flows.csv</a>), each company page has its own CSV of movements, and the code and every daily snapshot are on <a href="https://github.com/${ctx.repo}" rel="noopener">GitHub</a>. The decoders follow <a href="${SRC}" rel="noopener">MetaDAO's program source</a>.</p>
<h3 id="formulas">Every formula on this site</h3>
<p>A computed figure (its title starts with "Computed") is worked out from figures that are each linked. Tapping it opens its formula here.</p>
<ul>${allFormulas().map((f) => `<li id="${f.id}">${esc(f.formula)}</li>`).join('')}</ul>

<h3 id="verify-launch">Decode a launch account yourself</h3>
<p>A figure read from a launch account opens that account in the Solana Explorer, which shows its raw bytes. To turn them into the figures shown here, run the decoder from this site's repository; it needs only Node and no keys:</p>
<p><code>node scripts/verify-launch.mjs &lt;launch account&gt;</code></p>
<p>It reads the account from Solana (a public RPC, or the one in <code>RPC_URL</code>), finds the launchpad version from the program that owns the account, decodes it with the same layout this site uses, reads the token's decimals from its mint, and prints the minimum, the amount committed and raised, the team budget and its wallets, the insider lock and the performance package. ${example ? `For example, ${esc(example.displayName)}'s launch account is ${chip(example.raise.launch, 'address')}.` : ''}</p>
</section>`;
  return page(ctx, { title: 'Methodology · raise-tracker', description: 'Where every number on raise-tracker comes from, how it is checked before it is published, and what is not known yet.', active: 'methodology', body });
}

export function notFoundPage(ctx: Ctx): string {
  return page(ctx, {
    title: 'Not found · raise-tracker',
    description: 'Page not found.',
    body: `<section class="wrap" style="padding:120px 32px 80px"><div class="eyebrow">Not found</div><h1 style="font-size:44px;font-weight:600;margin-top:12px">This page does not exist.</h1><p class="soft" style="font-size:17px;margin-top:14px">A company page is addressed by its token mint. <a href="${url(ctx, '#companies')}">See all companies</a>.</p></section>`,
  });
}
