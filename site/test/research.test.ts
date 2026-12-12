// Asked -> Done and the Research file: AI text is shown only beside the facts it was written from, every value in it is a link
// to a cited fact, Done comes from code, and without AI text only the facts are shown.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { unsourcedDigits } from '../src/check-html.ts';
import type { Ctx } from '../src/layout.ts';
import { askedDoneSection, methodologyAi, renderAiText, researchFileSection, type Fact, type Research } from '../src/research.ts';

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

// g5d: a fact the model was never given (it changes at every scan). The site shows it; AI text may not cite it.
const market = { ...fact('RNGR.market', 'market', ['$0.2262', '$520,946.00'], 'https://explorer.solana.com/address/D', 'At the scan of 2026-12-11 the price was $0.2262 and the pool held $520,946.00 USDC.'), for_model: false };

const research = (hash: string, aiHash: string, extra: readonly Fact[] = []): Research => ({
  proposals: [{ id: 'RNGR-4', ticker: 'RNGR', number: 4, proposal: 'P', state: 'Passed', label: 'admin_move_in_time_window', done_text: 'an admin-key movement after the vote; the chain does not link it to this proposal', vault_transaction: 'V', ask_mint: [], ask_amount: [], done_usdc: '', done_signatures: [], memo: 'Approve the liquidation of Ranger.', hash, facts: [fact('RNGR-4.state', 'state', ['RNGR-4', 'RNGR']), fact('RNGR-4.memo', 'memo', [])] }],
  companies: [{ mint: 'M', symbol: 'RNGR', name: 'Ranger Finance (RNGR)', hash, facts: [raise, admin, ...extra] }],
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
  assert.match(html, /The AI text for these facts has not been written yet, so only the facts are shown\./);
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

test('a new price does not hide the AI text: the facts not given to the model are listed apart', () => {
  const html = researchFileSection(ctx, 'M', research('h1', 'h1', [market]));
  assert.match(html, /Written by <a[^>]*>Claude Haiku 5\.5<\/a>/);                      // the text is still shown
  assert.match(html, /<summary>The facts this file was written from<\/summary>/);
  assert.match(html, /Not given to the model, because they change at every scan[^<]*<\/p><ul[^>]*><li[^>]*>[^<]*<a[^>]*>At the scan of 2026-12-11/);
  assert.ok(html.indexOf('Not given to the model') > html.indexOf('raised $8,000,000.00'));  // the written-from list comes first
  assert.deepEqual(unsourcedDigits(main(html)), []);
});

test('AI text that cites a fact the model was never given is not shown', () => {
  const r = research('h1', 'h1', [market]);
  const withMarket: Research = { ...r, ai: { ...r.ai, companies: { M: { ...r.ai.companies.M!, output: { report: [{ text: 'The price was $0.2262.', facts: ['RNGR.market'] }], questions: [] } } } } };
  const html = researchFileSection(ctx, 'M', withMarket);
  assert.doesNotMatch(html, /The price was/);
  assert.match(html, /No AI text passed the checks for this company yet, so only the facts are shown\./);
  assert.deepEqual(unsourcedDigits(main(html)), []);
});

// g5e: two different reasons for no AI text, and the page must not give the first as the reason for the second.
// (a) there IS an entry for exactly these facts and nothing in it passed; (b) there is NO entry for these facts, because they
// changed and the AI has not been run over them again. Before this, (b) said "No AI text passed the checks", which is untrue.
test('nothing passed the checks: the research file and the Asked -> Done row say so', () => {
  const r = research('h1', 'h1');
  const nothing: Research = { ...r, ai: {
    proposals: { 'RNGR-4': { ...r.ai.proposals['RNGR-4']!, output: { line: null, memo_quote: null } } },
    companies: { M: { ...r.ai.companies.M!, output: { report: [], questions: [] } } },
  } };
  const file = researchFileSection(ctx, 'M', nothing);
  assert.match(file, /No AI text passed the checks for this company yet, so only the facts are shown\./);
  assert.doesNotMatch(file, /has not been written yet/);
  const row = askedDoneSection(ctx, 'RNGR', nothing, new Map());
  assert.match(row, /No AI text passed the checks for this proposal yet, so only the facts are shown\./);
  assert.doesNotMatch(row, /has not been written yet/);
  assert.deepEqual(unsourcedDigits(main(file + row)), []);
});

test('the facts changed and the AI has not run again: both places say that, not that the checks failed', () => {
  const stale = research('h2', 'h1');                 // the items' hash is h2, the stored text was written from h1
  const file = researchFileSection(ctx, 'M', stale);
  assert.match(file, /The AI text for these facts has not been written yet, so only the facts are shown\./);
  assert.doesNotMatch(file, /passed the checks/);
  const row = askedDoneSection(ctx, 'RNGR', stale, new Map());
  assert.match(row, /The AI text for these facts has not been written yet, so only the facts are shown\./);
  assert.doesNotMatch(row, /passed the checks/);
  assert.deepEqual(unsourcedDigits(main(file + row)), []);
});

// g5f: a third reason, found in the review of PR #50. The entry is for exactly these facts, but the request itself failed (an
// API error, or an answer that could not be parsed), so no text was ever checked. Saying "No AI text passed the checks" there
// blames the model for text that never came back.
test('the request failed: the page says so, not that the checks failed', () => {
  const r = research('h1', 'h1');
  const failed: Research = { ...r, ai: {
    proposals: { 'RNGR-4': { ...r.ai.proposals['RNGR-4']!, error: 'stop_reason max_tokens', output: null } },
    companies: { M: { ...r.ai.companies.M!, error: 'parse: no JSON object in the answer', output: null } },
  } };
  const file = researchFileSection(ctx, 'M', failed);
  assert.match(file, /The AI text for these facts could not be written \(the request failed\), so only the facts are shown\./);
  assert.doesNotMatch(file, /passed the checks/);
  assert.doesNotMatch(file, /has not been written yet/);
  const row = askedDoneSection(ctx, 'RNGR', failed, new Map());
  assert.match(row, /The AI text for these facts could not be written \(the request failed\), so only the facts are shown\./);
  assert.doesNotMatch(row, /passed the checks/);
  assert.doesNotMatch(row, /has not been written yet/);
  assert.deepEqual(unsourcedDigits(main(file + row)), []);
  // the error message itself is never put on the page
  assert.doesNotMatch(file + row, /max_tokens|no JSON object/);
});

test('a failed request for OTHER facts still says the text has not been written yet', () => {
  const r = research('h2', 'h1');                     // the items' hash is h2, the failed entry was for h1
  const stale: Research = { ...r, ai: {
    proposals: { 'RNGR-4': { ...r.ai.proposals['RNGR-4']!, error: 'stop_reason max_tokens', output: null } },
    companies: { M: { ...r.ai.companies.M!, error: 'stop_reason max_tokens', output: null } },
  } };
  assert.match(researchFileSection(ctx, 'M', stale), /has not been written yet/);
  assert.match(askedDoneSection(ctx, 'RNGR', stale, new Map()), /has not been written yet/);
});

test('no AI entry at all says the text has not been written yet', () => {
  const none: Research = { ...research('h1', 'h1'), ai: { proposals: {}, companies: {} } };
  assert.match(researchFileSection(ctx, 'M', none), /has not been written yet/);
  assert.match(askedDoneSection(ctx, 'RNGR', none, new Map()), /has not been written yet/);
});

// g5g/g5h: the methodology must say exactly what the code refuses -- no more and no less (the reviews of PR #51 and PR #52 found
// the page claiming more than collector/summaries.py checks, and not naming its exceptions).
test('the methodology names every word the limit rule refuses, its scope, its exceptions, and that it is a list of words', () => {
  const html = methodologyAi(ctx);
  for (const w of ['changed', 'increased', 'decreased', 'reduced', 'lowered', 'adjusted', 'revised', 'doubled', 'cut', 'moved', 'rose',
                   'grew', 'higher', 'updated', 'modified', 'lifted', 'reset', 'amended', 'up from', 'no longer', 'originally',
                   'initially', 'used to', 'raised', 'now', 'currently', 'unchanged', 'stayed', 'remained', 'never',
                   'stepped', 'scaled', 'ramped']) {
    assert.ok(html.includes(w), `the methodology does not name "${w}"`);
  }
  assert.match(html, /no change to the limit has been recorded since launch/);
  assert.match(html, /whole signature history of the limit account/);
  // the gate: the fact cited (whatever the limit is called), or another fact and the word "limit"
  assert.match(html, /every sentence or question that cites it, whatever it calls the limit/);
  assert.match(html, /cites another fact but has the word "limit" in it/);
  // the exceptions, each named, and the one that is NOT an exception any more
  assert.match(html, /the fact's own words "no change to the limit has been recorded" \(no other "no change" or "any\s+change"/);
  for (const e of ['"what ... changed"', '"the treasury now holds ..."', '"a lower amount than"', '"moved through"',
                   '"the team raised" and then the amount']) {
    assert.ok(html.includes(e), `the methodology does not name the exception ${e}`);
  }
  assert.match(html, /This is a list of words, not an understanding of the sentence/);
  assert.match(html, /can miss a way nobody has written yet/);
  assert.doesNotMatch(html, /within 6 words/);
  assert.match(html, /date and approval path of the last recorded change/);
  for (const c of ['an audit', 'a milestone', 'a roadmap', 'a KPI', 'a partnership']) assert.ok(html.includes(c), c);
  // and it no longer claims that NO code checks what a question may ask about
  assert.doesNotMatch(html, /code does not check them/);
});
