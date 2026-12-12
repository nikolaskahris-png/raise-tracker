// "Asked -> Done" and the "Research file", from data/facts.json (facts made by code, collector/facts.py) and
// registry/ai-summaries.json (text by Claude Haiku 5.5 that passed the code checks of collector/summaries.py).
// The site shows AI text only beside the facts it was written from (same hash), and only if every digit in it sits inside a
// value of a fact it cites: those values become links to the fact's source. Otherwise only the facts are shown.
import { existsSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { esc } from './fig.ts';
import { url, type Ctx } from './layout.ts';

export const SITE_URL = 'site:'; // collector/facts.py writes a page of this site as site:<path>
export const MODEL_NAME = 'Claude Haiku 5.5';
/** The model's name holds digits, so it is shown as a link: to the methodology section that says what the model does here. */
export const modelLink = (ctx: Ctx): string => `<a class="fig" data-figure="fact" href="${url(ctx, 'methodology/#ai')}" title="What the model does on this site, and how code checks it">${MODEL_NAME}</a>`;

/** `for_model: false` = a fact the site shows but the model was never given (the price, the pool, the slot of a balance, the
 * months since the raise: they change at every scan). Only the others can be cited by AI text, and only they make its hash. */
export type Fact = { readonly id: string; readonly kind: string; readonly text: string; readonly display_values: readonly string[]; readonly url: string; readonly for_model?: boolean };
export const givenToModel = (f: Fact): boolean => f.for_model !== false;
export type ProposalFacts = {
  readonly id: string; readonly ticker: string; readonly number: number; readonly proposal: string; readonly state: string;
  readonly label: string; readonly done_text: string; readonly vault_transaction: string; readonly ask_mint: readonly string[];
  readonly ask_amount: readonly string[]; readonly done_usdc: string; readonly done_signatures: readonly string[];
  readonly memo: string | null; readonly hash: string; readonly facts: readonly Fact[];
};
export type CompanyFacts = { readonly mint: string; readonly symbol: string; readonly name: string; readonly hash: string; readonly facts: readonly Fact[] };
export type Part = { readonly text: string; readonly facts: readonly string[] };
export type Entry = {
  readonly hash: string; readonly model: string; readonly model_name?: string; readonly written_utc: string;
  /** Set when the request itself failed (the API returned an error, or the answer could not be parsed): then `output` is null. */
  readonly error?: string | null;
  readonly output: { readonly line?: Part | null; readonly memo_quote?: string | null; readonly report?: readonly Part[]; readonly questions?: readonly Part[] } | null;
};
export type Research = {
  readonly proposals: readonly ProposalFacts[];
  readonly companies: readonly CompanyFacts[];
  readonly ai: { readonly proposals: Readonly<Record<string, Entry>>; readonly companies: Readonly<Record<string, Entry>> };
};

export const EMPTY_RESEARCH: Research = { proposals: [], companies: [], ai: { proposals: {}, companies: {} } };

/** Both files are optional: without data/facts.json there is nothing to show; without the AI store only the facts are shown. */
export function readResearch(dataDir: string, registryDir: string): Research {
  const fp = join(dataDir, 'facts.json'), ap = join(registryDir, 'ai-summaries.json');
  if (!existsSync(fp)) return EMPTY_RESEARCH;
  const f = JSON.parse(readFileSync(fp, 'utf8')) as { proposals: ProposalFacts[]; companies: CompanyFacts[] };
  const a = existsSync(ap) ? (JSON.parse(readFileSync(ap, 'utf8')) as { proposals?: Record<string, Entry>; companies?: Record<string, Entry> }) : {};
  return { proposals: f.proposals, companies: f.companies, ai: { proposals: a.proposals ?? {}, companies: a.companies ?? {} } };
}

/** A fact's link: pages of this site become site-relative; everything else stays as code wrote it. */
export function factHref(ctx: Ctx, u: string): string {
  return u.startsWith(SITE_URL) ? url(ctx, u.slice(SITE_URL.length)) : u;
}

/** A value from a fact, shown as a figure that opens the fact's source. */
function factFig(ctx: Ctx, text: string, f: Fact): string {
  const href = factHref(ctx, f.url);
  return `<a class="fig" data-figure="fact" href="${esc(href)}" title="${esc(`From the fact: ${f.text}`)}"${/^https?:/.test(href) ? ' rel="noopener"' : ''}>${esc(text)}</a>`;
}

const isNum = (v: string): boolean => /^[-$€£]?\d/.test(v);
const AFTER_SUFFIX = /^\s*(?:[kKmM](?![A-Za-z])|thousand\b|million\b)/i;

/** Where `value` occurs in `text` with the edges of collector/summaries.py occurrences(). */
function occurrences(value: string, text: string): [number, number][] {
  const out: [number, number][] = [];
  if (!value) return out;
  const alnum = (c: string) => /[A-Za-z0-9]/.test(c);
  for (let i = text.indexOf(value); i >= 0; i = text.indexOf(value, i + 1)) {
    const j = i + value.length, before = text[i - 1] ?? '', after = text[j] ?? '';
    let ok = !(alnum(before) && alnum(value[0] ?? '')) && !(alnum(after) && alnum(value[value.length - 1] ?? ''));
    if (ok && isNum(value)) {
      if ((before === '.' || before === ',') && /\d/.test(text[i - 2] ?? '')) ok = false;
      else if ((after === '.' || after === ',') && /\d/.test(text[j + 1] ?? '')) ok = false;
      else if (/\d$/.test(value) && AFTER_SUFFIX.test(text.slice(j))) ok = false;
    }
    if (ok) out.push([i, j]);
  }
  return out;
}

/**
 * AI text -> HTML: every display value of a cited fact becomes a figure linking to that fact (longest values first, no overlap).
 * Returns null when a digit would be left outside a figure (the text is then not shown; the code check should make this impossible).
 */
export function renderAiText(ctx: Ctx, text: string, ids: readonly string[], byId: ReadonlyMap<string, Fact>): string | null {
  const cited = ids.map((i) => byId.get(i)).filter((f): f is Fact => f !== undefined);
  if (cited.length !== ids.length || cited.length === 0) return null;
  const cands = cited.flatMap((f) => f.display_values.map((v) => ({ v, f }))).sort((a, b) => b.v.length - a.v.length);
  const taken: { s: number; e: number; f: Fact }[] = [];
  for (const { v, f } of cands) for (const [s, e] of occurrences(v, text)) if (!taken.some((t) => s < t.e && t.s < e)) taken.push({ s, e, f });
  taken.sort((a, b) => a.s - b.s);
  let html = '', at = 0;
  for (const t of taken) {
    const plain = text.slice(at, t.s);
    if (/\d/.test(plain)) return null;
    html += esc(plain) + factFig(ctx, text.slice(t.s, t.e), t.f);
    at = t.e;
  }
  const rest = text.slice(at);
  if (/\d/.test(rest)) return null;
  return html + esc(rest);
}

/** The links of a sentence's facts, put by code after it. Link text is the fact's kind: no digits. */
function factLinks(ctx: Ctx, ids: readonly string[], byId: ReadonlyMap<string, Fact>): string {
  const links = ids.map((i) => byId.get(i)).filter((f): f is Fact => f !== undefined)
    .map((f) => `<a href="${esc(factHref(ctx, f.url))}" title="${esc(f.text)}" rel="noopener">${esc(f.kind.replace(/_/g, ' '))} ↗</a>`);
  return links.length ? ` <span class="muted" style="font-size:12px">[${links.join(' · ')}]</span>` : '';
}

/** A fact shown as itself: its whole text is one figure linking to its source (the text is code-made, every digit included). */
function factItem(ctx: Ctx, f: Fact): string {
  return `<li style="margin-top:6px">${factFig(ctx, f.text, f)}</li>`;
}

function aiDate(e: Entry): string {
  const d = new Date(e.written_utc);
  return `<time datetime="${esc(d.toISOString())}">${d.getUTCDate()} ${['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'][d.getUTCMonth()]} ${d.getUTCFullYear()}</time>`;
}

/** The AI entry for an item, only if it was written from exactly these facts. */
function current(e: Entry | undefined, hash: string): Entry | null {
  return e && e.hash === hash && e.output ? e : null;
}

/**
 * Why there is no AI text here, and the three cases are not the same thing:
 *   (a) an entry for exactly these facts exists, and nothing in it passed the code checks;
 *   (b) there is no entry for these facts at all -- they changed and the AI has not been run over them again;
 *   (c) an entry for these facts exists but the request failed (API error, or an answer that could not be parsed), so there is
 *       no text to check at all.
 * Saying (a) in case (b) would blame the model for text it was never asked to write (found in the review of PR #49); saying it in
 * case (c) would blame it for text that never came back (found in the review of PR #50).
 */
export function noAiText(e: Entry | undefined, hash: string, subject: string): string {
  if (e === undefined || e.hash !== hash) return 'The AI text for these facts has not been written yet, so only the facts are shown.';
  if (e.error) return 'The AI text for these facts could not be written (the request failed), so only the facts are shown.';
  return `No AI text passed the checks for ${subject} yet, so only the facts are shown.`;
}

function tokens(x: string): string {
  const [w = '0', f = ''] = x.split('.');
  const whole = w.replace(/\B(?=(\d{3})+(?!\d))/g, ',');
  const frac = f.replace(/0+$/, '');
  return frac ? `${whole}.${frac.length < 2 ? frac.padEnd(2, '0') : frac}` : whole;
}

const USDC = 'EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v';

/** "Asked -> Done" for one company: proposal, AI line, Asked (from the chain), Done (fixed text per label, by code), links. */
export function askedDoneSection(ctx: Ctx, symbol: string, r: Research, symbolOfMint: ReadonlyMap<string, string>): string {
  const props = r.proposals.filter((p) => p.ticker === symbol);
  if (!props.length) return '';
  const fig = (text: string, href: string, title: string) => `<a class="fig" data-figure="fact" href="${esc(href)}" title="${esc(title)}" rel="noopener">${esc(text)}</a>`;
  const rows = props.map((p) => {
    const byId = new Map(p.facts.filter(givenToModel).map((f) => [f.id, f]));
    const vt = `https://explorer.solana.com/address/${p.vault_transaction}`;
    const asked = p.ask_mint.length && p.ask_mint.length === p.ask_amount.length
      ? p.ask_mint.map((m, i) => fig(`${tokens(p.ask_amount[i] ?? '0')} ${m === USDC ? 'USDC' : symbolOfMint.get(m) ?? `${m.slice(0, 6)}…`}`, vt, 'Read from the instructions of the proposal\'s Squads transaction')).join('<br>')
      : '<span class="muted">no transfer read</span>';
    const doneHref = p.done_signatures[0] ? `https://explorer.solana.com/tx/${p.done_signatures[0]}` : vt;
    const done = fig(p.done_usdc ? `${tokens(p.done_usdc)} USDC · ${p.done_text}` : p.done_text, doneHref, `Label ${p.label}, set by code (collector/onchain_asks.py), never by a model`);
    const e = current(r.ai.proposals[p.id], p.hash);
    const lineHtml = e?.output?.line ? renderAiText(ctx, e.output.line.text, e.output.line.facts, byId) : null;
    const memoFact = p.facts.find((f) => f.kind === 'memo');
    const quote = e?.output?.memo_quote && memoFact ? ` ${fig(`“${e.output.memo_quote}”`, memoFact.url, 'Quoted word for word from the on-chain memo (checked by code)')}` : '';
    const line = lineHtml
      ? `${lineHtml}${factLinks(ctx, e!.output!.line!.facts, byId)}${quote}`
      : `<span class="muted">${esc(noAiText(r.ai.proposals[p.id], p.hash, 'this proposal'))}</span>`;
    return `<tr><td>${fig(p.id, `https://explorer.solana.com/address/${p.proposal}`, 'Opens the proposal account')}<br><span class="muted">${esc(p.state)}</span></td><td>${line}</td><td>${asked}</td><td>${done}</td></tr>`;
  }).join('\n');
  return `<section class="wrap" id="asked-done" style="margin-top:56px">
<h2 style="font-size:26px;font-weight:500">Asked → Done</h2>
<p class="soft" style="max-width:760px;margin-top:8px">What each proposal launched for trading asks for, read from the instructions of its Squads transaction on the chain, beside what the treasury data links to it. <b>Asked</b> and <b>Done</b> are set by code; no model writes them. The middle column is one line by ${modelLink(ctx)}, shown only when every value in it was checked by code against the linked facts. <a href="${url(ctx, 'methodology/#ai')}">How</a>.</p>
<div class="card tblbox" style="margin-top:16px"><table class="tbl"><thead><tr><th scope="col">Proposal</th><th scope="col">What it asks or does (AI)</th><th scope="col">Asked</th><th scope="col">Done</th></tr></thead><tbody>
${rows}
</tbody></table></div>
</section>`;
}

/** The research file of one company: AI report and questions (only parts that passed the checks), each followed by its facts' links; else the facts only. */
export function researchFileSection(ctx: Ctx, mint: string, r: Research): string {
  const c = r.companies.find((x) => x.mint === mint);
  if (!c) return '';
  const given = c.facts.filter(givenToModel), kept = c.facts.filter((f) => !givenToModel(f));
  const byId = new Map(given.map((f) => [f.id, f]));
  const e = current(r.ai.companies[mint], c.hash);
  const render = (p: Part) => {
    const h = renderAiText(ctx, p.text, p.facts, byId);
    return h ? `<li style="margin-top:8px">${h}${factLinks(ctx, p.facts, byId)}</li>` : '';
  };
  const report = (e?.output?.report ?? []).map(render).filter(Boolean);
  const questions = (e?.output?.questions ?? []).map(render).filter(Boolean);
  const hasAi = report.length > 0 || questions.length > 0;
  const list = (fs: readonly Fact[]) => `<ul style="margin-top:8px">${fs.map((f) => factItem(ctx, f)).join('')}</ul>`;
  // With AI text the list must name exactly the facts it was written from, so the facts the model was not given are shown apart.
  const facts = hasAi
    ? `<details style="margin-top:16px"><summary>The facts this file was written from</summary>${list(given)}${kept.length ? `<p class="muted" style="font-size:13px;margin-top:12px">Not given to the model, because they change at every scan while nothing happens; this page shows them itself:</p>${list(kept)}` : ''}</details>`
    : `<details style="margin-top:16px" open><summary>The facts</summary>${list(c.facts)}</details>`;
  const ai = report.length || questions.length
    ? `${report.length ? `<ul style="margin-top:12px">${report.join('')}</ul>` : ''}
${questions.length ? `<h3 style="font-size:18px;font-weight:500;margin-top:20px">Questions an investor could ask the team</h3><ul style="margin-top:8px">${questions.join('')}</ul>` : ''}
<p class="muted" style="font-size:13px;margin-top:12px">Written by ${modelLink(ctx)} on ${aiDate(e!)} from the facts linked; its values are checked by code against them (<a href="${url(ctx, 'methodology/#ai')}">what is checked</a>); no opinion.</p>`
    : `<p class="soft" style="margin-top:8px">${esc(noAiText(r.ai.companies[mint], c.hash, 'this company'))}</p>`;
  return `<section class="wrap" id="research-file" style="margin-top:56px">
<h2 style="font-size:26px;font-weight:500">Research file</h2>
${ai}
${facts}
</section>`;
}

export function methodologyAi(ctx: Ctx): string {
  return `<h2 id="ai">AI text: one line per proposal and a research file per company</h2>
<p>The numbers of Asked → Done never come from a model: they are read from each proposal's instructions on the chain and from the treasury data, and the Done text is fixed wording per label in the code. Code first writes the facts of each proposal and each company (collector/facts.py) from the files this site already publishes, each with its source link and the exact spellings of its values. ${modelLink(ctx)} (Anthropic Message Batches API) then gets only those facts, and a proposal's on-chain memo, and writes one sentence per proposal and, per company, up to six sentences and three to five questions an investor could ask.</p>
<p>Code checks every sentence before it is published (collector/summaries.py): it must cite facts that exist; every number, amount, percentage, date, address and ticker in it must be one of the exact values of a fact it cites (a rounded or recalculated value is refused); a quote from a memo must be in the memo word for word; it may hold no link and no word of judgement or advice; a sentence about an admin-key movement must say the chain does not link it to a proposal; a sentence that cites what a team says about itself on its metadao.fi page must say that the team says it ("says", "stated", "according to"); and a question may not set one fact against another, so "Why did the team draw X when the budget allowed Y?" is refused, because drawing less than a budget allows is not a discrepancy. Where the spending limit allows exactly the monthly amount the launch budget set, the two are one fact and not two, and that fact also says that no change to the limit has been recorded since launch &mdash; read from the whole signature history of the limit account, which is why "recorded" covers every change there is. For a company with that fact, code checks every sentence or question that cites it, whatever it calls the limit, and every one that cites another fact but has the word "limit" in it. Such a text is refused if it holds one of these words: changed (any word beginning "chang"), increased, decreased, reduced, lowered, adjusted, revised, doubled, cut, moved, rose, grew, higher, updated, modified, lifted, reset, amended, "up from", "went up" and the like ("set", "pushed", "stepped", "scaled", "ramped up"), "no longer", originally, initially, "used to" and raised; "now" and "currently", which set the figure against an earlier one the fact does not give; and the words that claim the opposite, "unchanged", "stayed", "remained" and "never" (the fact says no change is <i>recorded</i>, and a text may not turn that into a promise that none ever happened). A few uses of those words are let through, each in one narrow form only: the fact's own words "no change to the limit has been recorded" (no other "no change" or "any change", so a question about "any future change" to the limit is refused too); "what ... changed" in a part of the sentence that does not name the limit, an allowance, a cap or a budget ("what changed after the vote failed"); "now" or "currently" in such a part when it holds a figure of another fact the text cites ("the treasury now holds ..."); "a lower amount than" and "moved through" when nothing before them in that part names the limit; and "raised" or "the raise" as the money of the raise: an amount right after it with no limit named before it in that part ("the team raised" and then the amount), or "the raise" not followed by "of", "in" or "to" the limit. <b>This is a list of words, not an understanding of the sentence:</b> it refuses the ways of saying that the limit moved which the live runs and two reviews found, and it can miss a way nobody has written yet. Where the two amounts differ instead, the fact gives both figures and the date and approval path of the last recorded change, and nothing is refused. A question is also refused if it asks about an audit, a milestone, a roadmap, a KPI or a partnership that no fact it cites mentions. A sentence that fails is not shown, and there is no second attempt.</p>
<p>What the number check reaches, exactly: figures with digits (amounts, percentages, dates, slots, counts), wallet addresses, tickers, proposal ids, scale words (thousand, million, half, twice) and counts written as words from "two" to "twenty", "both" included &mdash; a count as a word passes only when a cited fact holds the same count as a digit. What it does not reach: the word "one", which describes more often than it counts ("remove one spending limit"), and a short name or id without a hyphen inside it. The model is told to write every count as digits.</p>
<p>Two things are asked of the model in words. The first is that a question asks only about things a fact it cites mentions; of that, code checks five concepts the model has actually invented in past runs &mdash; an audit, a milestone, a roadmap, a KPI, a partnership &mdash; and refuses a question that names one where no fact it cites does. Every other noun is not checked: that would mean every noun of a question had to appear in the facts, which would also refuse true questions, so the rest is read by eye and reported. The second is that the text stays neutral beyond the words the code refuses; that is not checked either.</p>
<p>Where there is no AI text beside the facts, the page says which of three things happened: nothing the model wrote passed the checks; the facts changed and the model has not been given them again; or the request itself failed, so there was never any text to check.</p>
<p>The facts the model is given are the ones that change only when something happens. It is not given the token's price, the pool, the date of the scan, the slot a balance was read at or the months since the raise: those change at every scan while nothing happens, and this site shows them itself, with their own links. Only the facts the model is given count towards the fingerprint of a text, so a new price does not throw away a text that people have read and replace it with one nobody has. Text is shown only beside the facts it was written from; when those facts change, it is written again. Links after a sentence and on its values are put by code, from the facts it cites. Links inside a memo are never opened.</p>`;
}
