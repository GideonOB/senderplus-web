import test from 'node:test';
import assert from 'node:assert/strict';
import { getJobData, jobCache, manualDirections, pickupDirections, resumePickup, reviewedDirections, routeIsCurrent, stopDirections } from '../jobs.mjs';

test('Google Maps uses a confirmed pin or the recorded address and locality', () => {
  const pickup = { address: 'Shop #2', area: 'Osu', region: 'Greater Accra', gps: 'GA-123-4567' };
  const destination = p => new URL(stopDirections(p)).searchParams.get('destination');
  assert.equal(destination(pickup), 'Shop #2, Osu, Greater Accra');
  assert.equal(destination({ ...pickup, pin: [5.56, -0.18] }), '5.56,-0.18');
  assert.equal(stopDirections({}), null);
});

const job = {
  id: 7, version: 2, revision: 4,
  pickup: { pin: [5.51, -0.19], address: 'Original gate' },
  delivery: { pin: [5.51, -0.12], address: 'Original hall', phone: 'private' },
  reviewed_route: { id: 9, waypoints: [[5.52, -0.17], [5.51, -0.14]] },
};

test('delivery uses the reviewed origin and ordered stops without sending private notes to Maps', () => {
  const { points, sections } = reviewedDirections(job);
  assert.deepEqual(points, [job.pickup.pin, ...job.reviewed_route.waypoints, job.delivery.pin]);
  assert.equal(sections.length, 1);
  const link = new URL(sections[0].url);
  assert.equal(link.origin + link.pathname, 'https://www.google.com/maps/dir/');
  assert.deepEqual(Object.fromEntries(link.searchParams), {
    api: '1', travelmode: 'driving', origin: '5.51,-0.19', destination: '5.51,-0.12',
    waypoints: '5.52,-0.17|5.51,-0.14',
  });
  assert.match(link.search, /%7C/);
  assert.equal(new URL(stopDirections(job.pickup)).searchParams.has('waypoints'), false);
});

test('long routes retain every point across connected mobile Maps sections, including exact limits', () => {
  for (const count of [0, 1, 3, 4, 7, 8, 12]) {
    const waypoints = Array.from({ length: count }, (_, i) => [5.52, -0.18 + i / 1000]);
    const { sections } = reviewedDirections({ ...job, reviewed_route: { id: 9, waypoints } });
    assert.equal(sections.length, Math.ceil((count + 1) / 4));
    const path = [job.pickup.pin.join(',')];
    for (const { url, start, end } of sections) {
      const params = new URL(url).searchParams;
      assert.equal(start, path.length - 1);
      assert.equal(params.get('origin'), path.at(-1));
      const via = params.has('waypoints') ? params.get('waypoints').split('|') : [];
      assert.ok(via.length <= 3);
      path.push(...via, params.get('destination'));
      assert.equal(end, path.length - 1);
    }
    assert.deepEqual(path, [job.pickup.pin, ...waypoints, job.delivery.pin].map(pin => pin.join(',')));
  }
});

test('pending, missing or invalid routes never fall back to a direct delivery link', () => {
  for (const change of [
    { route_review_required: true }, { reviewed_route: undefined }, { reviewed_route: null },
    { reviewed_route: { id: 9 } }, { reviewed_route: { id: 9, waypoints: [[5, 181]] } },
    { pickup: { address: 'Gate B', estimate: [5.51, -0.19] } }, { delivery: { pin: ['5', -1] } },
  ]) assert.equal(reviewedDirections({ ...job, ...change }), null);
});

test('a fresh assignment and route check rejects revisions, restrictions, revoked access and outages', async () => {
  const check = response => routeIsCurrent('https://api', 'token', job, undefined, async url => {
    assert.equal(url, 'https://api/driver/jobs/7');
    return response;
  });
  const fresh = changes => check({ ok: true, json: async () => ({ ...job, ...changes }) });
  assert.equal(await fresh({}), true);
  for (const change of [
    { version: 3 }, { revision: 5 }, { reviewed_route: { ...job.reviewed_route, id: 10 } },
    { reviewed_route: null, route_review_required: true },
  ]) assert.equal(await fresh(change), false);
  assert.equal(await check({ status: 404 }), false);
  await assert.rejects(check({ status: 503 }));
});

