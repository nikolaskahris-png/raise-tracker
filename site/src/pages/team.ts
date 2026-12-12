// The "Team" section of a company page, from registry/team.json. Two sources the team wrote itself, kept apart and never merged:
// its Blockworks Token Transparency filing (names and titles only; DECISIONS.md 2026-12-07) and its company page on metadao.fi
// (names, roles, the team's own links and what the team says it has done; DECISIONS.md 2026-12-12). Where they differ, both are
// shown. Nothing here is checked by this site: what the team says it has done is marked "as stated by the team", never as a fact.
import { date, esc, fig } from '../fig.ts';
import { url, type Ctx } from '../layout.ts';
import type { Filing, Team, TeamPage } from '../schema.ts';

const BY_FILING = 'the team, in its Blockworks filing';
const BY_PAGE = 'the team, on its metadao.fi company page';
/** A text a source gives, as a link to that source (so a digit in it is never shown without its source). */
const said = (text: string, href: string, by: string, style?: string): string => fig(text, { kind: 'declared', href, by }, style ? { style } : {});
const ext = (href: string, text: string): string => `<a href="${esc(href)}" rel="noopener">${esc(text)} ↗</a>`;
const hostLabel = (u: string): string => {
  const h = new URL(u).host.replace(/^www\./, '');
  return h === 'x.com' || h === 'twitter.com' ? 'X' : h === 'github.com' ? 'GitHub' : h;
};
const H3 = 'font-family:\'Inter Tight\',sans-serif;font-weight:600;font-size:18px';

/** True when neither source names anyone: the section then says that no public team is disclosed in the sources checked. */
export function noTeamDisclosed(team: Team | null): boolean {
  return !team || (team.filing.status !== 'named' && team.page?.status !== 'named');
}

function filingCard(f: Filing): string {
  const head = `<div style="${H3}">Blockworks filing</div>`;
  if (f.status === 'not_checked' || !f.read) {
    return `${head}<p class="soft" style="font-size:14px">Not checked yet: nobody has looked for a Token Transparency filing by this team.</p>`;
  }
  if (f.status === 'no_filing_found') {
    return `${head}<p class="soft" style="font-size:14px">No filing by the issuer was found in Blockworks' list of issuer-filed disclosures (checked by hand on ${date(f.read)}). That list was not shown in full, so this is not certain.</p>`;
  }
  const src = f.url as string;
  const intro = `<p class="muted" style="font-size:13px">The "Known Project Team" section of the team's own Token Transparency filing: ${said(f.version ?? 'the filing', src, BY_FILING)}, read by hand on ${date(f.read)}.</p>`;
  const note = f.note ? `<p class="muted" style="font-size:13px">Note: ${said(f.note.replace(/\.?$/, '.'), src, BY_FILING)}</p>` : '';
  if (f.status === 'none_named') return `${head}${intro}<p class="soft" style="font-size:14px">The filing names no people.</p>${note}`;
  const rows = f.people.map((p) => `<tr><td>${said(p.name, src, BY_FILING)}</td><td>${said(p.title, src, BY_FILING)}</td><td class="muted">${esc(p.table)}</td></tr>`).join('');
  return `${head}${intro}
<div class="tblbox"><table class="tbl"><thead><tr><th scope="col">Name</th><th scope="col">Title</th><th scope="col">Table in the filing</th></tr></thead><tbody>${rows}</tbody></table></div>
<p class="muted" style="font-size:13px">What the filing says about each person's past work is not copied here: open the filing.</p>${note}`;
}

function pageCard(p: TeamPage | null): string {
  const head = `<div style="${H3}">metadao.fi company page</div>`;
  if (!p) return `${head}<p class="soft" style="font-size:14px">Not checked yet.</p>`;
  if (p.status === 'page_not_found') {
    const tried = p.tried.map((u) => said(u.replace(/^https:\/\//, ''), u, 'metadao.fi (the address tried)')).join(', ');
    return `${head}<p class="soft" style="font-size:14px">No company page for this project was found on metadao.fi when we looked by hand on ${date(p.read)}: ${tried}.${p.note ? ` ${said(p.note[0]!.toUpperCase() + p.note.slice(1) + '.', p.tried[0]!, 'metadao.fi (the address tried)')}` : ''}</p>`;
  }
  const src = p.url as string;
  const intro = `<p class="muted" style="font-size:13px">The team's own company page on metadao.fi (About), read by hand on ${date(p.read)}: ${ext(src, 'open the page')}</p>`;
  const people = p.status === 'named'
    ? `<ul style="margin-top:8px">${p.people.map((x) => `<li>${said(x.name, src, BY_PAGE, 'font-weight:600')}${x.role ? ` · ${said(x.role, src, BY_PAGE)}` : ' · <span class="muted">no role given</span>'}${x.links.map((l) => ` · ${ext(l, hostLabel(l))}`).join('')}</li>`).join('')}</ul>`
    : '<p class="soft" style="font-size:14px">The page names no people.</p>';
  const note = p.note ? `<p class="muted" style="font-size:13px">Note: ${said(p.note[0]!.toUpperCase() + p.note.slice(1) + '.', src, BY_PAGE)}</p>` : '';
  const says = p.says.length
    ? `<div style="font-weight:600;margin-top:16px">What the team says it has done</div>
<p class="muted" style="font-size:13px">As stated by the team on this page, in a short English summary of ours. <b>Not checked by this site</b>: open the page for the team's own words.</p>
<ul style="margin-top:8px">${p.says.map((s) => `<li>${s.who ? `${said(s.who, src, BY_PAGE, 'font-weight:600')}: ` : ''}${said(s.text, src, BY_PAGE)} <span class="badge">as stated by the team</span></li>`).join('')}</ul>`
    : '';
  const links = p.links.length ? `<p class="muted" style="font-size:13px;margin-top:12px">Links the team gives on the page: ${p.links.map((l) => ext(l.url, l.label)).join(' · ')}</p>` : '';
  return `${head}${intro}${people}${note}${says}${links}`;
}

export function teamSection(ctx: Ctx, team: Team | null): string {
  const none = noTeamDisclosed(team)
    ? `<div class="note" style="margin-bottom:16px"><div><b>No public team disclosed</b> in the sources checked (dates below).</div></div>`
    : '';
  return `<section class="wrap" id="team" style="padding-top:56px">
<div class="eyebrow" style="margin-bottom:12px">Team</div>
<h2 style="font-size:clamp(26px,3vw,34px);font-weight:600;margin-bottom:8px">Who the team says it is</h2>
<p class="soft" style="max-width:760px;margin-bottom:20px">Two sources the team wrote itself, kept apart: names and roles exactly as each one gives them, pseudonyms as published. Where they differ, both are shown and neither is chosen. This site checks none of it. <a href="${url(ctx, 'methodology/#team')}">How this is read</a>.</p>
${none}<div style="display:flex;flex-wrap:wrap;gap:16px">
<div class="card" style="flex:1 1 420px;padding:24px;display:flex;flex-direction:column;gap:10px">${filingCard(team?.filing ?? { status: 'not_checked', url: null, version: null, people: [], note: null, read: null })}</div>
<div class="card" style="flex:1 1 420px;padding:24px;display:flex;flex-direction:column;gap:10px">${pageCard(team?.page ?? null)}</div>
</div>
</section>`;
}
