// Item 11: the treasury classification, tested offline against real transactions stored as fixtures
// (recorded by scripts/test/record-classify.mjs). Each case must give exactly the row the live run published
// in the frozen site/test/fixtures/2026-11-16/treasury-flows.csv.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { approvedBy, indexProposals, makeClassifier } from '../classify.mjs';

const C = JSON.parse(readFileSync(new URL('../../constants.json', import.meta.url), 'utf8'));
const F = new URL('./fixtures/classify/', import.meta.url);
const read = (n) => JSON.parse(readFileSync(new URL(n, F), 'utf8'));
const cases = read('cases.json'), answers = read('rpc.json'), proposals = indexProposals(read('proposals.json'));

// An rpc that only answers from the stored fixtures: any other call fails the test, so nothing reaches the network.
const replay = async (method, params) => {
  const key = `${method} ${JSON.stringify(params)}`;
  if (!(key in answers)) throw new Error(`not in fixtures: ${key.slice(0, 120)}`);
  return structuredClone(answers[key]);
};
const classifier = () => makeClassifier({ rpc: replay, proposals, adminVoteWindowS: C.admin_vote_window_days * 86400 });

function publishedRow(signature) {
  const text = readFileSync(new URL('../../site/test/fixtures/2026-11-16/treasury-flows.csv', import.meta.url), 'utf8').replace(/\r/g, '');
  const [h, ...rows] = text.trim().split('\n');
  const cols = h.split(',');
  const line = rows.find((l) => l.includes(`,${signature},`));
  assert.ok(line, `no published row for ${signature}`);
  return Object.fromEntries(line.split(',').map((v, i) => [cols[i], v]));
}
const COLS = ['time_utc', 'usdc', 'class', 'approval', 'market_decision', 'decision_ref', 'prior_vote_number', 'prior_vote_address', 'prior_vote_finalize_signature', 'prior_vote_finalized_utc', 'counterparty', 'signature', 'instructions'];

test('the fixtures cover every class seen on the frozen data that has a real example', () => {
  assert.deepEqual(cases.map((c) => c.expect).sort(), ['admin_after_vote', 'inflow_other', 'launch_funding', 'market_approved', 'other_out', 'team_budget']);
  assert.equal(proposals.errors, 0);
});

for (const c of cases) {
  test(`${c.ticker} ${c.expect}: offline classification equals the published row`, async () => {
    const k = classifier();
    const tx = await k.getTx(c.signature);
    const m = await k.classify({ tx, ata: c.ata, multisig: c.multisig, dao: c.dao });
    assert.ok(m, 'the treasury balance moved');
    assert.deepEqual(m.problems, []);
    const got = k.flowColumns(m, tx, c.signature), want = publishedRow(c.signature);
    // The public RPC returned this transaction's logs cut short ("Log truncated"); the published row was read
    // through Helius with the full logs. Then the instructions seen must be the start of the published list.
    const truncated = tx.meta.logMessages.at(-1) === 'Log truncated';
    for (const col of COLS) {
      if (col === 'instructions' && truncated) assert.ok(want[col].startsWith(String(got[col]) + ' '), 'instructions: not the start of the published list');
      else assert.equal(String(got[col]), want[col], `${col}`);
    }
  });
}

test('the launch deposit names where the rest of the raise went, in exact base units', async () => {
  const c = cases.find((x) => x.expect === 'launch_funding');
  const k = classifier();
  const m = await k.classify({ tx: await k.getTx(c.signature), ata: c.ata, multisig: c.multisig, dao: c.dao });
  const t = readFileSync(new URL('../../site/test/fixtures/2026-11-16/treasury.csv', import.meta.url), 'utf8').replace(/\r/g, '').trim().split('\n');
  const cols = t[0].split(','), row = t.find((l) => l.startsWith(`${c.ticker},`)).split(',');
  const want = row[cols.indexOf('launch_other_recipients')];
  const micro = (v) => `${v / 1000000n}.${(v % 1000000n).toString().padStart(6, '0')}`;
  assert.equal(m.launchOthers.map((o) => `${o.owner}:${o.account}:${micro(o.amount)}`).join(' '), want);
});

