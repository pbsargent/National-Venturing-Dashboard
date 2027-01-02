const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');

function dashboard() {
  const elements = {};
  const context = vm.createContext({
    Intl,
    fetch: () => new Promise(() => {}), // Do not start browser initialization.
    document: { getElementById: id => elements[id] ??= {} },
  });
  vm.runInContext(fs.readFileSync(path.join(__dirname, '../src/app.js'), 'utf8'), context);
  vm.runInContext(`state.data = {meta: {asOf: '2026-12-20'}, reportSummary: {comparisonDate: '2025-12-31'}};
    state.filters.search = 'example';`, context);
  return { context, elements };
}

test('training headline includes blank and negative indicators in all-crews denominator', () => {
  const { context, elements } = dashboard();
  vm.runInContext(`renderSummary([true, null, false].map(trained => ({trained, council: 'Example', unitMetric: null})))`, context);
  assert.equal(elements.trainingRate.textContent, '33.3%');
  assert.equal(elements.trainingScope.textContent, '1 of 3 crews · Trained = Yes');
  vm.runInContext('renderSummary([])', context);
  assert.equal(elements.trainingRate.textContent, 'Unavailable');
});

test('source indicator controls status and quick filter despite leader disagreement', () => {
  const { context } = dashboard();
  assert.equal(vm.runInContext(`trainingLabel({trained: true, unitLeaderTrained: null, committeeChairTrained: true})`, context), 'Complete');
  assert.equal(vm.runInContext(`trainingLabel({trained: null, unitLeaderTrained: true, committeeChairTrained: true})`, context), 'Unavailable');
  vm.runInContext(`state.filters.search = ''; state.filters.quick = 'training'`, context);
  assert.equal(vm.runInContext('matchesFilters({trained: true})', context), false);
  assert.equal(vm.runInContext('matchesFilters({trained: null})', context), true);
});

test('metric progress uses saved five-point scores and handles unavailable coverage', () => {
  const { context } = dashboard();
  assert.equal(vm.runInContext('progressFor([{unitMetric: 0, trained: true}, {unitMetric: 5}, {unitMetric: null}])', context), 50);
  assert.equal(vm.runInContext('progressFor([{unitMetric: 0, sizeHealthy: true, growthHealthy: true}])', context), 0);
  assert.equal(vm.runInContext('progressFor([{unitMetric: null}, {}])', context), null);
  assert.equal(vm.runInContext('progressFor([])', context), null);
  assert.match(vm.runInContext('progressCell([{unitMetric: 0}, {unitMetric: null}])', context), /1 of 2 crews have scores/);
});

test('growth filter follows source flag even when primary change disagrees', () => {
  const { context } = dashboard();
  vm.runInContext(`state.filters.search = ''; state.filters.quick = 'growth'`, context);
  assert.equal(vm.runInContext('matchesFilters({growthHealthy: true, primaryYoY: -2})', context), true);
  assert.equal(vm.runInContext('matchesFilters({growthHealthy: null, primaryYoY: 8})', context), false);
  assert.equal(vm.runInContext('matchesFilters({growthHealthy: false, primaryYoY: 8})', context), false);
});

test('primary change chart discloses null and missing changes', () => {
  const { context, elements } = dashboard();
  vm.runInContext('renderDiagnostics([{primaryYoY: null}, {}, {primaryYoY: 0}, {primaryYoY: 1}, {primaryYoY: -1}])', context);
  assert.match(elements.growthBars.innerHTML, /Primary youth increase/);
  assert.match(elements.growthBars.innerHTML, /Unavailable[\s\S]*?<strong>2<\/strong>/);
});

test('invalid metric types never become scored or healthy through coercion', () => {
  const { context } = dashboard();
  for (const literal of ['"5"', 'true', '-1', '6', 'NaN', 'Infinity']) {
    assert.equal(vm.runInContext(`metricLabel({unitMetric: ${literal}})`, context), 'Unavailable');
    assert.equal(vm.runInContext(`progressFor([{unitMetric: ${literal}}])`, context), null);
  }
  assert.equal(vm.runInContext('healthLabel("No")', context), 'Unavailable');
});

test('renewal horizon counts calendar days across DST and rejects invalid dates', () => {
  const { context } = dashboard();
  vm.runInContext(`state.data.meta.asOf = '2026-07-05'`, context);
  assert.equal(vm.runInContext(`daysUntilRenewal({renewalDate: '2026-11-02'})`, context), 120);
  assert.equal(vm.runInContext(`renewalLabel({renewalDate: '2026-11-02'})`, context), 'Next 120');
  assert.equal(vm.runInContext(`renewalLabel({renewalDate: '2026-02-30'})`, context), 'Unavailable');
});

test('old or malformed indicator payloads fail before rendering', () => {
  const { context } = dashboard();
  vm.runInContext(`var payload = {meta: {contractVersion: 4, asOf: '2026-12-20'}, crews: [{
    unitId: '1', unitMetric: 0, trained: null, sizeHealthy: null, growthHealthy: null,
    leadershipHealthy: null, outdoorHealthy: null, unitLeaderTrained: null,
    committeeChairTrained: null, officersTrained: '2026-08-05', retentionHealthy: -7.1,
    renewalWorkflow: null}]}`, context);
  assert.doesNotThrow(() => vm.runInContext('validateData(payload)', context));
  for (const mutation of [
    'payload.meta.contractVersion = 3',
    'payload.crews[0].officersTrained = false',
    'payload.crews[0].retentionHealthy = false',
    'delete payload.crews[0].trained',
  ]) {
    assert.throws(() => vm.runInContext(`var broken = JSON.parse(JSON.stringify(payload)); ${mutation.replaceAll('payload', 'broken')}; validateData(broken)`, context));
  }
});
