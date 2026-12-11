import test from 'node:test';
import assert from 'node:assert/strict';
import { driverSession } from '../access.mjs';

const ready = { state: 'ready', eligible_vehicles: [{ id: 1, label: 'Test van' }] };
const suspended = { state: 'suspended', eligible_vehicles: [] };

function harness() {
  const calls = [];
  let session;
  let reply = () => ({ ok: true, json: async () => ready });
  async function request(url, { method, headers }) {
    const path = new URL(url).pathname;
    calls.push([method, path, headers.Authorization]);
    return reply(path);
  }
  return {
    calls,
    signIn(id, token) {
      session = driverSession(session, { user: { id }, access_token: token }, 'https://api.example/', request);
    },
    signOut() { session = driverSession(session, null); },
    refresh() { return session.loadAccess(session.token); },
    respond(fn) { reply = fn; },
  };
}

const setup = token => ['POST', '/auth/session', 'Bearer ' + token];
const status = token => ['GET', '/driver/status', 'Bearer ' + token];

test('sign-in establishes identity once, then refresh and token rotation read current approvals', async () => {
  const app = harness();
  app.signIn('fleet', 'first');
  assert.deepEqual(await app.refresh(), { status: ready });
  app.respond(() => ({ ok: true, json: async () => suspended }));
  assert.deepEqual(await app.refresh(), { status: suspended });
  app.signIn('fleet', 'rotated');
  assert.deepEqual(await app.refresh(), { status: suspended });
  assert.deepEqual(app.calls, [setup('first'), status('first'), status('first'), status('rotated')]);
});

test('account switches and sign-out followed by same-account restoration require fresh setup', async () => {
  const app = harness();
  app.signIn('fleet', 'a');
  await app.refresh();
  app.signIn('partner', 'b');
  await app.refresh();
  app.signOut();
  app.signIn('partner', 'c');
  await app.refresh();
  assert.deepEqual(app.calls, [setup('a'), status('a'), setup('b'), status('b'), setup('c'), status('c')]);
});

test('linking conflicts leave setup retryable; offline refresh replaces clearance with a retry', async () => {
  const app = harness();
  app.signIn('fleet', 'a');
  app.respond(() => ({ ok: false, status: 409 }));
  assert.deepEqual(await app.refresh(), { denied: true, error: 'Your existing account needs linking. Contact Sender+ support.' });
  app.respond(() => ({ ok: true, json: async () => ready }));
  assert.deepEqual(await app.refresh(), { status: ready });
  app.respond(() => { throw new TypeError('Offline'); });
  const offline = await app.refresh();
  assert.match(offline.error, /retry/i);
  assert.equal(offline.status, undefined);
  app.respond(() => ({ ok: true, json: async () => suspended }));
  assert.deepEqual(await app.refresh(), { status: suspended });
  assert.deepEqual(app.calls, [setup('a'), setup('a'), status('a'), status('a'), status('a')]);
});
