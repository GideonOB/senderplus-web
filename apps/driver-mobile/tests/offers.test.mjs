import test from 'node:test';
import assert from 'node:assert/strict';
import { dispatchApi, outcomes, position, reply, secondsLeft, sharedNotice } from '../offers.mjs';

test('shared messages use actual batch size including a single recipient', () => {
  assert.equal(sharedNotice(0), '');
  assert.match(sharedNotice(1), /1 other driver\./);
  for (const count of [2, 3, 4]) assert.equal(sharedNotice(count),
    'We shared this delivery with ' + count + ' other drivers. Kindly accept promptly if you can complete it.');
  assert.equal(outcomes.lost, 'This delivery has been accepted by another driver.');
});

test('countdown uses server time and monotonic elapsed duration', () => {
  const countdown = elapsed => secondsLeft('2026-01-01T10:02:30Z', '2026-01-01T10:00:00Z', elapsed);
  assert.equal(countdown(0), 150);
  assert.equal(countdown(149100), 1);
  assert.equal(countdown(150001), 0);
  assert.equal(countdown(-5000), 150);
});

test('foreground fixes require permission and device services, refresh never prompts', async () => {
  const calls = [];
  const gps = {
    requestForegroundPermissionsAsync: () => { calls.push('ask'); return { granted: false }; },
    getForegroundPermissionsAsync: () => ({ granted: true }),
    hasServicesEnabledAsync: () => false,
    Accuracy: { High: 4 },
    getCurrentPositionAsync: () => { calls.push('read'); return { timestamp: 0, coords: { latitude: 6, longitude: -1, accuracy: 12 } }; },
  };
  await assert.rejects(position(gps, true), /Allow foreground/);
  await assert.rejects(position(gps, false), /Turn on/);
  gps.hasServicesEnabledAsync = () => true;
  assert.deepEqual(await position(gps, false), { captured_at: '1970-01-01T00:00:00.000Z', latitude: 6, longitude: -1, accuracy: 12 });
  assert.deepEqual(calls, ['ask', 'read']);
});

test('a lost response is recovered by account using only a GET after restart', async () => {
  const data = new Map();
  const storage = { setItem: data.set.bind(data), getItem: data.get.bind(data), removeItem: data.delete.bind(data) };
  const calls = [];
  const api = dispatchApi('https://example.test/', 'token', async (url, options) => {
    assert.equal(options.headers.Authorization, 'Bearer token');
    calls.push([options.method, new URL(url).pathname]);
    if (options.method === 'POST') {
      assert.deepEqual(JSON.parse(options.body), { action: 'accept', request_id: 'key' });
      throw new Error('Disconnect');
    }
    return { ok: true, json: async () => ({ outcome: 'accepted' }) };
  });
  await assert.rejects(reply(api, storage, 'A', { id: 9, action: 'accept', request_id: 'key' }), /Disconnect/);
  assert.equal(await reply(api, storage, 'B'), null);
  assert.equal(await reply(api, storage, 'A'), 'accepted');
  assert.equal(await reply(api, storage, 'A'), null);
  assert.deepEqual(calls, [['POST', '/driver/offers/9/respond'], ['GET', '/driver/offers/9/responses/key']]);
});

test('denial and unknown receipts cannot confirm an offline action', async () => {
  const api = dispatchApi('https://example.test', 'token', async () => ({ status: 403, json: async () => ({}) }));
  await assert.rejects(api('offers'), /Eligibility/);
  const storage = { getItem: () => JSON.stringify({ id: 2, request_id: 'k' }) };
  assert.equal(await reply(async () => ({ outcome: null }), storage, 'A'), 'unknown');
});

test('a permission dialog that leaves the app inactive cannot start a GPS read', async () => {
  const gps = {
    requestForegroundPermissionsAsync: () => ({ granted: true }),
    hasServicesEnabledAsync: () => true,
    getCurrentPositionAsync: () => assert.fail('background read'),
  };
  await assert.rejects(position(gps, true, () => false), /Return to Sender/);
});
