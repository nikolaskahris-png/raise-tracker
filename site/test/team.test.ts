// Session d1 (12/12/2026): the Team section of a company page, from registry/team.json. Two sources the team wrote itself, kept
// apart; what the team says it has done is shown "as stated by the team", linked to the page, never as a fact.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { join } from 'node:path';
import { unsourcedDigits } from '../src/check-html.ts';
import type { Ctx } from '../src/layout.ts';
import { noTeamDisclosed, teamSection } from '../src/pages/team.ts';
import { parseTeams } from '../src/schema.ts';
import { build, read, ROOT, visible } from './helpers.ts';

const ctx: Ctx = { base: '/', scanAt: new Date('2026-12-12T00:00:00Z'), scanSlot: 1, builtAt: new Date('2026-12-12T00:00:00Z'), siteTrigger: null, scanTrigger: null, lastScan: null, commit: null, repo: 'x/y' };
const M = 'CREDBHvVqREBCAxMihzr8D1nepHMr2gmQoZWpmgGmeta';
const PAGE = 'https://metadao.fi/companies/credible';
const entry = (over: Record<string, unknown> = {}, metadao: Record<string, unknown> = {}) => ({
  ticker: 'CRED', status: 'named', filing: 'https://app.blockworks.com/projects/credible-finance/disclosures', filing_version: 'B2 v2.1, 27 Jul 2026',
  people: [{ name: 'Shrikant Bhalereao', title: 'Founder and CEO', table: 'Labs / DevCo' }], note: null, read: '2026-12-07', ...over,
  metadao: {
    source: 'metadao.fi company page (About), read by hand 2026-12-12', read: '2026-12-12', status: 'named', page: PAGE, tried: [],
    people: [{ name: 'Shrikant (Shri) Bhalerao', role: 'CEO', links: [] }, { name: 'ThatWeb3lawyer', role: null, links: ['https://x.com/that3'] }],
    says: [{ who: 'ThatWeb3lawyer', text: 'Formerly a partner at a Web3 law firm.' }, { who: null, text: '$784M+ in payments in all, +29% month on month.' }],
    links: [{ label: 'website', url: 'https://credible.finance/' }], note: null, ...metadao,
  },
});
const teams = (e: unknown) => parseTeams(JSON.stringify({ _rules: 'r', teams: { [M]: e } }));
const main = (html: string) => `<main>${html}</main>`;

test('both sources are shown, each with its own source; names as each gives them, neither chosen', () => {
  const html = teamSection(ctx, teams(entry()).get(M)!);
  const text = visible(main(html));
  assert.match(text, /Blockworks filing/);
  assert.match(text, /Shrikant Bhalereao/); // the filing's spelling
  assert.match(text, /Shrikant \(Shri\) Bhalerao/); // the page's spelling, beside it
  assert.match(html, /href="https:\/\/app\.blockworks\.com\/projects\/credible-finance\/disclosures"[^>]*>Shrikant Bhalereao</);
  assert.match(html, new RegExp(`href="${PAGE}"[^>]*>Shrikant \\(Shri\\) Bhalerao<`));
  assert.match(text, /ThatWeb3lawyer · no role given/); // a pseudonym as published; a role the page does not give is not invented
  assert.match(html, /href="https:\/\/x\.com\/that3" rel="noopener">X ↗/); // the personal link the team put on its page
  assert.doesNotMatch(text, /No public team disclosed/);
});

test('what the team says is marked "as stated by the team", linked to the page, and passes the digit check', () => {
  const html = teamSection(ctx, teams(entry()).get(M)!);
  const claims = [...html.matchAll(/<li>([\s\S]*?)<\/li>/g)].map((m) => m[1]!).filter((li) => li.includes('Web3 law firm') || li.includes('$784M'));
  assert.equal(claims.length, 2);
  for (const li of claims) {
    assert.match(li, /<span class="badge">as stated by the team<\/span>/);
    assert.match(li, new RegExp(`data-figure="declared" href="${PAGE}"[^>]*>(Formerly|\\$784M)`));
  }
  assert.match(visible(main(html)), /Not checked by this site/);
  assert.deepEqual(unsourcedDigits(main(html)), []); // '$784M', '+29%', 'ThatWeb3lawyer', 'Section'... no digit without its source
});

test('no named people in either source: "No public team disclosed" in the sources checked, with the dates', () => {
  const t = teams(entry({ status: 'not_checked', filing: null, filing_version: null, people: [], read: null }, { status: 'none_named', people: [], says: [] })).get(M)!;
  assert.ok(noTeamDisclosed(t));
  const text = visible(main(teamSection(ctx, t)));
  assert.match(text, /No public team disclosed in the sources checked/);
  assert.match(text, /Not checked yet: nobody has looked for a Token Transparency filing/);
  assert.match(text, /read by hand on 12 Dec 2026/);
  assert.match(text, /The page names no people/);
  assert.ok(noTeamDisclosed(null));
  assert.match(visible(main(teamSection(ctx, null))), /No public team disclosed/);
});

test('a page not found lists the addresses tried, each a link, and passes the digit check', () => {
  const t = teams(entry({}, { status: 'page_not_found', page: null, tried: ['https://metadao.fi/companies/tset', 'https://metadao.fi/companies/tset-1'], people: [], says: [], note: 'no such page (HTTP 404)' })).get(M)!;
  const html = teamSection(ctx, t);
  assert.match(visible(main(html)), /No company page for this project was found on metadao\.fi when we looked by hand on 12 Dec 2026 : metadao\.fi\/companies\/tset , metadao\.fi\/companies\/tset-1/);
  assert.deepEqual(unsourcedDigits(main(html)), []);
});

test('team.json is refused when a source cannot be traced', () => {
  assert.throws(() => teams(entry({ status: 'filed' })), /unknown status/);
  assert.throws(() => teams(entry({}, { page: 'https://example.com/credible' })), /not a metadao\.fi company page/);
  assert.throws(() => teams(entry({}, { says: [{ who: 'Someone Else', text: 'x' }] })), /not among the people of the page/);
  assert.throws(() => teams(entry({}, { status: 'page_not_found', page: null, tried: [], people: [], says: [] })), /needs the addresses tried/);
  assert.throws(() => teams(entry({}, { status: 'none_named' })), /none_named but lists people/);
  assert.throws(() => teams(entry({}, { links: [{ label: 'X', url: 'http://x.com/a' }] })), /not an https link/);
  assert.throws(() => teams(entry({}, { read: '12/12/2026' })), /YYYY-MM-DD/);
});

test('the real registry: every company page has a Team section, and the build passes all its checks', () => {
  const dist = build(join(ROOT, 'data'), { REGISTRY_DIR: join(ROOT, 'registry') });
  const cred = visible(read(dist, `company/${M}/index.html`));
  assert.match(cred, /Who the team says it is/);
  assert.match(cred, /Shrikant Bhalereao/);
  assert.match(cred, /Shrikant \(Shri\) Bhalerao/);
  assert.match(cred, /as stated by the team/);
  const futardio = visible(read(dist, 'company/Cbjr1Nvcay3QWDriyRKtokJ7V4PMknesGxeK8z7Zmeta/index.html'));
  assert.match(futardio, /No public team disclosed/);
  const zkfg = visible(read(dist, 'company/ZKFHiLAfAFMTcDAuCtjNW54VzpERvoe7PBF9mYgmeta/index.html'));
  assert.match(zkfg, /Ohad Dahan/); // the filing still names the team
  assert.match(zkfg, /No company page for this project was found on metadao\.fi/);
  assert.match(visible(read(dist, 'methodology/index.html')), /as stated by the team/);
});
