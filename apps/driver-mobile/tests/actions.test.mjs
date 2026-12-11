import test from 'node:test';
import assert from 'node:assert/strict';
import { sendAction } from '../actions.mjs';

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
