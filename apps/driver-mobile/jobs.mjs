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

export function stopDirections(stop) {
  const pin = stop.pin;
  const coordinates = Array.isArray(pin) && pin.length === 2 && pin.every(Number.isFinite)
    && Math.abs(pin[0]) <= 90 && Math.abs(pin[1]) <= 180;
  const destination = coordinates ? pin.join(',')
    : [stop.address, stop.area, stop.region].filter(Boolean).join(', ');
  return destination ? 'https://www.google.com/maps/dir/?api=1&destination=' + encodeURIComponent(destination) : null;
}

export async function getJobData(base, token, id, signal, request = fetch) {
  const response = await request(base.replace(/\/$/, '') + '/driver/jobs' + (id == null ? '' : '/' + id), {
    signal, headers: { Authorization: 'Bearer ' + token },
  });
  if ([401, 403, 404].includes(response.status)) return { revoked: true };
  if (!response.ok) throw new Error('Job check failed');
  return { data: await response.json() };
}
