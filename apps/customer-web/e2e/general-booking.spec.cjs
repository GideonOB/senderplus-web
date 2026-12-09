const { test, expect } = require('@playwright/test');
const { apiHeaders, apiOrigin, fillBooking, mockServices, signIn } = require('./customer-fixtures.cjs');

const draftKey = 'senderplus:booking:v1:supabase:11111111-1111-4111-8111-111111111111';

test('business recipient can book a shop collection and correct choices without hidden errors or profile saves', async ({ page, context }) => {
  await mockServices(context);
  await page.setViewportSize({ width: 320, height: 700 });
  let posted;
  await context.route(`${apiOrigin}/submit-package`, route => {
    if (route.request().method() === 'OPTIONS') return route.fulfill({ headers: apiHeaders });
    posted = route.request().postData();
    return route.fulfill({ headers: apiHeaders, json: { tracking_id: 'shop-123' } });
  });
  await signIn(page);
  await page.getByRole('link', { name: 'Arrange a delivery' }).click();
  await fillBooking(page, 'recipient', 'business');
  await page.getByRole('radio', { name: 'Both', exact: true }).check();
  const pickup = page.locator('#pickup');
  const delivery = page.locator('#delivery');
  await delivery.getByLabel('Business or trading name').fill('Inactive recipient shop');
  await delivery.getByRole('checkbox', { name: /I own or represent/ }).check();
  await page.getByRole('button', { name: 'Review booking' }).click();
  await expect(pickup.getByLabel('Business or trading name')).toBeFocused();
  await expect(pickup.getByLabel('Business or trading name')).toHaveAttribute('aria-invalid', 'true');
  await page.getByRole('radio', { name: 'The sender', exact: true }).check();
  await pickup.getByLabel('Business or trading name').fill('Adum online shop');
  await expect(pickup.getByRole('checkbox')).not.toBeChecked();
  await expect(delivery.getByLabel('Business or trading name')).toHaveCount(0);
  await page.getByRole('radio', { name: 'Personal delivery', exact: true }).check();
  await expect(page.getByText('Which party is the business?')).toHaveCount(0);
  await page.getByRole('button', { name: 'Review booking' }).click();
  await expect(page.getByRole('heading', { name: 'Review your booking' })).toBeFocused();
  await expect(page.getByText('Adum online shop')).toHaveCount(0);
  await page.getByRole('button', { name: 'Edit details' }).click();
  await page.getByRole('radio', { name: 'Business delivery', exact: true }).check();
  await expect(pickup.getByLabel('Business or trading name')).toHaveValue('Adum online shop');
  await page.getByRole('button', { name: 'Review booking' }).click();
  await expect(page.getByText('Adum online shop')).toBeVisible();
  await expect(page.getByText('Inactive recipient shop')).toHaveCount(0);
  expect(await page.locator('html').evaluate(el => el.scrollWidth)).toBe(320);
  await page.getByRole('button', { name: 'Confirm and submit' }).click();
  await expect(page).toHaveURL('/deliveries/shop-123');
  expect(posted).toContain('name="sender_business_name"');
  expect(posted).not.toMatch(/name="(recipient_business_name|save_sender_business|save_recipient_business|campus|weight)"/);
});

