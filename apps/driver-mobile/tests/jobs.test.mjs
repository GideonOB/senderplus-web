import test from 'node:test';
import assert from 'node:assert/strict';
import { getJobData, jobCache, pickupDirections } from '../jobs.mjs';

test('Google Maps uses a confirmed pin or the recorded address and locality', () => {
  const pickup = { address: 'Shop #2', area: 'Osu', region: 'Greater Accra', gps: 'GA-123-4567' };
  const destination = p => new URL(pickupDirections(p)).searchParams.get('destination');
  assert.equal(destination(pickup), 'Shop #2, Osu, Greater Accra');
  assert.equal(destination({ ...pickup, pin: [5.56, -0.18] }), '5.56,-0.18');
  assert.equal(pickupDirections({}), null);
});

test('restart restores only current account summaries; revocation, switch and logout clear the cache', async () => {
  const disk = new Map();
  const store = { getItem: key => disk.get(key), setItem: (key, value) => disk.set(key, value),
    removeItem: key => disk.delete(key) };
  let cache = jobCache(store);
  const synced = Date.now();
  await cache.select('a');
  await cache.save('a', [{ id: 3, tracking: 'REF', phone: 'private' }], synced);
  cache = jobCache(store);
  await cache.select('a');
  assert.deepEqual(await cache.read('a'), { account: 'a', synced, jobs: [{ id: 3, tracking: 'REF' }] });
  await cache.save('a', [], synced);
  assert.deepEqual((await cache.read('a')).jobs, []);
  await cache.select('b');
  await cache.save('a', [{ id: 3, tracking: 'REF' }], synced);
  assert.equal(await cache.read('b'), null);
  await cache.save('b', [], synced);
  await cache.select(null);
  assert.equal(disk.size, 0);
});

test('list and detail use current bearer without session setup and distinguish denial from outages', async () => {
  const calls = [];
  const request = (url, options) => {
    calls.push([url, options.headers.Authorization]);
    return url.endsWith('/3') ? { status: 404 } : { ok: true, json: async () => [] };
  };
  assert.deepEqual(await getJobData('https://api/', 'a', null, undefined, request), { data: [] });
  assert.deepEqual(await getJobData('https://api/', 'b', 3, undefined, request), { revoked: true });
  assert.deepEqual(calls, [['https://api/driver/jobs', 'Bearer a'], ['https://api/driver/jobs/3', 'Bearer b']]);
  await assert.rejects(getJobData('https://api/', 'b', 3, undefined, () => ({ status: 503 })));
});
