// Session e1 (13 Dec 2026), RFS #10 "a focused investor experience": the companies table can be filtered and sorted by fields the
// site already shows, and by nothing else. No label of ours (no "utility", no "meme"), no third-party host, and the table works
// without JavaScript: the filters are hidden until the script runs. The script itself is run here against a small fake DOM.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { cpSync, mkdtempSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { build, FIX, MINT, read, REG, visible } from './helpers.ts';
import { buildSite, readInputs } from '../src/model.ts';
import { budgetShare, facetsOf, FILTERS } from '../src/pages/home.ts';
import { pctWhole } from '../src/money.ts';
import { unsourcedDigits } from '../src/check-html.ts';
import { CONSTANT_TEXT } from '../src/constants.ts';

const LOYAL = 'LYLikzBQtpa9ZgVrJsqYGQpR3cC1WMJrBHaXGrQmeta';
const ORDR = 'FgVcn25UXf4MoNf4coaz2o5xDGPK1goMbUBfyUgrmeta';

// The frozen fixture has no market.csv, team.json or facts.json. A second build adds one of each, for two companies.
function richer(): { data: string; reg: string } {
  const data = join(mkdtempSync(join(tmpdir(), 'rt-filt-')), 'data'), reg = join(mkdtempSync(join(tmpdir(), 'rt-filt-')), 'registry');
  cpSync(FIX, data, { recursive: true });
  cpSync(REG, reg, { recursive: true });
  writeFileSync(join(data, 'market.csv'), [
    'ticker,mint,price_usdc,pool_usdc,scanned_at,dao,slot,pool_state,base_reserves_raw,quote_reserves_raw,pass_quote_reserves_raw,note',
    `UMBRA,${MINT.UMBRA},0.226145558588,520936.38,2026-12-08T19:29:45Z,BLkBSE96kQys7SrMioKxeMiVbeo4Ckk2Y4n1JphKxYnv,479110172,spot,2303544610761,520936382733,,`,
    `RNGR,${MINT.RNGR},,,2026-12-08T19:29:45Z,BLkBSE96kQys7SrMioKxeMiVbeo4Ckk2Y4n1JphKxYnv,479110172,spot,0,0,,spot pool is empty (a reserve is zero)`,
  ].join('\n') + '\n');
  const person = { name: 'A Person', role: 'CEO', links: [] };
  writeFileSync(join(reg, 'team.json'), JSON.stringify({ _rules: 'r', teams: {
    [MINT.UMBRA]: { ticker: 'UMBRA', status: 'not_checked', people: [], note: null, read: null, metadao: { source: 's', read: '2026-12-12', status: 'named', page: 'https://metadao.fi/companies/umbra', tried: [], people: [person], says: [], links: [], note: null } },
  } }));
  const prop = (id: string, ticker: string, state: string) => ({ id, ticker, number: 1, proposal: 'P', state, label: 'no_money', done_text: 'no transfer in the instructions', vault_transaction: 'V', ask_mint: [], ask_amount: [], done_usdc: '', done_signatures: [], memo: null, hash: 'h', facts: [] });
  writeFileSync(join(data, 'facts.json'), JSON.stringify({ _about: 'test', proposals: [prop('UMBRA-1', 'UMBRA', 'Passed'), prop('UMBRA-2', 'UMBRA', 'Passed'), prop('UMBRA-3', 'UMBRA', 'Failed'), prop('RNGR-1', 'RNGR', 'Failed')], companies: [] }));
  return { data, reg };
}

const plainDist = build();
const plain = read(plainDist, 'index.html');
const rich = richer();
const richDist = build(rich.data, { REGISTRY_DIR: rich.reg });
const home = read(richDist, 'index.html');
const rowOf = (html: string, mint: string): string => {
  const tr = new RegExp(`<tr data-track[^>]*>(?:(?!</tr>)[\\s\\S])*?company/${mint}/[\\s\\S]*?</tr>`).exec(html)?.[0];
  assert.ok(tr, `no row for ${mint}`);
  return tr;
};
const attr = (tag: string, name: string): string | undefined => new RegExp(`\\b${name}="([^"]*)"`).exec(/^<[^>]*>/.exec(tag)?.[0] ?? '')?.[1];

