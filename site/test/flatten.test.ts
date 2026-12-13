// flatten() strips old inline styles. It may tidy ";;" left inside a style attribute, and must never touch the text of the page:
// an escaped quote (&quot;) ends with ";", so a ";" written right after a quote must survive (ACCRUE, LFOWN, PREDICT notes, 12 Dec 2026).
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { flatten } from '../src/layout.ts';
import { esc } from '../src/fig.ts';

test('a semicolon right after an escaped quote in the text is kept', () => {
  const note = 'the page says "There is no team yet"; it presents a Spark idea';
  const html = `<p>${esc(note)}</p>`;
  assert.equal(flatten(html), html);
});

test('a semicolon after an escaped quote in an attribute is kept too', () => {
  const html = `<a title="${esc('says "no team"; read it')}">x</a>`;
  assert.equal(flatten(html), html);
});

test('inside a style attribute, removed properties still leave no doubled semicolons', () => {
  assert.equal(flatten('<div style="color:#111;border-radius:10px;;padding:0">x</div>'), '<div style="color:#111;padding:0">x</div>');
  assert.equal(flatten('<div style="color:#111;;font-size:12px">x</div>'), '<div style="color:#111;font-size:12px">x</div>');
});

test('a script is not changed by the semicolon rule', () => {
  const js = '<script>for(;;){break;}</script>';
  assert.equal(flatten(js), js);
});