test('restart restores only current account summaries; revocation, switch and logout clear the cache', async () => {
  const disk = new Map();
  const store = { getItem: key => disk.get(key), setItem: (key, value) => disk.set(key, value),
    removeItem: key => disk.delete(key) };
  let cache = jobCache(store);
  const synced = Date.now();
  await cache.select('a');
  await cache.save('a', [{ ...job, id: 3, tracking: 'REF', phone: 'private' }], synced);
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

test('standalone stops ignore estimates and retain every manual cue without lookup', () => {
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

const approaching = { ...job, stage: 'assigned', approach_review_required: false,
  reviewed_approach: { id: 'detour', origin: [5.55, -0.15],
    waypoints: [[5.55, -0.16], [5.55, -0.17], [5.55, -0.18], [5.55, -0.19]] } };

test('approach preserves origin and ordered sections independently of delivery', () => {
  const route = pickupDirections(approaching);
  assert.equal(route.sections.length, 2);
  const [first, second] = route.sections.map(({ url }) => new URL(url).searchParams);
  assert.equal(first.get('origin'), '5.55,-0.15');
  assert.equal(first.get('waypoints'), '5.55,-0.16|5.55,-0.17|5.55,-0.18');
  assert.equal(first.get('destination'), '5.55,-0.19');
  assert.equal(second.get('origin'), first.get('destination'));
  assert.equal(second.get('destination'), job.pickup.pin.join(','));
  assert.deepEqual(reviewedDirections(approaching), reviewedDirections(job));
  assert.equal(pickupDirections({ ...approaching, reviewed_approach: null }).sections[0].url, stopDirections(job.pickup));
});

test('approach never falls back after clearance or route changes', async () => {
  const fresh = changes => routeIsCurrent('https://api', 'token', approaching, undefined,
    async () => ({ ok: true, json: async () => ({ ...approaching, ...changes }) }), true);
  assert.equal(await fresh({}), true);
  for (const change of [{ stage: 'collected' }, { approach_review_required: true },
    { reviewed_approach: undefined }, { reviewed_approach: { id: 'detour', waypoints: [] } }]) {
    assert.equal(pickupDirections({ ...approaching, ...change }), null);
    assert.equal(await fresh(change), false);
  }
  assert.equal(await fresh({ reviewed_approach: null }), false);
  assert.equal(await fresh({ reviewed_approach: { ...approaching.reviewed_approach, id: 'revision' } }), false);
});

test('Maps reopens at the verified position with only the remaining stops', async () => {
  const resume = data => resumePickup('https://api', 'token', approaching, undefined,
    async () => ({ ok: true, json: async () => data }));
  const fresh = { ...approaching, reviewed_approach: {
    id: 'detour', origin: [5.55, -0.175], waypoints: [[5.55, -0.18], [5.55, -0.19]],
  } };
  const mid = new URL(await resume(fresh)).searchParams;
  assert.equal(mid.get('origin'), '5.55,-0.175');
  assert.equal(mid.get('waypoints'), '5.55,-0.18|5.55,-0.19');
  const end = new URL(await resume({ ...fresh, reviewed_approach: {
    id: 'detour', origin: [5.55,-0.19], waypoints: [],
  } })).searchParams;
  assert.equal(end.get('origin'), '5.55,-0.19');
  assert.equal(end.has('waypoints'), false);
  assert.equal(end.get('destination'), job.pickup.pin.join(','));
  for (const change of [{ version: 81 }, { approach_review_required: true },
    { reviewed_approach: { ...fresh.reviewed_approach, id: 'replacement' } },
    { reviewed_route: null }, { stage: 'arrived' }]) assert.equal(await resume({ ...fresh, ...change }), null);
});
