// The spot pool of a real DAO account (Umbra), decoded and priced, against the price Jupiter showed when the fixture was taken.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { USDC, decodeDaoSpotPool, spotMarket } from '../decode.mjs';

const raw = Buffer.from(readFileSync(new URL('./fixtures/umbra_dao_2026-12-08.b64', import.meta.url), 'utf8').trim(), 'base64');

test('Umbra DAO account of 2026-12-08 19:27:35 UTC (slot 479109569): spot pool reserves', () => {
  const p = decodeDaoSpotPool(raw);
  assert.equal(p.pool_state, 'spot');
  assert.deepEqual([p.quote_reserves, p.base_reserves], [520936382733n, 2303544610761n]);
  assert.deepEqual([p.quote_protocol_fee_balance, p.base_protocol_fee_balance], [1985287700n, 11533082126n]);
});

test('price is within 1% of Jupiter (lite-api.jup.ag/price/v3, 2026-12-08 19:27:37 UTC: usdPrice 0.2255674304530777); liquidity is 2x the USDC reserve', () => {
  const m = spotMarket(decodeDaoSpotPool(raw), 6); // Umbra token: 6 decimals (raises.csv token_decimals)
  assert.ok(m);
  const jupiter = 0.2255674304530777;
  assert.ok(Math.abs(Number(m.price_usdc) - jupiter) / jupiter < 0.01, m.price_usdc);
  assert.equal(m.price_usdc, '0.226145558588');
  assert.equal(m.liquidity_usdc, '1041872.76');
});

test('the pool belongs to the Umbra token and USDC; an account that is not a Dao is refused (tests/test_decode.py pins the same reserves)', () => {
  const p = decodeDaoSpotPool(raw);
  assert.equal(p.base_mint, 'PRVT6TB7uss3FrUd2D9xs2zqDBsa3GbMJMwCQsgmeta');
  assert.equal(p.quote_mint, USDC);
  assert.throws(() => decodeDaoSpotPool(Buffer.alloc(200)), /not a Dao account/);
});

test('an empty pool has no price; decimals are respected', () => {
  assert.equal(spotMarket({ quote_reserves: 0n, base_reserves: 5n }, 6), null);
  assert.equal(spotMarket({ quote_reserves: 1_000_000n, base_reserves: 1_000_000_000n }, 9).price_usdc, '1.000000000000');
  assert.equal(spotMarket({ quote_reserves: 1_000_000n, base_reserves: 1_000_000n }, 6).liquidity_usdc, '2.00');
});