test('third party, profile suggestions and owned business selection keep editable contacts and addresses', async ({ context, page }) => {
  await mockServices(context);
  await context.route(`${apiOrigin}/business-profiles?*`, route => route.fulfill({ headers: apiHeaders, json: { results: [
    { id: 'a7df2630-d236-491a-b8ff-2bf10f41c80a', name: 'Kente studio', address: '10 Main Rd', town: 'Accra' },
  ] } }));
  await signIn(page);
  await page.goto('/submit');
  await page.getByRole('radio', { name: 'I’m the sender' }).check();
  await expect(page.getByLabel('Pickup contact name')).toHaveValue('Ama Boateng');
  await page.getByLabel('Pickup contact name').fill('Collection assistant');
  await page.getByRole('radio', { name: 'I’m the recipient' }).check();
  await expect(page.getByLabel('Delivery contact name')).toHaveValue('Ama Boateng');
  await page.getByRole('radio', { name: 'I’m arranging for someone else' }).check();
  await expect(page.getByText('Enter the contacts at pickup and delivery. You’ll manage this booking from your account.')).toBeVisible();
  await expect(page.getByLabel('Delivery contact name')).toHaveValue('');
  await expect(page.getByLabel('Pickup contact name')).toHaveValue('Collection assistant');
  await page.getByRole('radio', { name: 'Business delivery', exact: true }).check();
  await page.getByRole('radio', { name: 'The recipient', exact: true }).check();
  await page.locator('#recipient_address').fill('New warehouse');
  await page.getByRole('button', { name: 'Use a business from my profile' }).click();
  await page.getByRole('button', { name: 'Kente studio · 10 Main Rd · Accra' }).click();
  await expect(page.getByLabel('Business or trading name')).toHaveValue('Kente studio');
  await expect(page.locator('#recipient_address')).toHaveValue('New warehouse');
  await expect(page.getByLabel('Delivery town or area')).toHaveValue('Accra');
  await page.getByRole('button', { name: 'Use name only' }).click();
  await expect(page.getByRole('checkbox', { name: /I own or represent/ })).not.toBeChecked();
});

test('old drafts require explicit conversion and pending requests replay the original fields and key', async ({ page, context }) => {
  await mockServices(context);
  await signIn(page);
  const key = '12345678-1234-4123-8123-123456789abc';
  const draft = { expires: Date.now() + 3600000, key, data: { service: 'bus_to_campus', booking_role: 'sender',
    campus: 'Legon', hall: 'Hall B', sender_address: 'Collection office', package_name: 'Books', parcel_count: '1',
    weight_known: 'false', value: '50' } };
  const seed = async value => page.evaluate(([k, d]) => localStorage.setItem(k, JSON.stringify(d)), [draftKey, value]);
  await seed(draft);
  await page.goto('/submit');
  await expect(page.getByRole('heading', { name: 'Your earlier booking draft' })).toBeVisible();
  await page.getByRole('button', { name: 'Use these details in the new form' }).click();
  await expect(page.getByRole('radio', { name: 'Personal delivery' })).not.toBeChecked();
  await expect(page.locator('#sender_address')).toHaveValue('Collection office');
  await expect(page.locator('#delivery_instructions')).toHaveValue('Legon · Hall B');
  await seed({ ...draft, pending: { key, photo: null } });
  const methods = [];
  await context.route(`${apiOrigin}/submit-package`, route => {
    const req = route.request();
    if (req.method() === 'OPTIONS') return route.fulfill({ headers: apiHeaders });
    methods.push(req.method());
    expect(req.headers()['idempotency-key']).toBe(key);
    if (req.method() === 'GET') return route.fulfill({ status: 404, headers: apiHeaders });
    expect(req.postData()).toContain('bus_to_campus');
    expect(req.postData()).toContain('Hall B');
    expect(req.postData()).not.toContain('name="purpose"');
    return route.fulfill({ headers: apiHeaders, json: { tracking_id: 'earlier123' } });
  });
  await page.reload();
  await expect(page.getByText(/check the original submission/)).toBeVisible();
  await page.getByRole('button', { name: 'Check or retry booking' }).click();
  await expect(page).toHaveURL('/deliveries/earlier123');
  expect(methods).toEqual(['GET', 'POST']);
  expect(await page.evaluate(k => localStorage.getItem(k), draftKey)).toBeNull();
});

