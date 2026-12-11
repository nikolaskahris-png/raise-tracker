// Asked -> Done and the Research file: AI text is shown only beside the facts it was written from, every value in it is a link
// to a cited fact, Done comes from code, and without AI text only the facts are shown.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { unsourcedDigits } from '../src/check-html.ts';
import type { Ctx } from '../src/layout.ts';
import { askedDoneSection, renderAiText, researchFileSection, type Fact, type Research } from '../src/research.ts';

const ctx: Ctx = { base: '/', scanAt: new Date('2026-12-10T21:45:00Z'), scanSlot: 1, builtAt: new Date('2026-12-10T22:00:00Z'), siteTrigger: null, scanTrigger: null, lastScan: null, commit: null, repo: 'x/y' };
const fact = (id: string, kind: string, values: string[], url = 'https://explorer.solana.com/address/A', text = 't'): Fact => ({ id, kind, text, display_values: values, url });

const admin = fact('RNGR.admin_after_vote', 'admin_move_in_time_window', ['$5,047,249.68', '$5.05M'], 'site:company/M/', 'USDC moved by an admin key after a vote passed: $5,047,249.68 in all.');
const raise = fact('RNGR.raise', 'raise', ['RNGR', '$8M'], 'https://explorer.solana.com/address/L', 'Ranger Finance (RNGR) raised $8,000,000.00.');
const byId = new Map([admin, raise].map((f) => [f.id, f]));
const main = (html: string) => `<main>${html}</main>`;

test('every value of a cited fact becomes a link to that fact; the HTML passes the digit check', () => {
  const html = renderAiText(ctx, 'RNGR raised $8M; an admin key moved $5.05M, not linked to a proposal.', ['RNGR.raise', 'RNGR.admin_after_vote'], byId);
  assert.ok(html);
  assert.match(html, /<a class="fig" data-figure="fact" href="https:\/\/explorer.solana.com\/address\/L"[^>]*>\$8M<\/a>/);
  assert.match(html, /href="\/company\/M\/"[^>]*>\$5.05M<\/a>/); // a page of this site becomes a relative link
  assert.deepEqual(unsourcedDigits(main(html)), []);
});

test('a digit outside the cited values means the text is not shown', () => {
  assert.equal(renderAiText(ctx, 'RNGR raised $8.1M.', ['RNGR.raise'], byId), null);
  assert.equal(renderAiText(ctx, 'RNGR raised $8M in 2026.', ['RNGR.raise'], byId), null);
  assert.equal(renderAiText(ctx, 'RNGR raised $8M.', ['RNGR.nope'], byId), null); // a fact id that does not exist
});

const research = (hash: string, aiHash: string): Research => ({
  proposals: [{ id: 'RNGR-4', ticker: 'RNGR', number: 4, proposal: 'P', state: 'Passed', label: 'admin_move_in_time_window', done_text: 'an admin-key movement after the vote; the chain does not link it to this proposal', vault_transaction: 'V', ask_mint: [], ask_amount: [], done_usdc: '', done_signatures: [], memo: 'Approve the liquidation of Ranger.', hash, facts: [fact('RNGR-4.state', 'state', ['RNGR-4', 'RNGR']), fact('RNGR-4.memo', 'memo', [])] }],
  companies: [{ mint: 'M', symbol: 'RNGR', name: 'Ranger Finance (RNGR)', hash, facts: [raise, admin] }],
  ai: {
    proposals: { 'RNGR-4': { hash: aiHash, model: 'claude-haiku-5-5', written_utc: '2026-12-11T10:00:00+00:00', output: { line: { text: 'RNGR-4 asks holders to approve the liquidation of Ranger.', facts: ['RNGR-4.state'] }, memo_quote: 'Approve the liquidation of Ranger.' } } },
    companies: { M: { hash: aiHash, model: 'claude-haiku-5-5', written_utc: '2026-12-11T10:00:00+00:00', output: { report: [{ text: 'RNGR raised $8M.', facts: ['RNGR.raise'] }], questions: [{ text: 'What was the $8M used for?', facts: ['RNGR.raise'] }, { text: 'Who holds the code?', facts: ['RNGR.raise'] }, { text: 'Who signs for the DAO?', facts: ['RNGR.raise'] }] } } },
  },
});

test('the research file shows AI text with its facts\' links and the notice, and passes the digit check', () => {
  const html = researchFileSection(ctx, 'M', research('h1', 'h1'));
  assert.match(html, />RNGR<\/a> raised <a class="fig"[^>]*>\$8M<\/a>/);
  assert.match(html, /Questions an investor could ask the team/);
  assert.match(html, /Written by <a[^>]*>Claude Haiku 5\.5<\/a> on <time[^>]*>11 Dec 2026<\/time> from the facts linked; its values are checked by code against them \(<a href="\/methodology\/#ai">what is checked<\/a>\); no opinion\./);
  assert.match(html, /raise ↗/); // the links after a sentence, put by code from its fact ids
  assert.deepEqual(unsourcedDigits(main(html)), []);
});

test('AI text written from other facts (another hash) is not shown: only the facts', () => {
  const html = researchFileSection(ctx, 'M', research('h2', 'h1'));
  assert.doesNotMatch(html, /Written by/);
  assert.match(html, /only the facts are shown/);
  assert.match(html, /<details[^>]* open>/);
  assert.match(html, /Ranger Finance \(RNGR\) raised \$8,000,000\.00\./);
  assert.deepEqual(unsourcedDigits(main(html)), []);
  assert.doesNotMatch(askedDoneSection(ctx, 'RNGR', research('h2', 'h1'), new Map()), /asks holders to approve/);
});

test('Asked -> Done: Done is the fixed text from the facts file, the AI line and the memo quote are shown, digits are sourced', () => {
  const html = askedDoneSection(ctx, 'RNGR', research('h1', 'h1'), new Map());
  assert.match(html, /id="asked-done"/);
  assert.match(html, /the chain does not link it to this proposal/);
  assert.match(html, />RNGR-4<\/a> asks holders to approve the liquidation of Ranger\./);
  assert.match(html, /“Approve the liquidation of Ranger\.”/);
  assert.match(html, /no transfer read/);
  assert.deepEqual(unsourcedDigits(main(html)), []);
  assert.equal(askedDoneSection(ctx, 'OTHER', research('h1', 'h1'), new Map()), '');
});