// An admin instruction that calls Squads ProposalApprove, and one that only executes (as AdminExecuteMultisigProposal does).
const ADMIN_APPROVES = ['Program FUTARELBfJfQ8RDGhg1wdhddq1odMAJUePHFuBYfUxKq invoke [1]', 'Program log: Instruction: AdminApproveMultisigProposal', 'Program SQDS4ep65T869zMMBKyuUq6aD6EgTu8psMjkvj52pCf invoke [2]', 'Program log: Instruction: ProposalApprove', 'Program SQDS4ep65T869zMMBKyuUq6aD6EgTu8psMjkvj52pCf success', 'Program FUTARELBfJfQ8RDGhg1wdhddq1odMAJUePHFuBYfUxKq success'];
const ADMIN_EXECUTES = ['Program FUTARELBfJfQ8RDGhg1wdhddq1odMAJUePHFuBYfUxKq invoke [1]', 'Program log: Instruction: AdminExecuteMultisigProposal', 'Program SQDS4ep65T869zMMBKyuUq6aD6EgTu8psMjkvj52pCf invoke [2]', 'Program log: Instruction: VaultTransactionExecute', 'Program SQDS4ep65T869zMMBKyuUq6aD6EgTu8psMjkvj52pCf success', 'Program FUTARELBfJfQ8RDGhg1wdhddq1odMAJUePHFuBYfUxKq success'];

test('a market vote that the admin key only executed is still a market vote', async () => {
  // The real Umbra market-vote movement, with an admin execution added to its Squads proposal's history: executing
  // an approved proposal is not approving it, so it stays a market vote with no admin key.
  const c = cases.find((x) => x.expect === 'market_approved');
  const own = publishedRow(c.signature).approval.match(/proposal=(\w+)/)[1];
  const tampered = structuredClone(answers);
  const sigKey = Object.keys(tampered).find((x) => x.startsWith(`getSignaturesForAddress ["${own}"`));
  const lastSig = tampered[sigKey].find((s) => !s.err).signature; // newest first
  const txKey = Object.keys(tampered).find((x) => x.startsWith(`getTransaction ["${lastSig}"`));
  tampered[txKey].meta.logMessages = [...tampered[txKey].meta.logMessages, ...ADMIN_EXECUTES];
  const k = makeClassifier({ rpc: async (m, p) => { const key = `${m} ${JSON.stringify(p)}`; if (!(key in tampered)) throw new Error(`not in fixtures: ${key.slice(0, 120)}`); return structuredClone(tampered[key]); }, proposals, adminVoteWindowS: C.admin_vote_window_days * 86400 });
  const m = await k.classify({ tx: await k.getTx(c.signature), ata: c.ata, multisig: c.multisig, dao: c.dao });
  // the newest transaction of that history is the movement itself, so it now also says it was executed via the admin key
  assert.equal(m.cls, 'market_approved');
  assert.equal(m.approval, publishedRow(c.signature).approval.replace('market_approved ', 'market_approved (executed via admin key) '));
});

test('the approval path is the instruction that called ProposalApprove', () => {
  assert.deepEqual(approvedBy(ADMIN_APPROVES), ['futarchy:AdminApproveMultisigProposal']);
  assert.deepEqual(approvedBy(ADMIN_EXECUTES), []);
  const c = cases.find((x) => x.expect === 'market_approved');
  const k = Object.keys(answers).find((x) => x.startsWith(`getTransaction ["${c.finalize.signature}"`));
  assert.deepEqual(approvedBy(answers[k].meta.logMessages), ['futarchy:FinalizeProposal'], 'the real FinalizeProposal approved the market vote');
});

