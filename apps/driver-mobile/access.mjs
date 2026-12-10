export const messages = {
  no_application: 'Contact Sender+ staff to start your driver review.',
  pending: 'Your application is awaiting review. Check back after staff contact you.',
  declined: 'Your application was declined. Contact the review team for next steps.',
  suspended: 'Your driver access is suspended. Contact the review team.',
  expired: 'Your approval has expired. Ask staff about renewal.',
  role_required: 'Your review is approved. Ask an administrator to enable your driver role.',
  vehicle_required: 'Your review is approved. Ask staff to confirm your vehicle and authorization.',
  ready: 'You are cleared to work with the vehicles listed below.',
};

export async function loadAccess(base, token, signal, request = fetch) {
  const headers = { Authorization: 'Bearer ' + token };
  for (const [path, method] of [['/auth/session', 'POST'], ['/driver/status', 'GET']]) {
    const response = await request(base.replace(/\/$/, '') + path, { method, headers, signal });
    if (!response.ok) throw new Error(response.status === 409
      ? 'Your existing account needs linking. Contact Sender+ support.'
      : 'Could not verify access. Check your connection and retry, or sign in again.');
    if (method === 'GET') {
      const result = await response.json();
      if (!Object.prototype.hasOwnProperty.call(messages, result?.state) || !Array.isArray(result.eligible_vehicles)) {
        throw new Error('Could not read your driver status. Please retry.');
      }
      return result;
    }
  }
}
