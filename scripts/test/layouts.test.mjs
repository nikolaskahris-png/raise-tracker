// decode.mjs reads every launchpad version's Launch account in exactly the field order of the published layout,
// recorded (names and line numbers only) in scripts/layouts/launch.json at a fixed commit of metaDAOproject/programs.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { decodeLaunch } from '../decode.mjs';

const here = dirname(fileURLToPath(import.meta.url));
const manifest = JSON.parse(readFileSync(join(here, '..', 'layouts', 'launch.json'), 'utf8'));

test('the manifest is pinned to a full commit', () => {
  assert.match(manifest.commit, /^[0-9a-f]{40}$/);
  for (const v of ['v06', 'v07', 'v08']) assert.ok(manifest.versions[v].fields.length > 20, v);
});

for (const v of ['v06', 'v07', 'v08']) {
  test(`${v}: the decoder reads the published fields, in order`, () => {
    // An all-zero account decodes for every version (None options, empty vec, false bools, state 0), so the order of
    // the fields the decoder fills can be compared even for v0.8, which has no account onchain yet.
    const d = decodeLaunch(new Uint8Array(2000), v);
    const read = Object.keys(d).filter((k) => k !== 'version' && !k.startsWith('_'));
    assert.deepEqual(read, manifest.versions[v].fields.map((f) => f.name));
  });
}

test('the real Umbra account (v0.6) still decodes with the pinned layout', () => {
  const raw = Buffer.from(readFileSync(join(here, 'fixtures', 'umbra_launch.b64'), 'utf8').trim(), 'base64');
  const d = decodeLaunch(new Uint8Array(raw), 'v06');
  // the account is allocated larger than its fields (697 bytes); everything after the last field must be zero
  assert.ok(d._bytes_used <= raw.length);
  assert.equal(d._trailing_nonzero, false);
  assert.equal(d.final_raise_amount, 3_000_000_000_000n);
});

// MetaDAO added damm_v2_liquidity_token_amount to v0.7 on 4 Dec 2026 (metaDAOproject/programs#509) and resized every
// v0.7 Launch from 785 to 793 bytes on 5 Dec. Without the field every v0.7 row failed "trailing_bytes" and the site
// stopped publishing (5-6 Dec 2026). Real accounts from data/2026/12: the same launch before and after the resize, and
// a new launch that chose the large Meteora amount.
const fixture = (name) => new Uint8Array(Buffer.from(readFileSync(join(here, 'fixtures', name), 'utf8').trim(), 'base64'));
test('v0.7 before the resize (785 bytes): no Meteora field, nothing left over', () => {
  const raw = fixture('v07_launch_785.b64');
  assert.equal(raw.length, 785);
  const d = decodeLaunch(raw, 'v07');
  assert.equal(d.damm_v2_liquidity_token_amount, null);
  assert.equal(d._trailing_nonzero, false);
});
test('v0.7 after the resize (793 bytes): MetaDAO wrote the default 900,000 tokens, nothing left over', () => {
  const raw = fixture('v07_launch_793.b64');
  assert.equal(raw.length, 793);
  const d = decodeLaunch(raw, 'v07');
  assert.equal(d.damm_v2_liquidity_token_amount, 900_000_000_000n);
  assert.equal(d._trailing_nonzero, false);
});
test('v0.7 launch with the large Meteora amount (3,000,000 tokens)', () => {
  const d = decodeLaunch(fixture('v07_launch_793_large.b64'), 'v07');
  assert.equal(d.damm_v2_liquidity_token_amount, 3_000_000_000_000n);
  assert.equal(d._trailing_nonzero, false);
});
