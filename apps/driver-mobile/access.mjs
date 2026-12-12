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

// Each sign-in owns its setup flag. An in-flight request for an old account
// can only update its own closure, even if it finishes after an account switch.
export function driverSession(previous, next, base, request = fetch) {
  if (!next) return null;
  const accountId = next.user.id;
  const token = next.access_token;
  if (previous?.accountId === accountId) {
    return previous.token === token ? previous : { ...previous, token };
  }

  let established = false;
  async function loadAccess(token, signal) {
    const headers = { Authorization: 'Bearer ' + token };
    const origin = base.replace(/\/$/, '');
    try {
      if (!established) {
        const setup = await request(origin + '/auth/session', { method: 'POST', headers, signal });
        if (setup.status === 409) return { denied: true, error: 'Your existing account needs linking. Contact Sender+ support.' };
        if ([401, 403].includes(setup.status)) return { denied: true, error: "Access denied. Please sign in again." };
        if (!setup.ok) throw new Error();
        established = true;
      }
      const response = await request(origin + '/driver/status', { method: 'GET', headers, signal });
      if ([401, 403].includes(response.status)) return { denied: true, error: "Access denied. Please sign in again." };
      if (!response.ok) throw new Error();
      const status = await response.json();
      if (!Object.prototype.hasOwnProperty.call(messages, status?.state) || !Array.isArray(status.eligible_vehicles)) {
        return { error: 'Could not read your driver status. Please retry.' };
      }
      return { status };
    } catch {
      return { error: signal?.aborted ? 'Connection timed out. Please retry.'
        : 'Could not verify access. Check your connection and retry, or sign in again.' };
    }
  }
  const first = next.user.user_metadata?.first_name;
  return { accountId, token, loadAccess, name: typeof first === 'string' ? first.slice(0, 32) : '' };
}
