// Token price and USDC in the pool of every company, read from its DAO account onchain (no third-party price source).
// Reads data/raises.json (written by scan.mjs). Needs env HELIUS_API_KEY (or RPC_URL). Writes data/market.csv, one row per company.
//
// Source: the futarchy `Dao` account we already read (its pools). Method: github.com/metaDAOproject/futarchy-external-api (MIT),
// src/services/priceService.ts. price_usdc = spot quote_reserves / base_reserves, decimal-adjusted; pool_usdc = the USDC in the pool, 1x:
// the spot pool's USDC reserve, plus the pass pool's while a proposal is live (pool_state futarchy: half of the spot reserves sit in the pass/fail pools).
// A DAO whose spot pool is empty, or whose quote token is not USDC, gets no price.
import { readFileSync, writeFileSync } from 'node:fs';
import { USDC, decodeDaoPools, poolMarket } from './decode.mjs';
import { makeRpc } from './rpc.mjs';
import { FUTARCHY } from './classify.mjs';

const C = JSON.parse(readFileSync(new URL('../constants.json', import.meta.url), 'utf8'));
const KEY = process.env.HELIUS_API_KEY;
// RPC_URL (any public RPC) lets this step run by hand without the key; the workflow uses the Helius secret.
const RPC = process.env.RPC_URL || (KEY ? `https://mainnet.helius-rpc.com/?api-key=${KEY}` : '');
if (!RPC) { console.error('HELIUS_API_KEY (or RPC_URL) is not set'); process.exit(1); }
const { rpc } = makeRpc(RPC);

// The same companies as treasury.mjs: completed real raises with a DAO.
const raises = JSON.parse(readFileSync('data/raises.json', 'utf8')).rows
  .filter(r => r.decoded === 'yes' && r.state === 'Complete' && Number(r.minimum_raise_usd) >= C.min_real_raise_usd && r.dao_vault && r.dao);

const rows = [];
for (let i = 0; i < raises.length; i += 100) {
  const batch = raises.slice(i, i + 100);
  const scannedAt = new Date().toISOString().replace(/\.\d{3}Z$/, 'Z');
  const res = await rpc('getMultipleAccounts', [batch.map(r => r.dao), { encoding: 'base64', commitment: 'confirmed' }]);
  batch.forEach((r, j) => {
    const row = { ticker: r.metadata_symbol || r.base_mint.slice(0, 8), mint: r.base_mint, price_usdc: '', pool_usdc: '', scanned_at: scannedAt, dao: r.dao, slot: res.context.slot, pool_state: '', base_reserves_raw: '', quote_reserves_raw: '', pass_quote_reserves_raw: '', note: '' };
    rows.push(row);
    const acct = res.value[j];
    if (!acct) { row.note = 'DAO account not found'; return; }
    if (acct.owner !== FUTARCHY) { row.note = `DAO account owned by ${acct.owner}, not the futarchy program`; return; }
    try {
      const p = decodeDaoPools(Buffer.from(acct.data[0], 'base64'));
      row.pool_state = p.pool_state; row.base_reserves_raw = p.spot.base_reserves.toString(); row.quote_reserves_raw = p.spot.quote_reserves.toString();
      row.pass_quote_reserves_raw = p.pass ? p.pass.quote_reserves.toString() : '';
      if (p.base_mint !== r.base_mint) { row.note = `DAO pool names another base mint ${p.base_mint}`; return; }
      if (p.quote_mint !== USDC) { row.note = `quote token is ${p.quote_mint}, not USDC: no USD price`; return; }
      const d = Number(r.token_decimals);
      if (r.token_decimals === '' || !Number.isInteger(d)) { row.note = 'token decimals not read'; return; }
      const m = poolMarket(p, d);
      if (!m) { row.note = 'spot pool is empty (a reserve is zero)'; return; }
      row.price_usdc = m.price_usdc; row.pool_usdc = m.pool_usdc;
    } catch (e) { row.note = `decode failed: ${e.message}`; }
  });
}

const esc = s => { s = String(s ?? ''); return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s; };
const cols = ['ticker', 'mint', 'price_usdc', 'pool_usdc', 'scanned_at', 'dao', 'slot', 'pool_state', 'base_reserves_raw', 'quote_reserves_raw', 'pass_quote_reserves_raw', 'note'];
writeFileSync('data/market.csv', [cols.join(',')].concat(rows.map(r => cols.map(c => esc(r[c])).join(','))).join('\n') + '\n');
console.log(`market: ${rows.length} companies, ${rows.filter(r => r.price_usdc).length} with a price`);
for (const r of rows.filter(r => r.note)) console.log(`- ${r.ticker}: ${r.note}`);
