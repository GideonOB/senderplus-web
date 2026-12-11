import test from 'node:test';
import assert from 'node:assert/strict';
import { recover, sendAction } from '../actions.mjs';

const input = { action: 'deliver', request_id: 'uuid', version: 2, revision: 7, device_time: 'now',
  photo: new Blob(['photo']) };

test('lost delivery response recovers by exact assignment, version and request ID', async () => {
  const calls = [];
  const receipt = await sendAction('https://api/', 'token', { id: 9 }, input, async (url, options) => {
    calls.push(url);
    assert.equal(options.headers.Authorization, 'Bearer token');
    if (options.method === 'POST') {
      assert.equal(options.body.get('revision'), '7');
      assert.equal(options.body.get('photo').size, 5);
      throw new Error('offline');
    }
    return { ok: true, json: async () => ({ action: 'deliver' }) };
  });
  assert.equal(receipt.action, 'deliver');
  assert.deepEqual(calls, ['https://api/driver/jobs/9/actions', 'https://api/driver/jobs/9/actions/2/uuid']);
});

test('a failed upload or stale job cannot confirm delivery', async () => {
  for (const status of [400, 403, 404, 409, 503]) {
    await assert.rejects(sendAction('api', 'token', { id: 9 }, input, async () => ({ status })));
  }
});

function stallUntilAborted(signal) {
  return new Promise((_, reject) => {
    signal.addEventListener('abort', () => reject(signal.reason), { once: true });
  });
}

test('a stalled receipt lookup after an upload timeout leaves confirmation retryable', async t => {
  t.mock.timers.enable({ apis: ['setTimeout'] });
  const lookupStarted = Promise.withResolvers();
  const confirmation = sendAction('https://api/', 'token', { id: 9 }, input, async (url, options) => {
    if (options.method === 'POST') return stallUntilAborted(options.signal);
    lookupStarted.resolve({ url, signal: options.signal });
    return stallUntilAborted(options.signal);
  });
  const rejected = assert.rejects(confirmation, /Confirmation check timed out\. Retry or refresh/);

  t.mock.timers.tick(30_000);
  const lookup = await lookupStarted.promise;
  assert.equal(lookup.url, 'https://api/driver/jobs/9/actions/2/uuid');
  assert.ok(lookup.signal);
  t.mock.timers.tick(9_999);
  assert.equal(lookup.signal.aborted, false);
  t.mock.timers.tick(1);
  await rejected;
  assert.equal(lookup.signal.aborted, true);

  const receipt = await sendAction('https://api/', 'token', { id: 9 }, input, async (_url, options) => {
    assert.equal(options.body.get('request_id'), input.request_id);
    return { ok: true, json: async () => ({ action: 'deliver' }) };
  });
  assert.equal(receipt.action, 'deliver');
});

test('a receipt lookup after reopening also times out while reading the body', async t => {
  t.mock.timers.enable({ apis: ['setTimeout'] });
  const bodyStarted = Promise.withResolvers();
  const pending = { id: 9, version: input.version, request_id: input.request_id };
  const confirmation = recover('https://api/', 'token', pending, async (_url, { signal }) => ({
    ok: true,
    json() {
      bodyStarted.resolve(signal);
      return stallUntilAborted(signal);
    },
  }));
  const rejected = assert.rejects(confirmation, /Confirmation check timed out/);

  const signal = await bodyStarted.promise;
  assert.ok(signal);
  t.mock.timers.tick(10_000);
  await rejected;
  assert.equal(signal.aborted, true);
});
