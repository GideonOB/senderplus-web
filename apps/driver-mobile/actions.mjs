export function actionPath(api, id) {
  return api.replace(/\/$/, '') + '/driver/jobs/' + id + '/actions';
}

export async function recover(api, token, pending, request = fetch) {
  const { id, version, request_id } = pending;
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 10_000);
  try {
    const response = await request(actionPath(api, id) + '/' + version + '/' + request_id, {
      headers: { Authorization: 'Bearer ' + token },
      signal: controller.signal,
    });
    if (response.status === 404) return null;
    if (!response.ok) throw new Error('Could not check confirmation. Refresh to retry.');
    return await response.json();
  } catch (error) {
    if (controller.signal.aborted) {
      throw new Error('Confirmation check timed out. Retry or refresh to check again.');
    }
    throw error;
  } finally {
    clearTimeout(timeout);
  }
}

export async function sendAction(api, token, job, input, request = fetch) {
  const { photo, ...fields } = input;
  const form = new FormData();
  for (const [name, value] of Object.entries(fields)) form.append(name, String(value));
  if (photo) form.append('photo', photo);
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 30000);
  let response;
  try {
    response = await request(actionPath(api, job.id), {
      method: 'POST', headers: { Authorization: 'Bearer ' + token }, body: form, signal: controller.signal,
    });
    if (response.ok) return await response.json();
  } catch {
    const receipt = await recover(api, token, { id: job.id, ...fields }, request);
    if (receipt) return receipt;
    throw new Error('Confirmation unavailable. Retry the same request or refresh.');
  } finally {
    clearTimeout(timeout);
  }
  if (response.status === 409 || response.status === 404) throw new Error('Job changed. Refresh access.');
  if (response.status === 400 || response.status === 413) throw new Error('Check the details or choose a smaller JPEG photo.');
  throw new Error('Confirmation unavailable. Retry or refresh.');
}
