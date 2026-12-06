const { test, expect } = require('@playwright/test');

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
    const isBootstrap = route.request().url().endsWith('/auth/session');
    if (isBootstrap) observed.bootstrapCount++;
    await route.fulfill({ status: 200, contentType: 'application/json', headers,
      body: JSON.stringify(isBootstrap ? { profile } : profile) });
  });
  return observed;
}

test('signup uses email confirmation and does not copy passwords into metadata', async ({ page, context }) => {
  const observed = await mockServices(context);
  await page.goto('/signup?next=%2Fprofile');
  await page.getByLabel('Name', { exact: true }).fill('Ama Boateng');
  await expect(page.locator('#username')).toHaveCount(0);
  await page.locator('#phone_number').fill('+44 20 7946 0123');
  await expect(page.getByLabel('Street address')).toHaveCount(0);
  await page.locator('#email').fill('ama@example.com');
  await page.locator('#password').fill('TestPassword123!');
  await page.locator('button[type=submit]').click();
  await expect(page).toHaveURL(/\/confirm$/);
  await expect(page.getByRole('heading', { name: 'Check your email' })).toBeVisible();
  expect(observed.signup.data.first_name).toBe('Ama');
  expect(observed.signup.data.phone_number).toBe('+442079460123');
  expect(observed.signup.data.gender).toBe('');
  expect(observed.signup.data).not.toHaveProperty('password');
});