test('without JavaScript: every row is there, the two new columns are visible, the filters and search stay hidden', () => {
  assert.equal((plain.match(/<tr data-track=/g) ?? []).length, 33);
  assert.match(plain, /<div class="fbar" id="fbar" role="group" aria-label="Filter the companies" hidden>/);
  assert.match(plain, /<label class="srch" id="qbox" hidden>/);
  const t = visible(`<main>${rowOf(plain, MINT.UMBRA)}</main>`);
  assert.match(t, /\d+% of what the launch limit allowed/);
});

test('the filters are only fields the site already shows, worded as it shows them; no category of ours', () => {
  assert.deepEqual(FILTERS.map((f) => f.key), ['code', 'team', 'price', 'passed']);
  const fbar = /<div class="fbar"[\s\S]*?<\/div>/.exec(home)?.[0] ?? '';
  for (const f of FILTERS) assert.match(fbar, new RegExp(`<select data-f="${f.key}"><option value="">Any</option>`));
  for (const html of [home, plain]) assert.doesNotMatch(visible(html) + (/<div class="fbar"[\s\S]*?<\/div>/.exec(html)?.[0] ?? ''), /\butility\b|\bmeme|\bspeculative|\bgood\b|\bbad\b|\brisky\b|\bscore\b|\brank(ed|ing)?\b/i);
  // A row's value is always one a select offers, or "unknown" (the file it comes from is not there), so no filter can be a typo.
  for (const html of [home, plain]) for (const tr of html.match(/<tr data-track[^>]*>/g) ?? []) for (const f of FILTERS) {
    const v = attr(tr, `data-${f.key}`);
    assert.ok(v === 'unknown' || f.options.some(([o]) => o === v), `${f.key}=${v}`);
  }
});

test('Public code filter values follow the Public code column: private and open source as the team states are one value', () => {
  const site = buildSite(readInputs(FIX, REG));
  const of = (m: string) => facetsOf(site, site.companies.find((c) => c.raise.mint === m)!).code;
  assert.equal(of(LOYAL), 'active');
  assert.equal(of(ORDR), 'declared');
  assert.equal(attr(rowOf(plain, LOYAL), 'data-code'), 'active');
  assert.equal(attr(rowOf(plain, ORDR), 'data-code'), 'declared');
});

test('a missing source file gives "unknown" and "—", never "no" or zero', () => {
  const r = rowOf(plain, MINT.UMBRA);
  assert.equal(attr(r, 'data-price'), 'unknown');
  assert.equal(attr(r, 'data-passed'), 'unknown');
  assert.equal(attr(r, 'data-team'), 'none'); // no team.json: no source names anyone, as the company page says
  assert.match(r, /<td class="r num passed" data-v="-1"><div>—<\/div><\/td>/);
});

test('with the files: team, price and passed proposals per company, the count linked to Asked → Done', () => {
  const u = rowOf(home, MINT.UMBRA), g = rowOf(home, MINT.RNGR);
  assert.equal(attr(u, 'data-team'), 'named');
  assert.equal(attr(u, 'data-price'), 'yes');
  assert.equal(attr(g, 'data-price'), 'no'); // an empty pool: a row in market.csv with no price
  assert.equal(attr(u, 'data-passed'), 'some');
  assert.equal(attr(g, 'data-passed'), 'none'); // one proposal, Failed
  assert.match(u, new RegExp(`<td class="r num passed" data-v="2"><div><a class="fig" data-figure="formula" href="/company/${MINT.UMBRA}/#asked-done"[^>]*>2</a>`));
  assert.equal(attr(rowOf(home, MINT.ZKFG), 'data-price'), 'no'); // no row in market.csv while the file exists: no price
});

