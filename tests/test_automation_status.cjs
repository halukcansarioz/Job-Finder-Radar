const test = require('node:test');
const assert = require('node:assert/strict');
const AutomationStatus = require('../automation-status.js');

test('completed run conclusions map to readable status and tone', () => {
  assert.deepEqual(AutomationStatus.describeRun({ status: 'completed', conclusion: 'success' }), {
    label: 'Başarılı', tone: 'success'
  });
  assert.deepEqual(AutomationStatus.describeRun({ status: 'completed', conclusion: 'failure' }), {
    label: 'Başarısız', tone: 'error'
  });
  assert.equal(AutomationStatus.describeRun({ status: 'completed', conclusion: 'cancelled' }).tone, 'warning');
  assert.equal(AutomationStatus.describeRun({ status: 'completed', conclusion: 'timed_out' }).tone, 'error');
  assert.equal(AutomationStatus.describeRun({ status: 'completed', conclusion: 'action_required' }).tone, 'warning');
});

test('queued and in-progress workflow states remain distinguishable', () => {
  assert.equal(AutomationStatus.describeRun({ status: 'queued' }).label, 'Sırada bekliyor');
  assert.equal(AutomationStatus.describeRun({ status: 'in_progress' }).label, 'Çalışıyor');
  assert.equal(AutomationStatus.describeRun({ status: 'waiting' }).label, 'Onay bekliyor');
});

test('missing or unknown runs have safe fallback labels', () => {
  assert.equal(AutomationStatus.describeRun(null).label, 'Henüz çalıştırma yok');
  assert.equal(AutomationStatus.describeRun({ status: 'unexpected' }).tone, 'info');
  assert.equal(AutomationStatus.describeRun({ status: 'completed', conclusion: 'custom' }).tone, 'muted');
});

test('timestamps are formatted for Turkey and malformed values are handled', () => {
  const formatted = AutomationStatus.formatTimestamp('2026-12-31T10:00:00Z');
  assert.match(formatted, /31/);
  assert.match(formatted, /13:00/);
  assert.equal(AutomationStatus.formatTimestamp('not-a-date'), 'Tarih bilgisi geçersiz');
  assert.equal(AutomationStatus.formatTimestamp(''), 'Tarih bilgisi yok');
});

test('event labels are localized with a fallback for unknown events', () => {
  assert.equal(AutomationStatus.describeEvent('schedule'), 'Zamanlanmış');
  assert.equal(AutomationStatus.describeEvent('workflow_dispatch'), 'Manuel');
  assert.equal(AutomationStatus.describeEvent('something_new'), 'something_new');
});

test('fetchLatestRun requests GitHub JSON and returns the newest run', async () => {
  let calledUrl = '';
  let options = null;
  const expected = { id: 123, status: 'completed', conclusion: 'success' };
  const run = await AutomationStatus.fetchLatestRun('https://example.test/runs', async (url, opts) => {
    calledUrl = url;
    options = opts;
    return { ok: true, json: async () => ({ workflow_runs: [expected] }) };
  });
  assert.equal(calledUrl, 'https://example.test/runs');
  assert.equal(options.headers.Accept, 'application/vnd.github+json');
  assert.equal(options.cache, 'no-store');
  assert.deepEqual(run, expected);
});

test('fetchLatestRun handles no matching runs and invalid API responses', async () => {
  assert.equal(await AutomationStatus.fetchLatestRun('/runs', async () => ({
    ok: true, json: async () => ({ workflow_runs: [] })
  })), null);
  await assert.rejects(
    () => AutomationStatus.fetchLatestRun('/runs', async () => ({ ok: false })),
    /GitHub Actions verisi alınamadı/
  );
  await assert.rejects(
    () => AutomationStatus.fetchLatestRun('/runs', async () => ({ ok: true, json: async () => ({ runs: [] }) })),
    /beklenen biçimde değil/
  );
});

test('loadLatestRuns reports scanner and test workflow results independently', async () => {
  const calls = [];
  const results = await AutomationStatus.loadLatestRuns(async url => {
    calls.push(url);
    if (url.includes('/475234114/')) {
      return { ok: true, json: async () => ({ workflow_runs: [{ id: 1, status: 'completed', conclusion: 'success' }] }) };
    }
    return { ok: true, json: async () => ({ workflow_runs: [{ id: 2, status: 'in_progress' }] }) };
  });
  assert.equal(calls.length, 2);
  assert.equal(results.scanner.run.id, 1);
  assert.equal(results.tests.run.id, 2);
  assert.equal(results.scanner.error, null);
});

test('loadLatestRuns degrades gracefully when one GitHub endpoint is unavailable', async () => {
  const results = await AutomationStatus.loadLatestRuns(async url => {
    if (url.includes('/475234114/')) throw new Error('network');
    return { ok: true, json: async () => ({ workflow_runs: [] }) };
  });
  assert.match(results.scanner.error, /ulaşılamıyor/);
  assert.equal(results.tests.run, null);
  assert.equal(results.tests.error, null);
});

test('workflow IDs point to the public repository automation workflows', () => {
  assert.equal(AutomationStatus.WORKFLOWS.scanner.id, 475234114);
  assert.equal(AutomationStatus.WORKFLOWS.tests.id, 475398136);
  assert.ok(AutomationStatus.WORKFLOWS.scanner.endpoint.includes("halukcansarioz/Job-Finder-Radar"));
});

test('init uses the ambient browser root for document and fetch defaults', async () => {
  const previousDocument = globalThis.document;
  const previousFetch = globalThis.fetch;
  const requested = [];

  globalThis.document = { getElementById: () => null };
  globalThis.fetch = async url => {
    requested.push(url);
    return { ok: true, json: async () => ({ workflow_runs: [] }) };
  };

  try {
    const refresh = AutomationStatus.init();
    assert.equal(typeof refresh, 'function');
    await new Promise(resolve => setImmediate(resolve));
    const results = await refresh();
    assert.deepEqual(Object.keys(results).sort(), ['scanner', 'tests']);
    assert.equal(requested.length, 4);
  } finally {
    if (previousDocument === undefined) delete globalThis.document;
    else globalThis.document = previousDocument;
    if (previousFetch === undefined) delete globalThis.fetch;
    else globalThis.fetch = previousFetch;
  }
});
