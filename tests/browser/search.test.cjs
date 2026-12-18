const assert = require('node:assert/strict');
const search = require('../../aibd/static/search.js');

const fields = [
  search.field('Title', 'A doctor detects a brain bleed'),
  search.field('System', 'Viz.ai'),
  search.field('Jurisdictions', 'United States'),
  search.field('Developer', 'BénévolentAI'),
  search.field('Model', 'A reviewed research configuration'),
];
const matches = query => search.match(fields, search.parse(query));

assert(matches('brain doctor'));
assert(matches('doctor brain'));
assert(matches('doctor "brain bleed"'));
assert.equal(matches('doctor "bleed brain"'), null);
assert(matches('“brain bleed” Viz.ai'));
assert(matches('BenevolentAI'));
assert(matches('Viz-ai'));
assert(matches('USA doctor'));
assert(matches('U.S. doctor'));
assert.equal(matches('"USA"'), null, 'Quoted phrases must not silently expand aliases.');
assert.equal(matches('brain doctor Canada'), null, 'All words are required.');
assert.equal(matches('aid'), null, 'A word must not match a fragment inside another word.');
assert.equal(matches('SecretModelRelease'), null);
assert.equal(matches('unreviewed'), null, 'A field label alone must not match.');
assert.deepEqual(search.parse('  "" -- '), []);
assert.equal(search.parse('brain brain "brain"').length, 2);
assert(matches('doctor "brain bleed'), 'An unfinished quotation searches its remaining phrase.');
const identifier = [search.field('Identifier', 'AIBD-0042')];
assert(search.match(identifier, search.parse('№ 0042')), 'The number sign that appears on the site must be searchable.');
assert(search.match(identifier, search.parse('#0042')));
assert(search.match(identifier, search.parse('"AIBD-0042"')));

const explanation = search.explain(matches('brain Viz.ai'));
assert.equal(explanation.label, 'System');
assert.equal(explanation.text, 'Viz.ai');
assert.deepEqual(explanation.also, ['Title']);
const long = [search.field('Findings', 'Before. '.repeat(40) + 'A clinician found a hémorrhage during follow-up. ' + 'After. '.repeat(40))];
const passage = search.explain(search.match(long, search.parse('hemorrhage')));
assert(passage.text.includes('hémorrhage'));
assert(passage.text.length <= 182);
assert(passage.text.startsWith('…'));

const index = search.prepare({version: 2, labels: ['System', 'Model'], values: ['Viz.ai', 'A named model'], records: {'AIBD-0042': [[0, 0], [1, 1]]}});
assert(search.match(index['AIBD-0042'], search.parse('named Viz.ai')));
assert.equal(search.explain(search.match(index['AIBD-0042'], search.parse('"named model"'))).label, 'Model');
assert.throws(() => search.prepare({version: 2, labels: [], values: [], records: {x: [[0, 5]]}}));
assert(search.match(search.prepare({'AIBD-0042': 'old cached index'})['AIBD-0042'], search.parse('cached old')));

const rows = [
  {id: 'AIBD-0005', depth: 'n/a', date: '', evidence: 'unknown'},
  {id: 'AIBD-0004', depth: '5', date: '2025-01-01', evidence: 'reported'},
  {id: 'AIBD-0003', depth: '5', date: '2024-01-01', evidence: 'studied'},
  {id: 'AIBD-0002', depth: '5', date: '2024-01-01', evidence: 'studied'},
  {id: 'AIBD-0001', depth: '2', date: '2026-01-01', evidence: 'claimed'},
];
const sort = (key, dir, input = rows) => input.slice().sort((a, b) => search.compareRows(a, b, key, dir)).map(row => row.id);
assert.deepEqual(sort('depth', 1), ['AIBD-0002', 'AIBD-0003', 'AIBD-0004', 'AIBD-0001', 'AIBD-0005']);
assert.deepEqual(sort('depth', -1), ['AIBD-0001', 'AIBD-0002', 'AIBD-0003', 'AIBD-0004', 'AIBD-0005']);
assert.equal(sort('date', 1)[0], 'AIBD-0001');
assert.equal(sort('date', -1).at(-1), 'AIBD-0005');
assert.equal(sort('evidence', -1).at(-1), 'AIBD-0005');
assert.deepEqual(sort('depth', 1), sort('depth', 1, rows.slice().reverse()), 'The prior order must not change ties.');
console.log('Search, public-field explanations, aliases, quotes, and stable sorting passed.');
