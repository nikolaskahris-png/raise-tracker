// The spot pool of a real DAO account (Umbra), decoded and priced, against the price Jupiter showed when the fixture was taken.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { USDC, decodeDaoPools, poolMarket } from '../decode.mjs';

const raw = Buffer.from(readFileSync(new URL('./fixtures/umbra_dao_2026-12-08.b64', import.meta.url), 'utf8').trim(), 'base64');

test('Umbra DAO account of 2026-12-08 19:27:35 UTC (slot 479109569): spot pool reserves', () => {
  const p = decodeDaoPools(raw);
  assert.equal(p.pool_state, 'spot');
  assert.deepEqual([p.spot.quote_reserves, p.spot.base_reserves], [520936382733n, 2303544610761n]);
  assert.deepEqual([p.spot.quote_protocol_fee_balance, p.spot.base_protocol_fee_balance], [1985287700n, 11533082126n]);
  assert.equal(p.pass, null); assert.equal(p.fail, null);
});

test('price is within 1% of Jupiter (lite-api.jup.ag/price/v3, 2026-12-08 19:27:37 UTC: usdPrice 0.2255674304530777); USDC in the pool is 1x the USDC reserve', () => {
  const m = poolMarket(decodeDaoPools(raw), 6); // Umbra token: 6 decimals (raises.csv token_decimals)
  assert.ok(m);
  const jupiter = 0.2255674304530777;
  assert.ok(Math.abs(Number(m.price_usdc) - jupiter) / jupiter < 0.01, m.price_usdc);
  assert.equal(m.price_usdc, '0.226145558588');
  assert.equal(m.pool_usdc, '520936.38');
});

test('the pool belongs to the Umbra token and USDC; an account that is not a Dao is refused (tests/test_decode.py pins the same reserves)', () => {
  const p = decodeDaoPools(raw);
  assert.equal(p.base_mint, 'PRVT6TB7uss3FrUd2D9xs2zqDBsa3GbMJMwCQsgmeta');
  assert.equal(p.quote_mint, USDC);
  assert.throws(() => decodeDaoPools(Buffer.alloc(200)), /not a Dao account/);
});

test('an empty pool has no price; decimals are respected', () => {
  const pool = (quote_reserves, base_reserves) => ({ quote_reserves, base_reserves, quote_protocol_fee_balance: 0n, base_protocol_fee_balance: 0n });
  assert.equal(poolMarket({ spot: pool(0n, 5n), pass: null }, 6), null);
  assert.equal(poolMarket({ spot: pool(1_000_000n, 1_000_000_000n), pass: null }, 9).price_usdc, '1.000000000000');
  assert.equal(poolMarket({ spot: pool(1_000_000n, 1_000_000n), pass: null }, 6).pool_usdc, '1.00');
});

// The same synthetic account as tests/test_decode.py synthetic_futarchy_dao(): the real Umbra bytes with the PoolState rewritten as tag 1,
// Futarchy { spot, pass, fail }. Spot keeps half the reserves (launch_proposal.rs lines 161-186); pass and fail differ on purpose.
function syntheticFutarchyDao() {
  const poolLen = 100 + 32;
  const oracle = raw.subarray(9, 9 + 100);
  const mk = (a, b, c, d) => { const x = Buffer.alloc(32); [a, b, c, d].forEach((v, i) => x.writeBigUInt64LE(v, i * 8)); return Buffer.concat([oracle, x]); };
  const spot = mk(520936382733n - 520936382733n / 2n, 2303544610761n - 2303544610761n / 2n, 1985287700n, 11533082126n);
  const pass = mk(250_000_000_000n, 1_200_000_000_000n, 7n, 8n);
  const fail = mk(270_000_000_000n, 1_100_000_000_000n, 9n, 10n);
  return Buffer.concat([raw.subarray(0, 8), Buffer.from([1]), spot, pass, fail, raw.subarray(9 + poolLen)]);
}

test('a Dao in the futarchy state (a proposal is live): the pass pool is read and counted; price from the spot pool; same values as tests/test_decode.py', () => {
  const p = decodeDaoPools(syntheticFutarchyDao());
  assert.equal(p.pool_state, 'futarchy');
  assert.deepEqual(p.spot, { quote_reserves: 260468191367n, base_reserves: 1151772305381n, quote_protocol_fee_balance: 1985287700n, base_protocol_fee_balance: 11533082126n });
  assert.deepEqual(p.pass, { quote_reserves: 250_000_000_000n, base_reserves: 1_200_000_000_000n, quote_protocol_fee_balance: 7n, base_protocol_fee_balance: 8n });
  assert.equal(p.fail.quote_reserves, 270_000_000_000n);
  assert.equal(p.base_mint, 'PRVT6TB7uss3FrUd2D9xs2zqDBsa3GbMJMwCQsgmeta'); // the walk moved past all three pools
  assert.equal(p.quote_mint, USDC);
  const m = poolMarket(p, 6);
  assert.equal(m.pool_usdc, '510468.19');         // spot 260468.191367 + pass 250000 USDC: not 2x spot, not spot alone, not fail
  assert.equal(m.price_usdc, '0.226145558588');    // from the spot pool only; Python pins 0.226145558588 on the same bytes
});

test('a truncated futarchy account is refused, not misread', () => {
  assert.throws(() => decodeDaoPools(syntheticFutarchyDao().subarray(0, 9 + 132 * 3 + 16 + 63)), /too short/);
});
