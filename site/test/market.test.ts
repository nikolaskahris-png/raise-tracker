// Token price and USDC in the pool on a company page: read from the DAO account at the scan, shown with the scan's UTC time,
// "Trade" is only a link to Jupiter, and the page makes no request to a third party.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { cpSync, mkdtempSync, readFileSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { build, FIX, MINT, read, ROOT, visible } from './helpers.ts';
import { fmtPrice } from '../src/money.ts';
import { parseMarket } from '../src/schema.ts';

const UMBRA_DAO = 'BLkBSE96kQys7SrMioKxeMiVbeo4Ckk2Y4n1JphKxYnv';
const HEADER = 'ticker,mint,price_usdc,pool_usdc,scanned_at,dao,slot,pool_state,base_reserves_raw,quote_reserves_raw,pass_quote_reserves_raw,note';
const UMBRA_ROW = `UMBRA,${MINT.UMBRA},0.226145558588,520936.38,2026-12-08T19:29:45Z,${UMBRA_DAO},479110172,spot,2303544610761,520936382733,,`;
const RNGR_ROW = `RNGR,${MINT.RNGR},,,2026-12-08T19:29:45Z,${UMBRA_DAO},479110172,spot,0,0,,spot pool is empty (a reserve is zero)`;
// a proposal is live: half the reserves in the pass/fail pools; the USDC in the pool counts spot + pass (the same synthetic account as tests/test_decode.py)
const LIVE_ROW = `UMBRA,${MINT.UMBRA},0.226145558588,510468.19,2026-12-08T19:29:45Z,${UMBRA_DAO},479110172,futarchy,1151772305381,260468191367,250000000000,`;

function withMarket(rows: string[]): string {
  const dir = mkdtempSync(join(tmpdir(), 'rt-market-'));
  cpSync(FIX, dir, { recursive: true });
  writeFileSync(join(dir, 'market.csv'), [HEADER, ...rows].join('\n') + '\n');
  return build(dir);
}

test('a company page shows the price at the scan time, the USDC in the pool and a Trade link to Jupiter', () => {
  const dist = withMarket([UMBRA_ROW, RNGR_ROW]);
  const html = read(dist, `company/${MINT.UMBRA}/index.html`);
  const text = visible(html);
  assert.match(text, /Price at scan 8 Dec 2026, 19:29 UTC ?: \$0\.2261 USDC in pool: \$520,936 Trade on Jupiter/);
  assert.match(html, /href="https:\/\/jup\.ag\/tokens\/PRVT6TB7uss3FrUd2D9xs2zqDBsa3GbMJMwCQsgmeta"/);
  // both figures open the DAO account they were read from
  assert.equal([...html.matchAll(new RegExp(`data-figure="account" href="https://explorer.solana.com/address/${UMBRA_DAO}"`, 'g'))].length >= 2, true);
  assert.match(html, /Exact: 0\.226145558588 USDC/);
  assert.match(html, /Exact: 520936\.380000 USDC/);
  assert.doesNotMatch(visible(html), /Pool liquidity|· a proposal is live/);
});

test('while a proposal is live the page says so and shows the USDC of spot + pass', () => {
  const text = visible(read(withMarket([LIVE_ROW]), `company/${MINT.UMBRA}/index.html`));
  assert.match(text, /USDC in pool: \$510,468 ?· a proposal is live/);
});

test('an empty pool says why there is no price, and offers no Trade link', () => {
  const dist = withMarket([UMBRA_ROW, RNGR_ROW]);
  const html = read(dist, `company/${MINT.RNGR}/index.html`);
  assert.match(visible(html), /Price at scan 8 Dec 2026, 19:29 UTC ?: no price · spot pool is empty/);
  assert.doesNotMatch(html, /jup\.ag/);
});

test('without market.csv (data from before this step) the pages show no market line and the build still passes', () => {
  const html = read(build(), `company/${MINT.UMBRA}/index.html`);
  assert.doesNotMatch(visible(html), /Price at scan/);
});

test('Jupiter is only a link: no script, form, fetch or embed on any page, and nothing in the collection code contacts it', () => {
  const dist = withMarket([UMBRA_ROW]);
  const html = read(dist, `company/${MINT.UMBRA}/index.html`);
  for (const m of html.matchAll(/jup\.ag/g)) {
    const before = html.slice(Math.max(0, (m.index ?? 0) - 60), m.index);
    assert.match(before, /href="https:\/\/$/, 'jup.ag appears outside an href');
  }
  assert.doesNotMatch(html, /<script[^>]*\bsrc=|<iframe|<form|fetch\(|XMLHttpRequest/);
  for (const f of ['scripts/market.mjs', 'scripts/decode.mjs', 'collector/decode.py']) assert.doesNotMatch(readFileSync(join(ROOT, f), 'utf8'), /jup\.ag/, f);
});

test('the data page set includes market.csv', () => {
  assert.match(read(withMarket([UMBRA_ROW]), 'data/market.csv'), /^ticker,mint,price_usdc/);
});

test('market.csv parser: exact decimals, empty means a reason is given, one row per mint', () => {
  const rows = parseMarket([HEADER, UMBRA_ROW, RNGR_ROW].join('\n') + '\n');
  assert.equal(rows[0]?.price, '0.226145558588');
  assert.equal(rows[0]?.poolUsdc, 520936380000n);
  assert.equal(rows[0]?.poolState, 'spot');
  assert.equal(rows[1]?.price, null);
  assert.throws(() => parseMarket([HEADER, UMBRA_ROW, UMBRA_ROW].join('\n') + '\n'), /appears twice/);
  assert.throws(() => parseMarket([HEADER, `UMBRA,${MINT.UMBRA},,,2026-12-08T19:29:45Z,${UMBRA_DAO},1,spot,0,0,,`].join('\n') + '\n'), /no price and no reason/);
  assert.throws(() => parseMarket([HEADER, `UMBRA,${MINT.UMBRA},0.2,5.00,2026-12-08T19:29:45Z,${UMBRA_DAO},1,spot,0,0,,`].join('\n') + '\n'), /12 places/);
  assert.throws(() => parseMarket([HEADER, `UMBRA,${MINT.UMBRA},0.226145558588,,2026-12-08T19:29:45Z,${UMBRA_DAO},1,spot,0,0,,`].join('\n') + '\n'), /both given or both empty/);
});

test('price shown with 4 significant digits, exact integer arithmetic', () => {
  assert.equal(fmtPrice('0.226145558588'), '$0.2261');
  assert.equal(fmtPrice('0.000029569512'), '$0.00002957');
  assert.equal(fmtPrice('0.725706087311'), '$0.7257');
  assert.equal(fmtPrice('12.345678000000'), '$12.35');
  assert.equal(fmtPrice('1.000000000000'), '$1');
  assert.equal(fmtPrice('0.999960000000'), '$1');
  assert.equal(fmtPrice('1234.560000000000'), '$1,235');
});
