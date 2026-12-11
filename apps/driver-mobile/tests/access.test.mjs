import test from 'node:test';
import assert from 'node:assert/strict';
import { loadAccess, messages } from '../access.mjs';

test('restored token bootstraps Django before checking the caller status', async () => {
  const calls = [];
  const status = { state: 'ready', eligible_vehicles: [{ id: 1, label: 'Test van' }] };
  const result = await loadAccess('https://api.example/', 'test-token', undefined, async (url, options) => {
    calls.push([url, options.method, options.headers.Authorization]);
    return { ok: true, json: async () => status };
  });
  assert.deepEqual(calls, [
    ['https://api.example/auth/session', 'POST', 'Bearer test-token'],
    ['https://api.example/driver/status', 'GET', 'Bearer test-token'],
  ]);
  assert.deepEqual(result, status);
  assert.notEqual(messages.pending, messages.vehicle_required);
});

test('network and identity failures never produce a review decision', async () => {
  for (const status of [401, 403, 409, 503]) {
    await assert.rejects(loadAccess('https://api.example', 'token', undefined, async () => ({ ok: false, status })));
  }
  await assert.rejects(loadAccess('https://api.example', 'token', undefined, async () => { throw new TypeError('Offline'); }));
});
