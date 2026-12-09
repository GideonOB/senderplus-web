const { expect } = require('@playwright/test');
const apiOrigin = 'http://127.0.0.1:8000';
const apiHeaders = { 'access-control-allow-origin': '*', 'access-control-allow-headers': '*' };

// Exercise the real browser SDK and React routes without contacting live Auth/API.
async function mockServices(context) {
  const user = {
    id: '11111111-1111-4111-8111-111111111111', aud: 'authenticated', role: 'authenticated',
    email: 'ama@example.com', email_confirmed_at: '2026-11-19T12:00:00Z',
    is_anonymous: false, user_metadata: {},
  };
  let nextAccount = null;
  const profile = {
    first_name: 'Ama', last_name: 'Boateng', email: user.email, gender: 'female',
    phone_number: '0241234567', street: '1 Main Street', city: 'Accra', region: 'Greater Accra',
    ghana_post_gps: '', roles: ['customer'], profile_picture: null, email_verified: true,
  };
  const observed = { bootstrapCount: 0, refreshCount: 0, switchAccount: (account) => { nextAccount = account; } };
  const token = () => [
    Buffer.from(JSON.stringify({ alg: 'ES256', kid: 'test' })).toString('base64url'),
    Buffer.from(JSON.stringify({ sub: user.id, exp: Math.floor(Date.now() / 1000) + 3600,
      iat: Math.floor(Date.now() / 1000), role: 'authenticated', aud: 'authenticated', is_anonymous: false })).toString('base64url'),
    'mock-signature',
  ].join('.');
  const headers = { 'access-control-allow-origin': '*', 'access-control-allow-headers': '*' };
  await context.route('https://senderplus-test.supabase.co/**', async route => {
    const request = route.request();
    const url = new URL(request.url());
    if (request.method() === 'OPTIONS') return route.fulfill({ status: 200, headers });
    let body = {};
    if (url.pathname.endsWith('/signup')) {
      observed.signup = request.postDataJSON(); body = { user };
    } else if (url.pathname.endsWith('/token')) {
      if (url.searchParams.get('grant_type') === 'password' && nextAccount) Object.assign(user, nextAccount);
      if (url.searchParams.get('grant_type') === 'refresh_token') observed.refreshCount++;
      if (url.searchParams.get('grant_type') === 'pkce') {
        const exchange = request.postDataJSON();
        observed.recoveryExchanges = (observed.recoveryExchanges || 0) + 1;
        if (!exchange.code_verifier || exchange.auth_code !== 'recovery-code' || observed.recoveryExchanges > 1) {
          return route.fulfill({ status: 400, headers, json: { code: 'flow_state_not_found', msg: 'Expired or used' } });
        }
      }
      body = { access_token: token(), refresh_token: 'fake-refresh-token', expires_in: 3600, token_type: 'bearer', user };
    } else if (url.pathname.endsWith('/recover')) {
      observed.recoveryRequest = { body: request.postDataJSON(), redirect: url.searchParams.get('redirect_to') };
    } else if (url.pathname.endsWith('/user')) {
      if (request.method() === 'PUT') observed.password = request.postDataJSON();
      body = user;
    } else if (url.pathname.endsWith('/logout')) {
      return route.fulfill({ status: 204, headers });
    }
    await route.fulfill({ status: 200, contentType: 'application/json', headers, body: JSON.stringify(body) });
  });
  await context.route('http://127.0.0.1:8000/**', async route => {
    if (route.request().method() === 'OPTIONS') return route.fulfill({ status: 200, headers });
    if (new URL(route.request().url()).pathname === '/media-policy') {
      expect(route.request().headers()).not.toHaveProperty('authorization');
      return route.fulfill({ headers, json: { max_input_bytes: 10485760, formats: ['JPEG', 'PNG', 'WEBP', 'GIF'] } });
    }
    expect(route.request().headers().authorization).toMatch(/^Bearer /);
    if (new URL(route.request().url()).pathname.startsWith('/deliveries')) {
      return route.fulfill({ status: 404, headers });
    }
    const path = new URL(route.request().url()).pathname;
    if (path === '/dashboard') return route.fulfill({ headers, json: { counts: { total: 0, active: 0, completed: 0 }, recent: [], active: [] } });
    if (path === '/business-profiles') return route.fulfill({ headers, json: { count: 0, results: [] } });
    const isBootstrap = route.request().url().endsWith('/auth/session');
    if (isBootstrap) observed.bootstrapCount++;
    await route.fulfill({ status: 200, contentType: 'application/json', headers,
      body: JSON.stringify(isBootstrap ? { profile } : profile) });
  });
  return observed;
}

async function completeSignIn(page, next) {
  await page.locator('#identifier').fill('ama@example.com');
  await page.locator('#password').fill('TestPassword123!');
  await page.getByRole('button', { name: 'Log In', exact: true }).click();
  await expect(page).toHaveURL(next);
}

async function signIn(page) {
  await page.goto('/login');
  await completeSignIn(page, '/home');
}

async function fillBooking(page, role, purpose = 'personal') {
  await page.locator(`input[name="booking_role"][value="${role}"]`).check();
  await page.locator(`input[name="purpose"][value="${purpose}"]`).check();
  if (role === 'sender') await expect(page.getByLabel('Pickup contact name')).toHaveValue('Ama Boateng');
  if (role === 'recipient') await expect(page.getByLabel('Delivery contact name')).toHaveValue('Ama Boateng');
  await page.getByLabel('Pickup contact name').fill('Pickup contact');
  await page.getByLabel('Ghana pickup phone').fill('024 123 4567');
  await page.locator('#sender_address').fill('Actual collection location');
  await page.getByLabel('Pickup town or area').fill('Test area');
  await page.getByLabel('Delivery contact name').fill('Recipient contact');
  await page.getByLabel('Ghana delivery phone').fill('+233551234567');
  await page.locator('#recipient_address').fill('Actual drop-off location');
  await page.getByLabel('Delivery town or area').fill('Test area');
  await page.getByLabel('What’s in the package?').fill('Books');
  await page.getByLabel('Approximate packed size').selectOption('small');
  await page.getByLabel('Number of parcels').fill('2');
  await page.getByLabel('Do you know the total packed weight?').selectOption('false');
  await page.getByLabel('Estimated total contents value (GHS)').fill('0');
}

module.exports = { apiHeaders, apiOrigin, completeSignIn, fillBooking, mockServices, signIn };
