// Session e1 (13 Dec 2026), grant line P1: the data as a dated GitHub Release (.github/workflows/release.yml), with data/SCHEMA.md.
// The workflow uses only GITHUB_TOKEN, writes to no branch, never makes the same tag twice, and its script is run here with a fake `gh`.
// SCHEMA.md must describe every column of every CSV in data/ and no column that is not there.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { chmodSync, cpSync, existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { spawnSync } from 'node:child_process';
import { ROOT } from './helpers.ts';

const WF = readFileSync(join(ROOT, '.github', 'workflows', 'release.yml'), 'utf8').replace(/\r\n/g, '\n'); // YAML validity: workflows-yaml.test.ts reads every workflow file
const SCHEMA = readFileSync(join(ROOT, 'data', 'SCHEMA.md'), 'utf8').replace(/\r\n/g, '\n');
const EXPECTED = ['data/*.csv', 'data/raises.json', 'data/facts.json', 'registry/team.json', 'registry/projects.json', 'registry/names.json', 'data/LICENSE', 'data/SCHEMA.md'];

/** The `run: |` block of the release step, as the shell gets it. */
function script(): string {
  const lines = WF.split(/\r?\n/);
  const i = lines.findIndex((l) => /^\s+run: \|\s*$/.test(l));
  assert.ok(i > 0, 'no run block');
  const indent = /^\s*/.exec(lines[i + 1] ?? '')?.[0].length ?? 0;
  const out: string[] = [];
  for (const l of lines.slice(i + 1)) { if (l.trim() !== '' && (/^\s*/.exec(l)?.[0].length ?? 0) < indent) break; out.push(l.slice(indent)); }
  return out.join('\n');
}

test('release.yml: by hand and weekly, only GITHUB_TOKEN with contents: write, reads main', () => {
  assert.match(WF, /^on:\n {2}workflow_dispatch: \{\}\n {2}schedule:\n {4}- cron: "(\d+) (\d+) \* \* ([0-6])"/m); // one fixed weekday: once a week
  assert.equal((WF.match(/- cron:/g) ?? []).length, 1);
  assert.match(WF, /^permissions:\n {2}contents: write\n\n/m);
  assert.deepEqual([...WF.matchAll(/secrets\.(\w+)/g)].map((m) => m[1]), ['GITHUB_TOKEN']);
  assert.match(WF, /uses: actions\/checkout@v4\n\s+with:\n\s+ref: main/);
});

test('release.yml writes to no branch: no commit, no push, no tag of its own; only gh release create', () => {
  const s = script();
  assert.doesNotMatch(s, /git (commit|push|tag|add|merge|rebase)\b/);
  assert.equal((s.match(/gh release create/g) ?? []).length, 1);
  assert.doesNotMatch(s, /gh release (delete|edit|upload)|--clobber/);
});

test('release.yml publishes exactly the agreed files, and each exists in the repository now', () => {
  const m = /files=\(([^)]*)\)/.exec(script());
  assert.deepEqual(m?.[1]?.split(/\s+/), EXPECTED);
  for (const f of EXPECTED.filter((x) => !x.includes('*'))) assert.ok(existsSync(join(ROOT, f)), f);
  assert.ok(readdirSync(join(ROOT, 'data')).filter((f) => f.endsWith('.csv')).length >= 7);
});

// ---- the script itself, with a fake gh that records what it was asked ----
function runScript(existing: boolean, drop: string | null = null): { status: number | null; out: string; calls: string[] } {
  const dir = mkdtempSync(join(tmpdir(), 'rt-rel-'));
  const repo = join(dir, 'repo'), bin = join(dir, 'bin');
  mkdirSync(join(repo, 'data'), { recursive: true }); mkdirSync(join(repo, 'registry'), { recursive: true }); mkdirSync(bin);
  for (const f of readdirSync(join(ROOT, 'data'))) if (/\.(csv|json)$|^LICENSE$|^SCHEMA\.md$/.test(f) && f !== drop) cpSync(join(ROOT, 'data', f), join(repo, 'data', f));
  for (const f of ['team.json', 'projects.json', 'names.json']) cpSync(join(ROOT, 'registry', f), join(repo, 'registry', f));
  const git = (...a: string[]) => spawnSync('git', a, { cwd: repo, encoding: 'utf8' });
  git('init', '-q'); git('-c', 'user.name=t', '-c', 'user.email=t@t', 'commit', '-q', '--allow-empty', '-m', 'x');
  const log = join(dir, 'gh.log');
  writeFileSync(join(bin, 'gh'), `#!/usr/bin/env bash\necho "$*" >> "${log.replace(/\\/g, '/')}"\nif [ "$1 $2" = "release view" ]; then exit ${existing ? 0 : 1}; fi\nexit 0\n`);
  chmodSync(join(bin, 'gh'), 0o755);
  const sh = join(dir, 'run.sh');
  writeFileSync(sh, script());
  const r = spawnSync('bash', [sh], { cwd: repo, encoding: 'utf8', env: { ...process.env, PATH: `${bin}${process.platform === 'win32' ? ';' : ':'}${process.env['PATH'] ?? ''}`, RUNNER_TEMP: dir, GITHUB_REPOSITORY: 'o/r', GH_TOKEN: 'x' } });
  return { status: r.status, out: r.stdout + r.stderr, calls: existsSync(log) ? readFileSync(log, 'utf8').trim().split('\n') : [] };
}
const bash = spawnSync('bash', ['-c', 'command -v git && command -v date'], { encoding: 'utf8' }).status === 0;

