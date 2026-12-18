const assert = require('node:assert/strict');
const explorer = require('../../aibd/static/explorer-core.js');

assert.equal(explorer.validDate('2024-02-29'), '2024-02-29');
assert.equal(explorer.validDate('2025-02-29'), '');
assert.equal(explorer.validDate('2026-13-01'), '');
assert.equal(explorer.validDate('2026-1-1'), '');
assert(explorer.inDateRange('2026-01-01', '2026-01-01', '2026-01-01'));
assert(!explorer.inDateRange('', '2026-01-01', ''));
assert(explorer.inDateRange('', '', ''));
assert(!explorer.inDateRange('2025-06-01', '2026-01-01', '2025-12-31'));
assert.deepEqual(explorer.caseIds('0001,AIBD-0191,0001,bad,<script>,AIBD-2'), ['AIBD-0001', 'AIBD-0191']);

const csv = explorer.csv(['Name', 'Metric'], [['A "quoted" name', '=HYPERLINK("evil")'], ['A,B', '45%\nreported']]);
assert(csv.startsWith('\uFEFF"Name","Metric"\r\n'));
assert(csv.includes('"A ""quoted"" name"'));
assert(csv.includes('"\'=HYPERLINK(""evil"")"'));
assert(csv.includes('"A,B","45%\nreported"'));

const summary = explorer.aggregate([
  {date:'2025-01-01', status:'reported'}, {date:'2025-12-31', status:'intended'},
  {date:'2024-02-29', status:'reported'}, {date:'', status:'reported'},
  {date:'2025-02-29', status:'intended'},
], 'status');
assert.equal(summary.undated, 2);
assert.deepEqual(summary.years.map(year => year.year), ['2024', '2025']);
assert.equal(summary.years[1].total, 2);
assert.equal(summary.years[1].groups.reported, 1);
assert.equal(summary.years[1].groups.intended, 1);
assert.equal(summary.years.reduce((total, year) => total + year.total, 0), 3);
assert.deepEqual(explorer.aggregate([], 'sector'), {years:[], categories:[], undated:0});
console.log('Explorer date ranges, share identifiers, safe CSV, and annual aggregation passed.');
