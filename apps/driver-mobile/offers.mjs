export function sharedNotice(others) {
  if (!others) return '';
  return 'We shared this delivery with ' + others + ' other driver' + (others === 1 ? '' : 's') +
    '. Kindly accept promptly if you can complete it.';
}

export function secondsLeft(deadline, serverNow, elapsed) {
  return Math.max(0, Math.ceil((Date.parse(deadline) - Date.parse(serverNow) - Math.max(0, elapsed)) / 1000));
}

export const outcomes = {
  accepted: 'Acceptance confirmed. Check Today for your current job.',
  ignored: 'Offer ignored.',
  expired: 'Offer expired.',
  lost: 'This delivery has been accepted by another driver.',
  revoked: 'Offer withdrawn. Check eligibility or contact dispatch for review.',
};

export async function position(location, ask, active = () => true) {
  const permission = ask ? await location.requestForegroundPermissionsAsync()
    : await location.getForegroundPermissionsAsync();
  if (!permission.granted) throw new Error('Allow foreground location in settings to receive nearby offers.');
  if (!await location.hasServicesEnabledAsync()) throw new Error('Turn on location services and refresh GPS.');
  if (!active()) throw new Error('Return to Sender+ to refresh location.');
  let timer;
  const timeout = new Promise((_, reject) => {
    timer = setTimeout(() => reject(new Error('GPS timed out. Move outdoors and retry.')), 20000);
  });
  const { timestamp, coords } = await Promise.race([
    location.getCurrentPositionAsync({ accuracy: location.Accuracy.High }), timeout,
  ]).finally(() => clearTimeout(timer));
  if (!coords.accuracy) throw new Error('GPS accuracy unavailable. Move outdoors and retry.');
  return { captured_at: new Date(timestamp).toISOString(), latitude: coords.latitude,
    longitude: coords.longitude, accuracy: coords.accuracy };
}

export function dispatchApi(base, token, request = fetch) {
  return async (path, payload) => {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 12000);
    try {
      const response = await request(base.replace(/\/$/, '') + '/driver/' + path, {
        method: payload ? 'POST' : 'GET', signal: controller.signal,
        headers: { Authorization: 'Bearer ' + token, 'Content-Type': 'application/json' },
        body: payload ? JSON.stringify(payload) : undefined,
      });
      const data = await response.json();
      if (response.ok) return data;
      if ([401, 403].includes(response.status)) throw new Error('Eligibility changed. Refresh access.');
      if ([400, 409].includes(response.status)) throw new Error(data.detail || 'Check your location and retry.');
      throw new Error('Dispatch unavailable. Retry shortly.');
    } finally { clearTimeout(timer); }
  };
}

// Persist one receipt lookup, never an action to submit in the background.
export async function reply(api, storage, account, input) {
  const key = 'offer-receipt:' + account;
  if (input) await storage.setItem(key, JSON.stringify(input));
  const pending = input || JSON.parse(await storage.getItem(key) || 'null');
  if (!pending) return null;
  const path = 'offers/' + pending.id;
  const result = input
    ? await api(path + '/respond', { action: input.action, request_id: input.request_id })
    : await api(path + '/responses/' + pending.request_id);
  if (result.outcome && !outcomes[result.outcome]) throw new Error('Check confirmation again.');
  if (result.outcome) await storage.removeItem(key);
  return result.outcome || 'unknown';
}