test('a committed pending booking recovers its receipt before requesting the original photo', async ({ page, context }) => {
  await mockServices(context);
  await signIn(page);
  const key = 'bb64c581-996e-4932-9b57-dbae8f88b4de';
  await page.evaluate(([storageKey, key]) => localStorage.setItem(storageKey, JSON.stringify({
    version: 2, expires: Date.now() + 3600000, data: {}, hadPhoto: true,
    pending: { key, photo: { name: 'parcel.jpg', hash: 'original' }, payload: { service: 'general', purpose: 'personal', value: '0' } },
  })), [draftKey.replace(":v1:", ":v2:"), key]);
  await context.route(`${apiOrigin}/submit-package`, route => {
    if (route.request().method() === 'OPTIONS') return route.fulfill({ headers: apiHeaders });
    expect(route.request().method()).toBe('GET');
    return route.fulfill({ headers: apiHeaders, json: { tracking_id: 'already-booked' } });
  });
  await page.goto('/submit');
  await page.getByRole('button', { name: 'Check or retry booking' }).click();
  await expect(page).toHaveURL('/deliveries/already-booked');
});

test('populated dashboard uses the returned active status and links to the matching booking and public tracking', async ({ page, context }) => {
  await mockServices(context);
  const row = { tracking_id: 'active-general', package_name: 'Fabric samples', status: 'in_transit',
    status_display: 'Collected and in transit', pickup_area: 'Kumasi', delivery_area: 'Accra', created_at: '2026-12-01T11:00:00Z' };
  await context.route(`${apiOrigin}/dashboard`, route => route.fulfill({ headers: apiHeaders, json: {
    counts: { active: 1, completed: 0, total: 1 }, active: [row], recent: [row],
  } }));
  await signIn(page);
  const active = page.getByRole('region', { name: 'Active deliveries' });
  await expect(active.getByText('Collected and in transit')).toBeVisible();
  await expect(active.getByText('Kumasi → Accra')).toBeVisible();
  await expect(active.getByRole('link', { name: 'View details' })).toHaveAttribute('href', '/deliveries/active-general');
  await expect(active.getByRole('link', { name: 'Track package' })).toHaveAttribute('href', '/track?code=active-general');
  await expect(page.getByRole('region', { name: 'Recent bookings' }).getByText('Fabric samples')).toBeVisible();
});

test('an interrupted upload allows correcting a mismatched photo before retrying the frozen request', async ({ page, context }) => {
  await mockServices(context);
  await signIn(page);
  const key = 'cc64c581-996e-4932-9b57-dbae8f88b4de';
  const bytes = Buffer.from('R0lGODlhAQABAIAAAP///wAAACH5BAEAAAAALAAAAAABAAEAAAICRAEAOw==', 'base64');
  const hash = require('node:crypto').createHash('sha256').update(bytes).digest('hex');
  const draft = { version: 2, key, expires: Date.now() + 3600000, hadPhoto: true, data: {},
    pending: { key, photo: { name: 'parcel.gif', hash }, payload: { service: 'general', purpose: 'personal', value: '0' } } };
  await page.evaluate(([name, d]) => localStorage.setItem(name, JSON.stringify(d)), [draftKey.replace(':v1:', ':v2:'), draft]);
  const calls = [];
  await context.route(`${apiOrigin}/submit-package`, route => {
    const req = route.request();
    if (req.method() === 'OPTIONS') return route.fulfill({ headers: apiHeaders });
    expect(req.headers()['idempotency-key']).toBe(key);
    calls.push(req.method());
    if (req.method() === 'GET') return route.fulfill({ status: 404, headers: apiHeaders });
    expect(req.postData()).toContain('filename="parcel.gif"');
    return route.fulfill({ headers: apiHeaders, json: { tracking_id: 'corrected-photo' } });
  });
  await page.goto('/submit');
  const file = { name: 'parcel.gif', mimeType: 'image/gif', buffer: bytes };
  await page.getByLabel('Parcel photo (optional)').setInputFiles({ ...file, name: 'other.gif' });
  await page.getByRole('button', { name: 'Check or retry booking' }).click();
  await expect(page.getByRole('alert')).toContainText('Reselect the original photo');
  expect(calls).toEqual(['GET']);
  await page.getByLabel('Replace parcel photo').setInputFiles(file);
  await page.getByRole('button', { name: 'Check or retry booking' }).click();
  await expect(page).toHaveURL('/deliveries/corrected-photo');
  expect(calls).toEqual(['GET', 'GET', 'POST']);
});
