import test from 'node:test';
import assert from 'node:assert/strict';
import { getJobData, jobCache, manualDirections, stopDirections } from '../jobs.mjs';

test('Google Maps uses a confirmed pin or the recorded address and locality', () => {
  const pickup = { address: 'Shop #2', area: 'Osu', region: 'Greater Accra', gps: 'GA-123-4567' };
  const destination = p => new URL(stopDirections(p)).searchParams.get('destination');
  assert.equal(destination(pickup), 'Shop #2, Osu, Greater Accra');
  assert.equal(destination({ ...pickup, pin: [5.56, -0.18] }), '5.56,-0.18');
  assert.equal(stopDirections({}), null);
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

test('delivery uses the confirmed pin only and retains every manual cue without lookup', () => {
  const stop = { address: 'Main Road', area: 'Adum', estimate: [6.64, -1.68], gps: 'AK-123-9876',
    entrance: 'Gate B', landmark: 'Blue kiosk', instructions: 'Call on arrival' };
  const destination = value => new URL(stopDirections(value)).searchParams.get('destination');
  assert.equal(destination(stop), 'Main Road, Adum');
  assert.equal(destination({ ...stop, pin: [6.66, -1.6] }), '6.66,-1.6');
  assert.deepEqual(manualDirections(stop), ['Main Road, Adum', 'Entrance · Gate B', 'Landmark · Blue kiosk',
    'GhanaPostGPS · AK-123-9876', 'Call on arrival']);
  assert.equal(stopDirections({ gps: stop.gps }), null);
  assert.ok(manualDirections({ gps: stop.gps }).includes('GhanaPostGPS · AK-123-9876'));
});