test('the script: a new day makes one release with every file, titled and pointed at the checked-out commit', { skip: !bash && 'no bash here' }, () => {
  const r = runScript(false);
  assert.equal(r.status, 0, r.out);
  const day = new Date().toISOString().slice(0, 10);
  assert.equal(r.calls[0], `release view data-${day}`);
  const create = r.calls[1] ?? '';
  assert.match(create, new RegExp(`^release create data-${day} `));
  for (const f of ['data/raises.csv', 'data/treasury-flows.csv', 'data/proposal-asks.csv', 'data/raises.json', 'data/facts.json', 'registry/team.json', 'registry/projects.json', 'registry/names.json', 'data/LICENSE', 'data/SCHEMA.md']) assert.ok(create.includes(` ${f} `), f);
  assert.match(create, / --target [0-9a-f]{40} --title Data \d{4}-\d{2}-\d{2} --notes-file /);
  assert.equal(r.calls.length, 2);
});

test('the script: when today\'s release exists, nothing is created or changed', { skip: !bash && 'no bash here' }, () => {
  const r = runScript(true);
  assert.equal(r.status, 0, r.out);
  assert.equal(r.calls.length, 1);
  assert.match(r.calls[0] ?? '', /^release view data-/);
  assert.match(r.out, /already exists; it is left as it is/);
});

test('the script: a missing file stops it before any release is made', { skip: !bash && 'no bash here' }, () => {
  const r = runScript(false, 'SCHEMA.md');
  assert.notEqual(r.status, 0);
  assert.match(r.out, /missing data\/SCHEMA\.md: no release/);
  assert.ok(!r.calls.some((c) => c.startsWith('release create')));
});

// ---- SCHEMA.md against the files ----
/** The backticked first cells of the table under "## `name`". */
function documented(name: string): string[] {
  const at = SCHEMA.indexOf(`## \`${name}\``);
  assert.ok(at >= 0, `SCHEMA.md has no section for ${name}`);
  const next = SCHEMA.indexOf('\n## ', at + 1);
  const sec = SCHEMA.slice(at, next < 0 ? undefined : next);
  return [...sec.matchAll(/^\| `([^`]+)` \|/gm)].map((m) => m[1] ?? '');
}

test('SCHEMA.md documents every column of every CSV in data/, in the file\'s order, and nothing else', () => {
  const csvs = readdirSync(join(ROOT, 'data')).filter((f) => f.endsWith('.csv'));
  assert.ok(csvs.length >= 7);
  for (const f of csvs) {
    const header = (readFileSync(join(ROOT, 'data', f), 'utf8').split(/\r?\n/)[0] ?? '').split(',');
    assert.deepEqual(documented(f), header, f);
  }
});

test('SCHEMA.md names every field the JSON files have', () => {
  const sec = (name: string) => { const at = SCHEMA.indexOf(`## \`${name}\``); const next = SCHEMA.indexOf('\n## ', at + 1); return SCHEMA.slice(at, next < 0 ? undefined : next); };
  const has = (name: string, keys: Iterable<string>) => { const s = sec(name); for (const k of keys) assert.ok(s.includes(`\`${k}\``), `${name}: ${k} is not described`); };
  const read = (p: string) => JSON.parse(readFileSync(join(ROOT, p), 'utf8'));
  const r = read('data/raises.json');
  has('raises.json', Object.keys(r));
  const extra = new Set<string>(r.rows.flatMap((x: object) => Object.keys(x)));
  const csvCols = new Set((readFileSync(join(ROOT, 'data', 'raises.csv'), 'utf8').split(/\r?\n/)[0] ?? '').split(','));
  has('raises.json', [...extra].filter((k) => !csvCols.has(k)));
  const f = read('data/facts.json');
  has('facts.json', [...Object.keys(f), ...Object.keys(f.proposals[0]), ...Object.keys(f.companies[0]), ...Object.keys(f.proposals[0].facts[0])]);
  const t = read('registry/team.json');
  const teams = Object.values(t.teams) as Record<string, unknown>[];
  has('team.json', ['_rules', ...new Set(teams.flatMap((x) => Object.keys(x))), ...new Set(teams.flatMap((x) => Object.keys((x['metadao'] as object) ?? {})))]);
  const p = read('registry/projects.json');
  has('projects.json', ['_rules', ...new Set((p.projects as object[]).flatMap((x) => Object.keys(x)))]);
  const n = read('registry/names.json');
  has('names.json', [...new Set(Object.entries(n).filter(([k]) => !k.startsWith('_')).flatMap(([, v]) => Object.keys(v as object)))]);
});

test('SCHEMA.md says which values are by hand, and claims no source the project does not use', () => {
  for (const f of ['team.json', 'projects.json', 'names.json']) {
    const at = SCHEMA.indexOf(`## \`${f}\``);
    assert.match(SCHEMA.slice(at, SCHEMA.indexOf('\n## ', at + 1)), /by hand/i, f);
  }
  assert.doesNotMatch(SCHEMA, /Jupiter|CoinGecko|DefiLlama|Birdeye|star\.fun|Colosseum/);
});