test('Budget drawn is the company page\'s "Drawn so far" over "Allowed at the launch limit", with both amounts in its title', () => {
  const site = buildSite(readInputs(FIX, REG));
  const c = site.companies.find((x) => x.raise.mint === MINT.UMBRA)!;
  const b = budgetShare(c)!;
  assert.equal(b.drawn, c.treasury!.byClass.team_budget);
  assert.equal(b.allowed, c.raise.monthlyBudget * BigInt(c.treasury!.row.periodsStarted));
  const cell = /<td class="r num drawn"[\s\S]*?<\/td>/.exec(rowOf(plain, MINT.UMBRA))?.[0] ?? '';
  assert.match(cell, new RegExp(`>${pctWhole(b.drawn, b.allowed)}</a>`));
  assert.match(cell, /title="Exact: \$[\d,.]+ drawn of \$[\d,.]+ allowed at the launch limit\. Computed: team budget draws/);
  const page = visible(read(plainDist, `company/${MINT.UMBRA}/index.html`));
  assert.match(page, /Drawn so far \$[\d,.]+ Allowed at the launch limit \$[\d,.]+/);
  assert.deepEqual(unsourcedDigits(`<main>${cell}</main>`, { constants: CONSTANT_TEXT }), []);
});

test('the script adds no host: no URL in it, and the filter bar links only to the Methodology page', () => {
  const script = /<script>\(function\(\)\{var tb=[\s\S]*?<\/script>/.exec(home)?.[0] ?? '';
  assert.ok(script.length > 500);
  assert.doesNotMatch(script, /https?:|fetch\(|XMLHttpRequest|import\(/);
  const fbar = /<div class="fbar"[\s\S]*?<\/div>/.exec(home)?.[0] ?? '';
  assert.deepEqual([...fbar.matchAll(/href="([^"]+)"/g)].map((m) => m[1]), ['/methodology/#table']);
});

test('home and methodology link "Download the data" to the repository\'s Releases page, and the licence to data/LICENSE', () => {
  const m = read(richDist, 'methodology/index.html');
  for (const html of [home, m]) {
    assert.match(html, /<a href="https:\/\/github\.com\/[^/"]+\/[^/"]+\/releases" rel="noopener">Download the data →<\/a>/);
    assert.match(html, /<a class="fig" data-figure="declared" href="https:\/\/github\.com\/[^"]+\/blob\/main\/data\/LICENSE"[^>]*>CC BY 4\.0<\/a>/);
  }
  const t = visible(m);
  assert.match(t, /Every raise in the table is a company that raised through MetaDAO's launchpad\. The site does not put companies into categories of its own and does not rank them/);
  assert.match(t, /SCHEMA\.md/);
});

// ---- the page's own script, run against a fake DOM built from the page's rows ----
type El = { tagName: string; attrs: Map<string, string>; hidden: boolean; value: string; checked: boolean; id: string; cls: Set<string>; listeners: Map<string, (() => void)[]>; cells: El[]; parentNode: El | null };
function el(tag: string, attrs: Record<string, string> = {}): El {
  return { tagName: tag.toUpperCase(), attrs: new Map(Object.entries(attrs)), hidden: 'hidden' in attrs, value: '', checked: 'checked' in attrs, id: attrs['id'] ?? '', cls: new Set((attrs['class'] ?? '').split(' ').filter(Boolean)), listeners: new Map(), cells: [], parentNode: null };
}
const api = (e: El) => Object.assign(e, {
  getAttribute: (n: string) => e.attrs.get(n) ?? null,
  setAttribute: (n: string, v: string) => { e.attrs.set(n, v); },
  hasAttribute: (n: string) => e.attrs.has(n),
  addEventListener: (t: string, f: () => void) => { e.listeners.set(t, [...(e.listeners.get(t) ?? []), f]); },
  classList: { toggle: (c: string, on: boolean) => { if (on) e.cls.add(c); else e.cls.delete(c); } },
});
const attrsOf = (tag: string): Record<string, string> => Object.fromEntries([...tag.matchAll(/([\w-]+)(?:="([^"]*)")?/g)].slice(1).map((m) => [m[1] ?? '', m[2] ?? '']));

function runScript(html: string) {
  const rows = (html.match(/<tr data-track[\s\S]*?<\/tr>/g) ?? []).map((tr) => {
    const r = api(el('tr', attrsOf(/^<tr[^>]*>/.exec(tr)?.[0] ?? '')));
    r.cells = (tr.match(/<td[^>]*>/g) ?? []).map((td) => api(el('td', attrsOf(td))));
    return r;
  });
  const details = (html.match(/<details data-track[^>]*>/g) ?? []).map((d) => api(el('details', attrsOf(d))));
  const ths = (/<thead>([\s\S]*?)<\/thead>/.exec(html)?.[1]?.match(/<th[^>]*>/g) ?? []).map((t) => api(el('th', attrsOf(t))));
  const buttons = ths.filter((t) => t.attrs.has('class') && t.cls.has('sortable')).map((t) => { const b = api(el('button')); b.parentNode = t; return b; });
  const selects = FILTERS.map((f) => api(el('select', { 'data-f': f.key })));
  const radios = ['t-all', 't-perm', 't-not'].map((id) => api(el('input', id === 't-all' ? { id, checked: '' } : { id })));
  const body = { get rows() { return rows; }, appendChild: (r: (typeof rows)[number]) => { rows.splice(rows.indexOf(r), 1); rows.push(r); } };
  const byId: Record<string, El> = { cotbl: api(el('table', { id: 'cotbl' })), q: api(el('input', { id: 'q', hidden: '' })), qbox: api(el('label', { id: 'qbox', hidden: '' })), fbar: api(el('div', { id: 'fbar', hidden: '' })), fnone: api(el('p', { id: 'fnone', hidden: '' })) };
  Object.assign(byId['cotbl']!, { tBodies: [body], querySelectorAll: (s: string) => (s === '.sortbtn' ? buttons : s === 'th' ? ths : []) });
  Object.assign(byId['fbar']!, { querySelectorAll: (s: string) => (s === 'select[data-f]' ? selects : []) });
  const document = {
    getElementById: (id: string) => byId[id] ?? null,
    querySelectorAll: (s: string) => (s === '[data-search]' ? [...rows, ...details] : s === 'input[name=trk]' ? radios : []),
    querySelector: (s: string) => (s === 'input[name=trk]:checked' ? radios.find((r) => r.checked) ?? null : null),
  };
  const code = /<script>(\(function\(\)\{var tb=[\s\S]*?)<\/script>/.exec(html)?.[1] ?? '';
  new Function('document', code)(document);
  const fire = (e: El, t: string) => (e.listeners.get(t) ?? []).forEach((f) => f());
  const shown = () => rows.filter((r) => !r.cls.has('nomatch'));
  return { rows, details, selects, radios, buttons, byId, fire, shown };
}

test('the script shows the filters, and a filter keeps only the rows with that value, on the table and the phone list alike', () => {
  const s = runScript(home);
  assert.equal(s.byId['fbar']!.hidden, false);
  assert.equal(s.shown().length, 33);
  const price = s.selects.find((x) => x.attrs.get('data-f') === 'price')!;
  price.value = 'no';
  s.fire(price, 'change');
  assert.deepEqual(new Set(s.shown().map((r) => r.attrs.get('data-price'))), new Set(['no']));
  assert.ok(s.shown().some((r) => r.attrs.get('data-search')?.startsWith('ranger')));
  assert.equal(s.details.filter((d) => !d.cls.has('nomatch')).length, s.shown().length);
  const team = s.selects.find((x) => x.attrs.get('data-f') === 'team')!;
  team.value = 'named';
  s.fire(team, 'change');
  assert.equal(s.shown().length, 0); // the only named team (Umbra) has a price
  assert.equal(s.byId['fnone']!.hidden, false); // and the page says no company matches
  price.value = '';
  s.fire(price, 'change');
  assert.deepEqual(s.shown().map((r) => r.attrs.get('data-search')?.split(' ')[0]), ['umbra']);
  assert.equal(s.byId['fnone']!.hidden, true);
});

test('the "no company matches" line counts the launch-authority tab too', () => {
  const s = runScript(home);
  const team = s.selects.find((x) => x.attrs.get('data-f') === 'team')!;
  team.value = 'named';
  s.fire(team, 'change');
  assert.equal(s.byId['fnone']!.hidden, true);
  const umbraTrack = s.rows.find((r) => r.attrs.get('data-search')?.startsWith('umbra'))!.attrs.get('data-track');
  const other = umbraTrack === 'curated' ? s.radios[1]! : s.radios[2]!;
  s.radios[0]!.checked = false;
  other.checked = true;
  s.fire(other, 'change');
  assert.equal(s.byId['fnone']!.hidden, false);
});

test('Budget drawn and Passed proposals sort as numbers, with "—" (no figure) last when largest first', () => {
  const s = runScript(home);
  const heads = (/<thead>([\s\S]*?)<\/thead>/.exec(home)?.[1]?.match(/<th[^>]*>[\s\S]*?<\/th>/g) ?? []).map((t) => t.replace(/<[^>]+>/g, ''));
  for (const name of ['Budget drawn', 'Passed proposals']) {
    const i = heads.indexOf(name);
    const b = s.buttons[i]!;
    assert.ok(b.parentNode?.attrs.has('data-num'), `${name} sorts as a number`);
    s.fire(b, 'click');
    const v = s.rows.map((r) => Number(r.cells[i]?.attrs.get('data-v')));
    assert.deepEqual(v, [...v].sort((a, z) => z - a), `${name}: largest first`);
  }
});