test('login, reload, password update, token refresh and logout protect customer pages', async ({ page, context }) => {
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  const observed = await mockServices(context);
  await page.goto('/login?next=%2Fprofile');
  await page.locator('#identifier').fill('ama@example.com');
  await page.locator('#password').fill('TestPassword123!');
  await page.getByRole('button', { name: 'Log In', exact: true }).click();
  await expect(page).toHaveURL(/\/profile$/);
  await expect(page.getByText('Ama Boateng', { exact: true }).first()).toBeVisible();
  await page.reload();
  await expect(page.getByRole('heading', { name: 'Change password', exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Send verification code', exact: true }).click();
  await page.locator('#current_password').fill('TestPassword123!');
  await page.locator('#new_password').fill('UpdatedPassword123!');
  await page.locator('#password_code').fill('123456');
  await page.getByRole('button', { name: 'Update password', exact: true }).click();
  await expect(page.getByText('Password changed successfully.', { exact: true })).toBeVisible();
  expect(observed.password.current_password).toBe('TestPassword123!');
  expect(observed.password.nonce).toBe('123456');
  await page.evaluate(() => {
    for (let i = 0; i < localStorage.length; i++) {
      const key = localStorage.key(i);
      if (key.endsWith('-auth-token')) {
        const value = JSON.parse(localStorage.getItem(key)); value.expires_at = 1;
        localStorage.setItem(key, JSON.stringify(value));
      }
    }
  });
  await page.reload();
  await expect(page.getByRole('heading', { name: 'Change password', exact: true })).toBeVisible();
  expect(observed.refreshCount).toBeGreaterThan(0);
  await page.getByRole('button', { name: 'Open settings', exact: true }).click();
  await page.getByRole('button', { name: 'Log out', exact: true }).click();
  await expect(page).toHaveURL(/\/login$/);
  await page.goto('/profile');
  await expect(page).toHaveURL(/\/login\?next=/);
  expect(errors).toEqual([]);
  // A profile effect accidentally depending on its own response causes a fetch loop.
  expect(observed.bootstrapCount).toBeLessThan(20);
});

const apiOrigin = 'http://127.0.0.1:8000';
const publicTracking = {
  tracking_id: 'own12345',
  status: 'en_route_campus',
  status_display: 'Package in our van en route to campus',
  created_at: '2026-11-19T12:00:00Z',
  updated_at: '2026-11-20T12:00:00Z',
};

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

async function mockTracking(context, body = publicTracking) {
  await context.route(`${apiOrigin}/track/${publicTracking.tracking_id}`, async route => {
    expect(route.request().headers()).not.toHaveProperty('authorization');
    await route.fulfill({ json: body, headers: { 'access-control-allow-origin': '*' } });
  });
}

async function trackFromForm(page) {
  await page.getByRole('button', { name: 'Track Package', exact: true }).click();
  const result = page.getByRole('region', { name: 'Tracking result' });
  await expect(result.getByText(publicTracking.tracking_id, { exact: true })).toBeVisible();
  await expect(result.locator('[aria-current=step]')).toContainText(publicTracking.status_display);
  await expect(result.locator('time')).toHaveAttribute('datetime', publicTracking.updated_at);
  await expect(result.getByText(/sender|recipient name|estimate/i)).toHaveCount(0);
  await expect(result.getByRole('button', { name: 'Advance Status' })).toHaveCount(0);
  return result;
}

test('guests can track a package and private delivery pages require sign-in', async ({ page, context }) => {
  await mockServices(context);
  await mockTracking(context);
  await context.route(`${apiOrigin}/deliveries/own12345`, async route => {
    const headers = { 'access-control-allow-origin': '*', 'access-control-allow-headers': '*' };
    if (route.request().method() === 'OPTIONS') return route.fulfill({ status: 200, headers });
    expect(route.request().headers().authorization).toMatch(/^Bearer /);
    await route.fulfill({
      json: { ...publicTracking, package_name: 'Booked parcel', weight: '2.00' },
      headers,
    });
  });
  await page.goto('/');
  await page.getByRole('link', { name: 'Track a package' }).click();
  await page.getByLabel('Tracking ID').fill(publicTracking.tracking_id);
  const result = await trackFromForm(page);
  await expect(result.getByRole('button', { name: 'Advance Status' })).toHaveCount(0);
  await expect(result.getByRole('img')).toHaveCount(0);

  await page.goto('/deliveries');
  await expect(page).toHaveURL(/\/login\?next=%2Fdeliveries$/);
  await page.goto('/deliveries/own12345?page=2');
  await expect(page).toHaveURL(/\/login\?next=%2Fdeliveries%2Fown12345%3Fpage%3D2$/);
  await completeSignIn(page, '/deliveries/own12345?page=2');
  await expect(page.getByRole('heading', { name: 'Booked parcel' })).toBeVisible();
});

const photoBytes = Buffer.from('R0lGODlhAQABAIAAAP///wAAACH5BAEAAAAALAAAAAABAAEAAAICRAEAOw==', 'base64');
const photoPath = '/uploads/package_photos/booking.gif';
const apiHeaders = { 'access-control-allow-origin': '*', 'access-control-allow-headers': '*' };

test('booking uploads a photo and tracking displays it only through the private delivery request', async ({ page, context }) => {
  await mockServices(context);
  // A staged frontend rollout may briefly encounter the earlier tracking payload.
  const privateSender = 'Private sender';
  await mockTracking(context, { ...publicTracking, sender_name: privateSender, photo_url: '/private.jpg' });
  await context.route(`${apiOrigin}/deliveries/${publicTracking.tracking_id}`, async route => {
    if (route.request().method() === 'OPTIONS') return route.fulfill({ status: 200, headers: apiHeaders });
    expect(route.request().headers().authorization).toMatch(/^Bearer /);
    await route.fulfill({ headers: apiHeaders, json: { ...publicTracking, package_name: 'Books', photo_url: photoPath } });
  });
  await context.route(`${apiOrigin}${photoPath}`, route => route.fulfill({ contentType: 'image/gif', body: photoBytes }));
  let bookingData;
  await context.route(`${apiOrigin}/submit-package`, async route => {
    const request = route.request();
    const headers = { 'access-control-allow-origin': '*', 'access-control-allow-headers': '*' };
    if (request.method() === 'OPTIONS') {
      await route.fulfill({ status: 200, headers });
      return;
    }
    expect(request.method()).toBe('POST');
    expect(request.headers().authorization).toMatch(/^Bearer /);
    expect(request.headers()['content-type']).toMatch(/^multipart\/form-data; boundary=/);
    bookingData = request.postData();
    await route.fulfill({ json: { tracking_id: publicTracking.tracking_id }, headers });
  });

  await signIn(page);
  await page.getByRole('button', { name: 'Book a delivery' }).click();
  await fillBooking(page, 'bus_to_campus', 'sender');
  const upload = { name: 'booking.gif', mimeType: 'image/gif', buffer: photoBytes };
  await page.getByLabel(/Parcel photo/).setInputFiles(upload);
  await expect(page.getByRole('img', { name: 'Selected parcel photo preview' })).toBeVisible();
  await page.getByRole('button', { name: 'Remove photo' }).click();
  await expect(page.getByRole('img', { name: 'Selected parcel photo preview' })).toHaveCount(0);
  await page.getByLabel(/Parcel photo/).setInputFiles(upload);
  await page.getByRole('button', { name: 'Review booking' }).click();
  await expect(page.getByRole('heading', { name: 'Review your booking' })).toBeFocused();
  await expect(page.getByText(/GH[₵ȻS].*0\.00/)).toBeVisible();
  await page.getByRole('button', { name: 'Edit details' }).click();
  await expect(page.getByLabel('Parcel name')).toHaveValue('Books');
  await page.getByRole('button', { name: 'Review booking' }).click();
  await page.getByRole('button', { name: 'Confirm and submit' }).click();
  await expect(page).toHaveURL(/\/deliveries\/own12345$/);
  await expect(page.getByText(publicTracking.tracking_id, { exact: true })).toBeVisible();
  expect(bookingData).toContain('name="sender_name"');
  expect(bookingData).not.toContain('booked_by');
  expect(bookingData).toContain('name="photo"; filename="booking.gif"');

  await page.reload();
  await expect(page.getByRole('heading', { name: 'Books' })).toBeVisible();
  await page.getByRole('link', { name: 'Track this delivery' }).click();
  await expect(page.getByLabel('Tracking ID')).toHaveValue(publicTracking.tracking_id);
  const result = await trackFromForm(page);
  await expect(result.getByText(privateSender)).toHaveCount(0);
  const photo = result.getByRole('img', { name: 'Uploaded package' });
  await expect(photo).toHaveAttribute('src', `${apiOrigin}${photoPath}`);
  await expect.poll(() => photo.evaluate(image => image.naturalWidth)).toBeGreaterThan(0);
  await result.getByRole('link', { name: 'View delivery details' }).click();
  await expect(page).toHaveURL(`/deliveries/${publicTracking.tracking_id}`);
  await expect(page.getByRole('img', { name: 'Uploaded package' })).toBeVisible();
});

test('tracking clears private photos for other deliveries and cross-tab logout, including late responses', async ({ page, context }) => {
  await mockServices(context);
  await mockTracking(context);
  const otherId = 'other123';
  await context.route(`${apiOrigin}/track/${otherId}`, route => route.fulfill({
    headers: apiHeaders, json: { ...publicTracking, tracking_id: otherId },
  }));
  const pending = Promise.withResolvers();
  const started = Promise.withResolvers();
  const finished = Promise.withResolvers();
  let delayOwnPhoto = false;
  let privateRequests = 0;
  await context.route(`${apiOrigin}/deliveries/*`, async route => {
    if (route.request().method() === 'OPTIONS') return route.fulfill({ status: 200, headers: apiHeaders });
    privateRequests++;
    expect(route.request().headers().authorization).toMatch(/^Bearer /);
    if (route.request().url().endsWith(otherId)) return route.fulfill({ status: 404, headers: apiHeaders });
    if (delayOwnPhoto) {
      started.resolve();
      await pending.promise;
    }
    await route.fulfill({ headers: apiHeaders, json: { ...publicTracking, photo_url: photoPath } });
    if (delayOwnPhoto) finished.resolve();
  });
  await context.route(`${apiOrigin}${photoPath}`, route => route.fulfill({ contentType: 'image/gif', body: photoBytes }));

  await signIn(page);
  await page.goto('/track');
  await page.getByLabel('Tracking ID').fill(publicTracking.tracking_id);
  const result = await trackFromForm(page);
  await expect(result.getByRole('img', { name: 'Uploaded package' })).toBeVisible();

  await page.getByLabel('Tracking ID').fill(otherId);
  await page.getByRole('button', { name: 'Track Package', exact: true }).click();
  await expect(result.getByText(otherId, { exact: true })).toBeVisible();
  await expect(result.getByRole('status')).toHaveCount(0);
  await expect(result.getByRole('img')).toHaveCount(0);
  await expect(result.getByRole('link', { name: 'View delivery details' })).toHaveCount(0);

  delayOwnPhoto = true;
  await page.getByLabel('Tracking ID').fill(publicTracking.tracking_id);
  await trackFromForm(page);
  await started.promise;
  const otherTab = await context.newPage();
  await otherTab.goto('/profile');
  await otherTab.getByRole('button', { name: 'Open settings' }).click();
  await otherTab.getByRole('button', { name: 'Log out', exact: true }).click();
  await expect(otherTab).toHaveURL(/\/login$/);
  await expect(page.getByRole('link', { name: 'Log in', exact: true })).toBeVisible();
  pending.resolve();
  await finished.promise;
  await expect(result.getByRole('img')).toHaveCount(0);
  await expect(result.getByRole('link', { name: 'View delivery details' })).toHaveCount(0);

  const beforeGuestTracking = privateRequests;
  await trackFromForm(page);
  await expect(result.getByRole('img')).toHaveCount(0);
  expect(privateRequests).toBe(beforeGuestTracking);
});

test('photo request failures, missing images and retries leave public tracking usable', async ({ page, context }) => {
  await mockServices(context);
  await mockTracking(context);
  let detailStatus = 503;
  let photoStatus = 503;
  let photoUrl = `https://media.example.test/booking.gif`;
  await context.route(`${apiOrigin}/deliveries/${publicTracking.tracking_id}`, route => {
    if (route.request().method() === 'OPTIONS') return route.fulfill({ status: 200, headers: apiHeaders });
    return route.fulfill({ status: detailStatus, headers: apiHeaders, json: { ...publicTracking, photo_url: photoUrl } });
  });
  // Browsers can display valid image bytes even with a 503 response. A failed
  // image download needs an error body that cannot be decoded as an image.
  await context.route('https://media.example.test/booking.gif', route => route.fulfill(
    photoStatus === 200
      ? { contentType: 'image/gif', body: photoBytes }
      : { status: photoStatus, contentType: 'text/plain', body: 'Image temporarily unavailable' }
  ));
  await signIn(page);
  await page.goto('/track');
  await page.getByLabel('Tracking ID').fill(publicTracking.tracking_id);
  const result = await trackFromForm(page);
  await expect(result.getByRole('alert')).toHaveText('Could not load your package photo. Tracking is still available.');

  detailStatus = 200;
  await result.getByRole('button', { name: 'Retry photo' }).click();
  await expect(result.getByRole('alert')).toHaveText('The package photo could not be loaded.');
  photoStatus = 200;
  await result.getByRole('button', { name: 'Retry photo' }).click();
  const photo = result.getByRole('img', { name: 'Uploaded package' });
  await expect.poll(() => photo.evaluate(image => image.naturalWidth)).toBeGreaterThan(0);
  await expect(photo).toHaveAttribute('src', photoUrl);

  photoUrl = null;
  await trackFromForm(page);
  await expect(result.getByText('No photo was uploaded for this package.')).toBeVisible();
  await expect(result.getByRole('img')).toHaveCount(0);
});

test('My deliveries shows owned pages and details with loading, retry, empty and unavailable states', async ({ page, context }) => {
  await mockServices(context);
  const newest = { ...publicTracking, package_name: 'Newest package' };
  const older = { ...publicTracking, tracking_id: 'own67890', package_name: 'Older package' };
  const olderDetail = {
    ...older,
    sender_name: 'Ama Boateng',
    recipient_name: 'Kojo',
    recipient_address: 'Private campus address',
    package_type: 'Box',
    weight: '2.00',
  };
  const firstResponse = Promise.withResolvers();
  let failList = true;
  let failDetail = true;
  let empty = false;

  await context.route(`${apiOrigin}/deliveries**`, async route => {
    const request = route.request();
    const headers = { 'access-control-allow-origin': '*', 'access-control-allow-headers': '*' };
    if (request.method() === 'OPTIONS') {
      await route.fulfill({ status: 200, headers });
      return;
    }
    expect(request.headers().authorization).toMatch(/^Bearer /);
    const url = new URL(request.url());
    if (url.pathname === '/deliveries') {
      const secondPage = url.searchParams.get('page') === '2';
      if (failList) {
        await firstResponse.promise;
        await route.fulfill({ status: 503, headers });
        return;
      }
      const results = secondPage ? [older] : [
        newest,
        ...Array.from({ length: 19 }, (_, index) => ({
          ...newest, tracking_id: `other${index}`, package_name: `Package ${index + 2}`,
        })),
      ];
      await route.fulfill({
        headers,
        json: {
          count: empty ? 0 : 21,
          next: !empty && !secondPage ? `${apiOrigin}/deliveries?page=2` : null,
          previous: !empty && secondPage ? `${apiOrigin}/deliveries` : null,
          results: empty ? [] : results,
        },
      });
    } else if (url.pathname === '/deliveries/own67890') {
      if (failDetail) {
        await route.fulfill({ status: 503, headers });
        return;
      }
      await route.fulfill({ json: olderDetail, headers });
    } else {
      await route.fulfill({ status: 404, headers });
    }
  });

  await signIn(page);
  await page.getByRole('link', { name: 'My deliveries', exact: true }).click();
  await expect(page.getByRole('status')).toHaveText('Loading deliveries…');
  firstResponse.resolve();
  await expect(page.getByRole('alert')).toContainText('Could not load your deliveries');
  failList = false;
  await page.getByRole('button', { name: 'Retry' }).click();
  await expect(page.getByRole('heading', { name: 'Newest package' })).toBeVisible();
  await expect(page.getByText(/older or guest bookings/i)).toBeVisible();

  const pagination = page.getByRole('navigation', { name: 'Pages' });
  await pagination.getByRole('button', { name: 'Next' }).click();
  await expect(page).toHaveURL(/\/deliveries\?page=2$/);
  await expect(pagination).toContainText('Page 2');
  await expect(page.getByRole('heading', { name: 'Newest package' })).toHaveCount(0);

  await page.getByRole('link', { name: /Older package/ }).click();
  await expect(page.getByRole('alert')).toContainText('Could not load the delivery details');
  failDetail = false;
  await page.getByRole('button', { name: 'Retry' }).click();
  await expect(page.getByRole('heading', { name: 'Older package' })).toBeVisible();
  await expect(page.getByText(olderDetail.recipient_address)).toBeVisible();
  await page.getByRole('link', { name: 'Back to My deliveries' }).click();
  await expect(pagination).toContainText('Page 2');

  empty = true;
  await pagination.getByRole('button', { name: 'Previous' }).click();
  await expect(page.getByText('You don’t have any deliveries yet.')).toBeVisible();
  await page.goto('/deliveries/another-code');
  await expect(page.getByRole('alert')).toContainText('Delivery not found');
  await expect(page.getByText(olderDetail.recipient_address)).toHaveCount(0);
});

async function fillBooking(page, service, role) {
  await page.getByLabel('Delivery service').selectOption(service);
  await page.getByLabel(/Are you the sender/).selectOption(role);
  if (role === 'sender') await expect(page.getByLabel('Pickup contact name')).toHaveValue('Ama Boateng');
  if (role === 'recipient') await expect(page.getByLabel('Recipient name')).toHaveValue('Ama Boateng');
  await page.getByLabel('Pickup contact name').fill('Pickup contact');
  await page.getByLabel('Ghana pickup phone').fill('024 123 4567');
  await page.getByLabel(service === 'bus_to_campus' ? 'Actual collection station or pickup location' : 'Actual pickup address').fill('Actual collection location');
  await page.getByLabel('Pickup town or area').fill('Test area');
  await page.getByLabel('Recipient name').fill('Recipient contact');
  await page.getByLabel('Ghana delivery phone').fill('+233551234567');
  await page.getByLabel('Actual delivery address or drop-off location').fill('Actual drop-off location');
  await page.getByLabel('Delivery town or area').fill('Test area');
  if (service === 'bus_to_campus') await page.getByLabel('Campus', { exact: true }).fill('Test campus');
  await page.getByLabel('Parcel name').fill('Books');
  await page.getByLabel('Contents', { exact: true }).selectOption('documents');
  await page.getByLabel('Approximate packed size').selectOption('small');
  await page.getByLabel('Number of parcels').fill('2');
  await page.getByLabel('Do you know the total packed weight?').selectOption('false');
  await page.getByLabel('Estimated total contents value (GHS)').fill('0');
}

test('mobile draft restores and a lost response retries with the same booking key', async ({ page, context }) => {
  await page.setViewportSize({ width: 375, height: 812 });
  await mockServices(context);
  let bookingKey;
  let attempts = 0;
  await context.route(`${apiOrigin}/submit-package`, async route => {
    const request = route.request();
    if (request.method() === 'OPTIONS') return route.fulfill({ status: 200, headers: apiHeaders });
    const key = request.headers()['idempotency-key'];
    expect(key).toMatch(/^[a-f0-9-]{36}$/);
    if (request.method() === 'GET') {
      expect(key).toBe(bookingKey);
      return route.fulfill({ status: 404, headers: apiHeaders });
    }
    attempts++;
    if (attempts === 1) {
      bookingKey = key;
      return route.abort('failed');
    }
    expect(key).toBe(bookingKey);
    return route.fulfill({ headers: apiHeaders, json: { tracking_id: publicTracking.tracking_id } });
  });
  await context.route(`${apiOrigin}/deliveries/${publicTracking.tracking_id}`, route => route.fulfill({
    headers: apiHeaders, json: { ...publicTracking, package_name: 'Books' },
  }));
  await signIn(page);
  await page.goto('/submit');
  await fillBooking(page, 'doorstep', 'recipient');
  await page.reload();
  await expect(page.getByText('Draft restored from this browser.')).toBeVisible();
  await expect(page.getByLabel('Parcel name')).toHaveValue('Books');
  expect(await page.locator("html").evaluate(element => element.scrollWidth)).toBe(375);
  await page.getByRole('button', { name: 'Review booking' }).focus();
  await page.keyboard.press('Enter');
  await expect(page.getByRole('heading', { name: 'Review your booking' })).toBeFocused();
  await page.getByRole('button', { name: 'Confirm and submit' }).evaluate(button => {
    button.click();
    button.click();
  });
  await expect(page.getByRole('alert')).toContainText('Connection interrupted');
  expect(attempts).toBe(1);
  await page.reload();
  await page.getByRole('button', { name: 'Check or retry booking' }).click();
  await expect(page).toHaveURL('/deliveries/own12345');
  expect(attempts).toBe(2);
  await page.goto('/submit-success');
  await expect(page.getByRole('heading', { name: 'No booking receipt at this link' })).toBeVisible();
});

test('PKCE recovery can request a new link, blocks other browsers and handles used links', async ({ page, context, browser }) => {
  const observed = await mockServices(context);
  await page.goto('/login');
  await page.getByRole('link', { name: 'Forgot password?' }).click();
  await page.getByLabel('Email').fill('ama@example.com');
  await page.getByRole('button', { name: 'Send reset link' }).click();
  await expect(page.getByRole('status')).toContainText('If an account can receive');
  expect(observed.recoveryRequest.body.code_challenge).toBeTruthy();
  const link = new URL(observed.recoveryRequest.redirect);
  expect(link.pathname).toBe('/auth/recovery');
  link.searchParams.set('code', 'recovery-code');
  link.searchParams.set('next', 'https://example.org/');
  const different = await browser.newContext();
  try {
    await mockServices(different);
    const other = await different.newPage();
    await other.goto(link.toString());
    await expect(other.getByRole('alert')).toContainText('different browser');
    await other.getByRole('link', { name: 'Request a fresh link' }).click();
    await expect(other).toHaveURL(/\/forgot-password$/);
  } finally {
    await different.close();
  }
  const callback = await context.newPage();
  await callback.goto(link.toString());
  await expect(callback).toHaveURL(/\/auth\/recovery$/);
  await callback.getByLabel('New password', { exact: true }).fill('UpdatedPassword123!');
  await callback.getByLabel('Confirm new password').fill('DifferentPassword123!');
  await callback.getByRole('button', { name: 'Update password' }).click();
  await expect(callback.getByRole('alert')).toHaveText('The passwords must match.');
  await callback.getByLabel('Confirm new password').fill('UpdatedPassword123!');
  await callback.getByRole('button', { name: 'Update password' }).click();
  await expect(callback.getByRole('status')).toHaveText('Password updated. Sign in with your new password.');
  expect(observed.password.password).toBe('UpdatedPassword123!');
  expect(observed.bootstrapCount).toBe(0);
  await callback.goto(link.toString());
  await expect(callback.getByRole('alert')).toContainText('already used');
  await callback.goto('/auth/recovery?error_code=otp_expired');
  await expect(callback.getByRole('alert')).toContainText('expired');
});

test('a restored booking draft stays with its original account after logout', async ({ page, context }) => {
  const observed = await mockServices(context);
  await signIn(page);
  await page.goto('/submit');
  await page.getByLabel('Delivery service').selectOption('doorstep');
  await page.getByLabel('Parcel name').fill('Original account parcel');
  await page.getByRole('button', { name: 'Open settings' }).click();
  await page.getByRole('button', { name: 'Log out' }).click();
  await expect(page).toHaveURL('/login');
  observed.switchAccount({ id: '22222222-2222-4222-8222-222222222222', email: 'other@example.com' });
  await page.getByLabel('Email').fill('other@example.com');
  await page.getByLabel('Password', { exact: true }).fill('TestPassword123!');
  await page.getByRole('button', { name: 'Log In', exact: true }).click();
  await expect(page).toHaveURL('/home');
  await page.goto('/submit');
  await expect(page.getByLabel('Delivery service')).toHaveValue('');
  await page.getByLabel('Delivery service').selectOption('doorstep');
  await expect(page.getByLabel('Parcel name')).toHaveValue('');
});

test('legacy account linking verifies the previous password and an email code', async ({ page, context }) => {
  await mockServices(context);
  let linked = false;
  const requests = [];
  await context.route(`${apiOrigin}/auth/session`, route => {
    if (route.request().method() === 'OPTIONS') return route.fulfill({ status: 200, headers: apiHeaders });
    return route.fulfill(linked ? { headers: apiHeaders, json: {
      profile: { first_name: 'Ama', email: 'ama@example.com', roles: ['customer'] },
    } } : { status: 409, headers: apiHeaders, json: { code: 'account_link_required', detail: 'Link account' } });
  });
  await context.route(`${apiOrigin}/auth/signin`, route => {
    if (route.request().method() === 'OPTIONS') return route.fulfill({ status: 200, headers: apiHeaders });
    expect(route.request().postDataJSON()).toMatchObject({ email: 'ama@example.com', password: 'OldPassword123!' });
    requests.push('password');
    return route.fulfill({ headers: apiHeaders, json: { requires_otp: true, email: 'ama@example.com', challenge_token: 'challenge' } });
  });
  await context.route(`${apiOrigin}/auth/verify-code`, route => {
    if (route.request().method() === 'OPTIONS') return route.fulfill({ status: 200, headers: apiHeaders });
    expect(route.request().postDataJSON()).toMatchObject({ code: '123456', challenge_token: 'challenge', purpose: 'signin_device' });
    requests.push('code');
    return route.fulfill({ headers: apiHeaders, json: { token: 'verified-legacy-token' } });
  });
  await context.route(`${apiOrigin}/auth/link-supabase`, route => {
    if (route.request().method() === 'OPTIONS') return route.fulfill({ status: 200, headers: apiHeaders });
    expect(route.request().headers().authorization).toBe('Token verified-legacy-token');
    expect(route.request().postDataJSON().access_token).toBeTruthy();
    requests.push('linked');
    linked = true;
    return route.fulfill({ headers: apiHeaders, json: {} });
  });
  await page.goto('/login');
  await completeSignIn(page, '/link-account');
  await page.getByLabel('Previous Sender+ password').fill('OldPassword123!');
  await page.getByRole('button', { name: 'Send verification code' }).click();
  await page.getByLabel('Verification code from your email').fill('123456');
  await page.getByRole('button', { name: 'Verify and link account' }).click();
  await expect(page).toHaveURL('/home');
  expect(requests).toEqual(['password', 'code', 'linked']);
});

test('dashboard distinguishes loading and server failure from an empty account', async ({ page, context }) => {
  await mockServices(context);
  const initial = Promise.withResolvers();
  let attempts = 0;
  await context.route(`${apiOrigin}/dashboard`, async route => {
    if (route.request().method() === 'OPTIONS') return route.fulfill({ status: 200, headers: apiHeaders });
    if (++attempts === 1) {
      await initial.promise;
      return route.fulfill({ status: 503, headers: apiHeaders });
    }
    return route.fulfill({ headers: apiHeaders, json: {
      counts: { active: 0, completed: 0, total: 0 }, active: [], recent: [],
    } });
  });
  await signIn(page);
  await expect(page.getByRole('status')).toHaveText('Loading dashboard…');
  initial.resolve();
  await expect(page.getByRole('alert')).toContainText('Could not load your dashboard');
  await expect(page.getByText('You don’t have any bookings yet.')).toHaveCount(0);
  await page.getByRole('button', { name: 'Retry' }).click();
  await expect(page.getByText('You don’t have any bookings yet.')).toBeVisible();
});

test('address saving is explicit and retries independently, and saved contacts can be reused', async ({ page, context }) => {
  await mockServices(context);
  await page.setViewportSize({ width: 375, height: 812 });
  const booking = {
    ...publicTracking, package_name: 'Books', service: 'bus_to_campus', booking_role: 'sender',
    sender_name: 'Collection contact', sender_address: 'Actual station', sender_phone: '+233241234567',
    pickup_area: 'Kumasi', pickup_region: 'Ashanti', weight_known: false,
    recipient_name: 'Recipient', recipient_address: 'Campus hall', recipient_phone: '+233551234567',
    delivery_area: 'Kumasi', delivery_region: 'Ashanti', campus: 'Test campus', hall: 'Hall',
  };
  const saved = [];
  let lostKey;
  await context.route(`${apiOrigin}/deliveries/${publicTracking.tracking_id}`, route => route.fulfill({ headers: apiHeaders, json: booking }));
  await context.route(`${apiOrigin}/addresses**`, async route => {
    const req = route.request();
    if (req.method() === 'OPTIONS') return route.fulfill({ status: 200, headers: apiHeaders });
    if (req.method() === 'GET') return route.fulfill({ headers: apiHeaders, json: { results: saved, count: saved.length } });
    const body = req.postDataJSON();
    if (body.booking_side === 'pickup' && !lostKey) {
      lostKey = req.headers()['idempotency-key'];
      return route.abort('failed');
    }
    if (body.booking_side === 'pickup') expect(req.headers()['idempotency-key']).toBe(lostKey);
    expect(body.address).toBe(body.booking_side === 'pickup' ? 'Actual station' : 'Campus hall');
    const item = { id: saved.length + 1, ...body };
    saved.push(item);
    return route.fulfill({ status: 201, headers: apiHeaders, json: item });
  });
  await signIn(page);
  await page.goto(`/deliveries/${publicTracking.tracking_id}`);
  const pickup = page.getByRole('checkbox', { name: /Save pickup address/ });
  const delivery = page.getByRole('checkbox', { name: /Save delivery address/ });
  await expect(pickup).not.toBeChecked();
  await expect(delivery).not.toBeChecked();
  await pickup.check();
  await page.getByLabel('Label (e.g. Home or Shop)').fill('Station');
  await page.getByRole('button', { name: 'Save address' }).click();
  await expect(page.getByRole('alert')).toContainText('Connection interrupted');
  await expect(page.getByRole('heading', { name: 'Books' })).toBeVisible();
  await page.getByRole('button', { name: 'Save address' }).click();
  await expect(page.getByText('Pickup address saved.')).toBeVisible();
  await delivery.check();
  await page.getByLabel('Label (e.g. Home or Shop)').fill('Campus');
  await page.getByRole('button', { name: 'Save address' }).click();
  await expect(page.getByText('Delivery address saved.')).toBeVisible();
  await page.emulateMedia({ media: 'print' });
  await expect(page.getByText('Sender+ booking confirmation')).toBeVisible();
  await expect(page.getByRole('navigation', { name: 'Main navigation' })).toBeHidden();
  await page.emulateMedia({ media: 'screen' });
  await page.goto('/submit');
  await page.getByLabel('Delivery service').selectOption('doorstep');
  await page.getByRole('button', { name: 'Choose saved pickup address' }).click();
  await page.getByRole('button', { name: 'Station · Actual station' }).click();
  await expect(page.getByLabel('Actual pickup address')).toHaveValue('Actual station');
  await page.getByLabel('Actual pickup address').fill('Edited location');
  expect(saved[0].address).toBe('Actual station');
  await page.getByLabel('Delivery service').selectOption('bus_to_campus');
  await page.getByRole('button', { name: 'Choose saved delivery address' }).click();
  await page.getByRole('button', { name: 'Campus · Campus hall' }).click();
  await expect(page.getByLabel('Campus', { exact: true })).toHaveValue('Test campus');
  expect(await page.locator('html').evaluate(element => element.scrollWidth)).toBe(375);
});

test('public tracking link uses only the code, polls with backoff and provides manual share fallback', async ({ page, context }) => {
  await page.addInitScript(() => {
    Object.defineProperty(globalThis.navigator, 'clipboard', { value: { writeText: () => Promise.reject(new Error('blocked')) } });
    Object.defineProperty(globalThis.navigator, 'share', { value: undefined });
    globalThis.setTrackingHidden = hidden => {
      Object.defineProperty(globalThis.document, 'hidden', { configurable: true, value: hidden });
      globalThis.document.dispatchEvent(new Event('visibilitychange'));
    };
    globalThis.setTrackingOffline = offline => {
      Object.defineProperty(globalThis.navigator, 'onLine', { configurable: true, value: !offline });
      globalThis.dispatchEvent(new Event(offline ? 'offline' : 'online'));
    };
  });
  await page.clock.install();
  let requests = 0;
  let fail = false;
  await context.route(`${apiOrigin}/track/own12345`, async route => {
    if (route.request().method() === 'OPTIONS') return route.fulfill({ status: 200, headers: apiHeaders });
    expect(route.request().headers()).not.toHaveProperty('authorization');
    requests++;
    if (fail) return route.fulfill({ status: 503, headers: apiHeaders });
    return route.fulfill({ headers: apiHeaders, json: {
      ...publicTracking, status: 'out_for_delivery', status_display: 'Out for doorstep delivery',
    } });
  });
  await page.goto('/track?code=own12345');
  const result = page.getByRole('region', { name: 'Tracking result' });
  await expect(result.getByText('Out for doorstep delivery', { exact: true })).toBeVisible();
  await expect(result.getByText(/bus|campus/i)).toHaveCount(0);
  await page.getByRole('button', { name: 'Share tracking' }).click();
  await expect(page.getByLabel('Copy manually')).toHaveValue(/\/track\?code=own12345$/);
  const baseline = requests;
  fail = true;
  await page.clock.fastForward(30000);
  await expect(result.getByRole('alert')).toContainText('last available status');
  expect(requests).toBe(baseline + 1);
  await page.clock.fastForward(30000);
  expect(requests).toBe(baseline + 1);
  await page.evaluate(() => globalThis.setTrackingHidden(true));
  await page.clock.fastForward(120000);
  expect(requests).toBe(baseline + 1);
  await page.evaluate(() => { globalThis.setTrackingOffline(true); globalThis.setTrackingHidden(false); });
  await page.clock.fastForward(120000);
  expect(requests).toBe(baseline + 1);
  fail = false;
  await page.evaluate(() => globalThis.setTrackingOffline(false));
  await expect.poll(() => requests).toBe(baseline + 2);
  await expect(result.getByRole('alert')).toHaveCount(0);
});

test('support is public for help and a private submission preserves its text on retry', async ({ page, context }) => {
  await mockServices(context);
  const reference = '921ca713-b921-4aae-986a-ded79b3654e4';
  const ticket = {
    reference, subject: 'Change requested', category: 'address_change',
    message: 'Could the team review the destination?', status_display: 'In review', created_at: publicTracking.created_at,
  };
  let key;
  await context.route(`${apiOrigin}/help`, route => route.fulfill({ headers: apiHeaders, json: {} }));
  await context.route(`${apiOrigin}/support-requests**`, async route => {
    const req = route.request();
    if (req.method() === 'OPTIONS') return route.fulfill({ status: 200, headers: apiHeaders });
    expect(req.headers().authorization).toMatch(/^Bearer /);
    if (req.method() === 'POST' && !key) {
      key = req.headers()['idempotency-key'];
      return route.abort('failed');
    }
    if (req.method() === 'POST') {
      expect(req.headers()['idempotency-key']).toBe(key);
      expect(req.postDataJSON().message).toBe(ticket.message);
      return route.fulfill({ headers: apiHeaders, status: 201, json: ticket });
    }
    const path = new URL(req.url()).pathname;
    const json = path.endsWith('/messages') ? { results: [{ id: 1, from_staff: true, message: 'We will review the address.', created_at: ticket.created_at }] }
      : path.endsWith(reference) ? ticket : { results: [] };
    return route.fulfill({ headers: apiHeaders, json });
  });
  await page.goto('/support');
  await expect(page.getByRole('link', { name: 'Reset your password' })).toBeVisible();
  await expect(page.getByText(/@senderplus/)).toHaveCount(0);
  await page.getByRole('link', { name: 'Sign in for private support' }).click();
  await completeSignIn(page, '/support');
  await page.getByLabel('Category').selectOption('address_change');
  await page.getByLabel('Tracking code (required)').fill('own12345');
  await page.getByLabel('Subject').fill(ticket.subject);
  await page.getByLabel('Message', { exact: true }).fill(ticket.message);
  await page.getByRole('button', { name: 'Submit request' }).click();
  await expect(page.getByRole('alert')).toContainText('Connection interrupted');
  await expect(page.getByLabel('Message', { exact: true })).toHaveValue(ticket.message);
  await page.getByRole('button', { name: 'Submit request' }).click();
  await expect(page).toHaveURL(`/support/${reference}`);
  await expect(page.getByText('We will review the address.')).toBeVisible();
});

test('delivery searches discard stale replies and preserve filters on the way back from details', async ({ page, context }) => {
  await mockServices(context);
  const stale = Promise.withResolvers();
  const started = Promise.withResolvers();
  const item = { ...publicTracking, service: 'doorstep', package_name: 'Ceramic parcel' };
  await context.route(`${apiOrigin}/deliveries**`, async route => {
    const request = route.request();
    if (request.method() === 'OPTIONS') return route.fulfill({ status: 200, headers: apiHeaders });
    const url = new URL(request.url());
    if (url.pathname !== '/deliveries') return route.fulfill({ headers: apiHeaders, json: item });
    if (url.searchParams.get('q') === 'old') {
      started.resolve();
      await stale.promise;
      return route.fulfill({ headers: apiHeaders, json: { results: [{ ...item, package_name: 'Stale search' }] } });
    }
    if (url.searchParams.get('q') === 'ceramic') {
      expect(url.searchParams.get('service')).toBe('doorstep');
      expect(url.searchParams.get('status')).toBe('awaiting_pickup');
      return route.fulfill({ headers: apiHeaders, json: { results: [item] } });
    }
    return route.fulfill({ headers: apiHeaders, json: { results: [] } });
  });
  await signIn(page);
  await page.goto('/deliveries');
  const query = page.getByLabel(/Search tracking code/);
  await query.fill('old');
  await page.getByRole('button', { name: 'Search deliveries' }).click();
  await started.promise;
  await query.fill('ceramic');
  await page.getByLabel('Service', { exact: true }).selectOption('doorstep');
  await page.getByLabel('Status', { exact: true }).selectOption('awaiting_pickup');
  await page.getByRole('button', { name: 'Search deliveries' }).click();
  await expect(page.getByRole('heading', { name: 'Ceramic parcel' })).toBeVisible();
  stale.resolve();
  await expect(page.getByText('Stale search')).toHaveCount(0);
  await page.getByRole('link', { name: /Ceramic parcel/ }).click();
  await expect(page.getByRole('heading', { name: 'Ceramic parcel' })).toBeVisible();
  await page.getByRole('link', { name: 'Back to My deliveries' }).click();
  await expect(query).toHaveValue('ceramic');
  await page.getByRole('link', { name: 'Clear filters' }).click();
  await expect(query).toHaveValue('');
});

test('expired parcel grants refresh once through the owned endpoint and stay private', async ({ page, context }) => {
  await mockServices(context);
  const code = 'own12345';
  const photoName = 'Uploaded package';
  let grants = 0;
  await context.route(`${apiOrigin}/deliveries/${code}`, route => route.fulfill({
    headers: apiHeaders, json: { ...publicTracking, package_name: 'Private photo booking', photo_state: 'available' },
  }));
  await context.route(`${apiOrigin}/deliveries/${code}/photo`, route => {
    if (route.request().method() === 'OPTIONS') return route.fulfill({ headers: apiHeaders, status: 200 });
    expect(route.request().headers().authorization).toMatch(/^Bearer /);
    grants++;
    return route.fulfill({ headers: apiHeaders, json: { url: `https://private-media.example.test/read?grant=${grants}` } });
  });
  await context.route('https://private-media.example.test/read?*', route => {
    const requested = new URL(route.request().url()).searchParams.get('grant');
    return requested === '1'
      ? route.fulfill({ status: 403, body: 'expired' })
      : route.fulfill({ contentType: 'image/gif', body: photoBytes });
  });
  await signIn(page);
  await page.goto(`/deliveries/${code}`);
  const image = page.getByRole('img', { name: photoName });
  await expect.poll(() => image.evaluate(element => element.naturalWidth)).toBeGreaterThan(0);
  expect(grants).toBe(2);
  await page.getByRole('button', { name: 'Open settings' }).click();
  await page.getByRole('button', { name: 'Log out' }).click();
  await expect(image).toHaveCount(0);
  expect(grants).toBe(2);
});

test('profile photo rejects phone formats that need conversion, previews, replaces and removes', async ({ page, context }) => {
  await mockServices(context);
  let state = 'unavailable';
  const profile = { first_name: 'Ama', last_name: 'Boateng', email: 'ama@example.com' };
  const avatar = 'https://private-media.example.test/avatar';
  await context.route(`${apiOrigin}/auth/session`, route => route.fulfill({
    headers: apiHeaders, json: { profile: { ...profile, profile_photo_state: state } },
  }));
  await context.route(`${apiOrigin}/auth/profile/photo`, route => {
    const request = route.request();
    if (request.method() === 'OPTIONS') return route.fulfill({ headers: apiHeaders, status: 200 });
    expect(request.headers().authorization).toMatch(/^Bearer /);
    if (request.method() === 'POST') {
      expect(request.postData()).toContain('name="profile_picture"');
      state = 'available';
      return route.fulfill({ headers: apiHeaders, json: { profile_photo_state: state } });
    }
    if (request.method() === 'DELETE') {
      state = 'none';
      return route.fulfill({ headers: apiHeaders, status: 204 });
    }
    return route.fulfill({ headers: apiHeaders, json: { url: avatar } });
  });
  await context.route(avatar, route => route.fulfill({ contentType: 'image/gif', body: photoBytes }));
  await page.goto('/login?next=%2Fprofile');
  await completeSignIn(page, '/profile');
  await expect(page.getByText('The historical photo is unavailable.')).toBeVisible();
  await page.getByRole('button', { name: 'Edit Profile Photo' }).click();
  const picker = page.getByLabel('Choose profile photo');
  await picker.setInputFiles({ name: 'phone.heic', mimeType: 'image/heic', buffer: Buffer.from('HEIC') });
  await expect(page.getByRole('alert')).toContainText('Export HEIC photos as JPEG');
  await picker.setInputFiles({ name: 'avatar.gif', mimeType: 'image/gif', buffer: photoBytes });
  await expect(page.getByRole('img', { name: 'Selected profile photo preview' })).toBeVisible();
  await page.getByRole('button', { name: 'Save photo' }).click();
  await expect(page.getByRole('img', { name: 'Ama Boateng profile photo' })).toBeVisible();
  await page.getByRole('button', { name: 'Edit Profile Photo' }).click();
  await page.getByRole('button', { name: 'Remove saved photo' }).click();
  await expect(page.getByText('Profile photo removed.')).toBeVisible();
  await expect(page.getByRole('img', { name: 'Ama Boateng profile photo' })).toHaveCount(0);
});

test('a definitive storage failure keeps the editable booking and prevents duplicate creation', async ({ page, context }) => {
  await mockServices(context);
  let firstKey;
  await context.route(`${apiOrigin}/submit-package`, route => {
    const request = route.request();
    if (request.method() === 'OPTIONS') return route.fulfill({ status: 200, headers: apiHeaders });
    expect(request.method()).toBe('POST');
    const key = request.headers()['idempotency-key'];
    if (!firstKey) {
      firstKey = key;
      expect(request.postData()).toContain('filename="booking.gif"');
      return route.fulfill({ status: 503, headers: apiHeaders, json: { code: 'photo_storage_unavailable' } });
    }
    expect(key).toBe(firstKey);
    expect(request.postData()).not.toContain('filename=');
    return route.fulfill({ headers: apiHeaders, json: { tracking_id: publicTracking.tracking_id } });
  });
  await context.route(`${apiOrigin}/deliveries/${publicTracking.tracking_id}`, route => route.fulfill({
    headers: apiHeaders, json: { ...publicTracking, package_name: 'Books', photo_state: 'none' },
  }));
  await signIn(page);
  await page.goto('/submit');
  await fillBooking(page, 'doorstep', 'sender');
  await page.getByLabel('Parcel photo (optional)').setInputFiles({ name: 'booking.gif', mimeType: 'image/gif', buffer: photoBytes });
  await page.getByRole('button', { name: 'Review booking' }).click();
  await page.getByRole('button', { name: 'Confirm and submit' }).click();
  await expect(page.getByRole('alert')).toContainText('The photo could not be stored');
  await expect(page.getByLabel('Parcel name')).toHaveValue('Books');
  await page.getByRole('button', { name: 'Remove photo' }).click();
  await page.getByRole('button', { name: 'Review booking' }).click();
  await page.getByRole('button', { name: 'Confirm and submit' }).click();
  await expect(page).toHaveURL('/deliveries/own12345');
});