test('a market vote whose Squads proposal was approved by an admin key is not a market vote', async () => {
  // The real Umbra market-vote movement, with one stored transaction of its Squads proposal changed so that an admin
  // instruction also called Squads ProposalApprove: the classifier must then call it an admin-key movement, timed
  // against its own proposal.
  const c = cases.find((x) => x.expect === 'market_approved');
  const k0 = classifier();
  const tx = await k0.getTx(c.signature);
  const own = publishedRow(c.signature).approval.match(/proposal=(\w+)/)[1];
  const tampered = structuredClone(answers);
  const sigKey = Object.keys(tampered).find((x) => x.startsWith(`getSignaturesForAddress ["${own}"`));
  const firstSig = tampered[sigKey].find((s) => !s.err).signature;
  const txKey = Object.keys(tampered).find((x) => x.startsWith(`getTransaction ["${firstSig}"`));
  tampered[txKey].meta.logMessages = [...tampered[txKey].meta.logMessages, ...ADMIN_APPROVES];
  // The futarchy proposal's history has thousands of trades; the recorder stored only its FinalizeProposal
  // (a proposal is finalized once), so its history is served as that one real transaction.
  tampered[`getSignaturesForAddress ${JSON.stringify([c.finalize.proposal, { limit: 1000 }])}`] = [{ signature: c.finalize.signature, err: null }];
  const rpc = async (method, params) => {
    const key = `${method} ${JSON.stringify(params)}`;
    if (!(key in tampered)) throw new Error(`not in fixtures: ${key.slice(0, 120)}`);
    return structuredClone(tampered[key]);
  };
  const k = makeClassifier({ rpc, proposals, adminVoteWindowS: C.admin_vote_window_days * 86400 });
  const m = await k.classify({ tx, ata: c.ata, multisig: c.multisig, dao: c.dao });
  const row = publishedRow(c.signature);
  const futarchyProposal = row.decision_ref.split(' ')[1];
  assert.equal(c.finalize.proposal, futarchyProposal);
  const f = await k.finalizeOf(futarchyProposal);
  assert.equal(f?.signature, c.finalize.signature, 'the market vote has its FinalizeProposal');
  assert.equal(m.cls, f.time <= tx.blockTime ? 'admin_after_vote' : 'admin_vote_passed_after');
  assert.match(m.approval, /^admin_approved/);
  assert.equal(m.prior?.address, futarchyProposal);
  assert.equal(m.prior?.finalize_signature, f.signature);
});

// Item 8: the transactions that changed a team-budget limit, replayed from stored answers
// (recorded by scripts/test/record-limit-changes.mjs, which also wrote the fixture column).
const limits = read('limits.json');
for (const [label, want] of Object.entries(limits)) {
  test(`${label}: the limit changes read offline equal the fixture column`, async () => {
    const rpc = async (method, params) => {
      const key = `${method} ${JSON.stringify(params)}`;
      if (!(key in want.answers)) throw new Error(`not in fixtures: ${key.slice(0, 120)}`);
      return structuredClone(want.answers[key]);
    };
    const k = makeClassifier({ rpc, proposals: indexProposals([]), adminVoteWindowS: 0 });
    const ch = await k.spendingLimitChanges({ account: want.account, dao: want.dao, multisig: want.multisig, launchSignature: want.launch_signature, skip: new Set(want.skip) });
    const micro = (v) => `${v / 1000000n}.${(v % 1000000n).toString().padStart(6, '0')}`;
    assert.equal(ch.map((c) => `${c.time}|${c.signature}|${c.path}|${c.action}|${c.amount === null ? '' : micro(c.amount)}|${c.period}`).join(' '), want.expect);
    const t = readFileSync(new URL('../../site/test/fixtures/2026-11-16/treasury.csv', import.meta.url), 'utf8').replace(/\r/g, '').trim().split('\n');
    assert.ok(t.find((l) => l.startsWith(`${label},`)).endsWith(`,${want.expect}`), 'the fixture column is what the chain gives');
  });
}
test('the stored limit changes cover both approval paths and a removal', () => {
  const all = Object.values(limits).map((x) => x.expect).join(' ');
  for (const s of ['|admin|set|', '|proposal|set|', '|admin|removed||']) assert.ok(all.includes(s), s);
});

// 25 Dec 2026: one v1 transaction in PREDICT's treasury answered -32015 ("Transaction version (1) is not supported") and the
// site was not published for two days. Every read of a transaction must accept version 1.
test('every getTransaction call accepts version 1 transactions', async () => {
  for (const f of ['../classify.mjs', '../../site/src/chain-check.ts']) {
    const calls = readFileSync(new URL(f, import.meta.url), 'utf8').split('\n').filter((l) => /rpc(<[^(]*>)?\('getTransaction'/.test(l));
    assert.ok(calls.length > 0, f);
    for (const l of calls) assert.match(l, /maxSupportedTransactionVersion: 1\b/, `${f}: ${l.trim()}`);
  }
});

test('a v1 transaction (every account inline, no lookup tables) is classified like any other', async () => {
  const c = cases.find((x) => x.expect === 'team_budget'), k = classifier();
  const tx = await k.getTx(c.signature);
  const want = k.flowColumns(await k.classify({ tx, ata: c.ata, multisig: c.multisig, dao: c.dao }), tx, c.signature);
  const v1 = structuredClone(tx);
  v1.version = 1;
  delete v1.meta.loadedAddresses;
  delete v1.transaction.message.addressTableLookups;
  assert.deepEqual(k.flowColumns(await k.classify({ tx: v1, ata: c.ata, multisig: c.multisig, dao: c.dao }), v1, c.signature), want);
});
