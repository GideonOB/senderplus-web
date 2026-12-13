// Store only assignment IDs and tracking references. Serialize account changes
// with writes so an old request cannot restore a cleared snapshot.
export function jobCache(storage) {
  const key = 'today';
  let account;
  let queue = Promise.resolve();
  function enqueue(work) {
    const result = queue.then(work);
    queue = result.catch(() => {});
    return result;
  }
  return {
    select(id) {
      if (account === id) return queue;
      account = id;
      return enqueue(async () => {
        const raw = await storage.getItem(key);
        if (raw && (!id || JSON.parse(raw).account !== id)) await storage.removeItem(key);
      });
    },
    read(id) {
      return enqueue(async () => {
        if (id !== account) return null;
        const raw = await storage.getItem(key);
        if (!raw) return null;
        const data = JSON.parse(raw);
        if (data.account === id && Date.now() - data.synced < 12 * 3600000) return data;
        await storage.removeItem(key);
        return null;
      });
    },
    save(id, jobs, synced) {
      return enqueue(async () => {
        if (account === id) await storage.setItem(key, JSON.stringify({
          account: id, synced, jobs: jobs.map(({ id, tracking }) => ({ id, tracking })),
        }));
      });
    },
  };
}

export function manualDirections(stop) {
  return [
    [stop.address, stop.area, stop.region, stop.campus, stop.hall].filter(Boolean).join(', ') || 'Address unavailable',
    stop.entrance && 'Entrance · ' + stop.entrance,
    stop.landmark && 'Landmark · ' + stop.landmark,
    stop.gps && 'GhanaPostGPS · ' + stop.gps,
    stop.instructions,
  ].filter(Boolean);
}

function validPin(pin) {
  return Array.isArray(pin) && pin.length === 2 && pin.every(Number.isFinite)
    && Math.abs(pin[0]) <= 90 && Math.abs(pin[1]) <= 180;
}

export function stopDirections(stop) {
  const destination = validPin(stop.pin) ? stop.pin.join(',')
    : [stop.address, stop.area, stop.region].filter(Boolean).join(', ');
  return destination ? 'https://www.google.com/maps/dir/?api=1&destination=' + encodeURIComponent(destination) : null;
}

export function reviewedDirections(job) {
  const route = job.reviewed_route;
  if (job.route_review_required || !route?.id || !Array.isArray(route.waypoints)) return null;
  const points = [job.pickup?.pin, ...route.waypoints, job.delivery?.pin];
  return mapSections(points);
}

export function pickupDirections(job) {
  if (job.stage !== 'assigned' || job.approach_review_required !== false || !reviewedDirections(job)) return null;
  const route = job.reviewed_approach;
  // Only an explicit server clearance without a required road route permits a direct handoff.
  if (route === null) return { points: [], sections: [{ start: 0, end: 0, url: stopDirections(job.pickup) }] };
  if (!route?.id || !Array.isArray(route.waypoints)) return null;
  return mapSections([route.origin, ...route.waypoints, job.pickup.pin]);
}

function mapSections(points) {
  if (!points.every(validPin)) return null;

  // Maps URLs support three intermediate stops in mobile browsers. The
  // destination of each section is the origin of the next one.
  const sections = [];
  const edgesPerSection = 4;
  for (let i = 0; i < points.length - 1; i += edgesPerSection) {
    const end = Math.min(i + edgesPerSection, points.length - 1);
    const via = points.slice(i + 1, end).map(pin => pin.join(',')).join('|');
    const url = 'https://www.google.com/maps/dir/?api=1&travelmode=driving'
      + '&origin=' + encodeURIComponent(points[i].join(','))
      + '&destination=' + encodeURIComponent(points[end].join(','))
      + (via ? '&waypoints=' + encodeURIComponent(via) : '');
    sections.push({ url, start: i, end });
  }
  return { points, sections };
}

// A detail screen can stay open while dispatch changes the route or vehicle.
// Review IDs are immutable. An ineligible route has no ID on the fresh read.
export async function routeIsCurrent(base, token, job, signal, request = fetch, pickup = false) {
  const { data } = await getJobData(base, token, job.id, signal, request);
  return data?.id === job.id && data.version === job.version && data.revision === job.revision
    && !!data.reviewed_route && data.reviewed_route.id === job.reviewed_route?.id
    && !data.route_review_required
    && (!pickup || (!!pickupDirections(data) && !!pickupDirections(job)
      && data.reviewed_approach?.id === job.reviewed_approach?.id));
}

export async function getJobData(base, token, id, signal, request = fetch) {
  const response = await request(base.replace(/\/$/, '') + '/driver/jobs' + (id == null ? '' : '/' + id), {
    signal, headers: { Authorization: 'Bearer ' + token },
  });
  if ([401, 403, 404].includes(response.status)) return { revoked: true };
  if (!response.ok) throw new Error('Job check failed');
  return { data: await response.json() };
}

export const approachMessages = {
  on_route: 'You’re on the approved route. Continue to pickup.',
  continue: 'Continue to pickup.',
  approaching: 'You’re approaching pickup.',
  refresh: 'Refresh your location to continue.',
  deviation: 'You appear to have moved away from the approved route. Stop safely, refresh GPS or contact dispatch.',
  review: 'This route needs dispatch review. Contact dispatch before travelling.',
  restricted: 'A vehicle restriction affects your route. Stop safely and contact dispatch.',
};

// Only start the first remaining section. The server advances the remaining
// stops after a verified fix, even when the app has been away in Maps.
export async function resumePickup(base, token, job, signal, request = fetch) {
  const { data } = await getJobData(base, token, job.id, signal, request);
  if (!data || data.id !== job.id || data.version !== job.version || data.revision !== job.revision
      || !pickupDirections(job) || data.reviewed_route?.id !== job.reviewed_route?.id
      || data.reviewed_approach?.id !== job.reviewed_approach?.id) return null;
  return pickupDirections(data)?.sections[0]?.url || null;
}
