import React, { useEffect, useState } from 'react';
import { Button, Linking, StyleSheet, Text, View } from 'react-native';
import * as ImagePicker from 'expo-image-picker';
import { randomUUID } from 'expo-crypto';
import { recover, sendAction } from './actions.mjs';
import storage from 'expo-sqlite/kv-store';
import { getJobData, jobCache, pickupDirections } from './jobs.mjs';

export const summaries = jobCache(storage);
const api = process.env.EXPO_PUBLIC_API_BASE_URL;
const styles = StyleSheet.create({
  panel: { gap: 12, paddingVertical: 12 }, title: { fontSize: 24, fontWeight: '700' },
  heading: { fontSize: 18, fontWeight: '600' },
});

function Stop({ title, stop }) {
  const location = [stop.address, stop.area, stop.region, stop.campus, stop.hall].filter(Boolean).join(', ');
  return <View style={styles.panel}>
    <Text style={styles.heading}>{title}</Text><Text>{location || 'Address unavailable'}</Text>
    {!!stop.gps && <Text>GhanaPostGPS · {stop.gps}</Text>}
    {!!stop.pin && <Text>Confirmed pin · {stop.pin.join(', ')}</Text>}
    <Text>{[stop.contact, stop.phone].filter(Boolean).join(' · ') || 'Contact unavailable'}</Text>
    {[stop.operator, stop.reference, stop.arrival, stop.instructions].filter(Boolean).map((line, i) => <Text key={i}>{line}</Text>)}
  </View>;
}

const labels = { arrive: 'Arrived at pickup', collect: 'Confirm collection', deliver: 'Confirm delivery' };
const reasons = { no_answer: 'No answer', wrong_address: 'Wrong address', refusal: 'Refusal',
  missing_parcel: 'Missing parcel', damage: 'Damage' };

function Actions({ job, submit, busy }) {
  const [reporting, report] = useState(false);
  if (!job.actions?.length) return <Text>Waiting for dispatch. Custody remains with the {job.custody}.</Text>;
  return <View style={styles.panel}>
    <Text>Custody · {job.custody}</Text>
    {job.actions.filter(action => labels[action]).map(action =>
      <Button key={action} disabled={busy} title={labels[action]} onPress={() => submit(action)} />)}
    {job.actions.includes('deliver') && <Text>Choose one delivery photo to confirm handover.</Text>}
    <Button disabled={busy} title={reporting ? 'Cancel report' : 'Report a problem'} onPress={() => report(!reporting)} />
    {reporting && Object.entries(reasons).map(([code, label]) =>
      <Button key={code} title={label} disabled={busy} onPress={() => submit('problem', code)} />)}
  </View>;
}

export default function Today({ session, response, refresh }) {
  const [snapshot, setSnapshot] = useState(null);
  const [selected, select] = useState(null);
  const [result, setResult] = useState(null);
  const [mapError, setMapError] = useState('');
  const account = session.accountId;
  const pendingPrefix = 'delivery-receipt-' + account + '-';
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState('');
  const [retry, setRetry] = useState(null);

  async function submit(job, action, reason, previous) {
    setBusy(true);
    setNotice('');
    const pendingKey = pendingPrefix + job.id;
    let input = previous;
    try {
      if (!input) {
        let photo;
        if (action === 'deliver') {
          const picked = await ImagePicker.launchImageLibraryAsync({ mediaTypes: ['images'], quality: 0.75 });
          if (picked.canceled) return;
          const asset = picked.assets[0];
          photo = { uri: asset.uri, name: asset.fileName || 'proof.jpg', type: asset.mimeType || 'image/jpeg' };
        }
        input = { action, version: job.version, revision: job.revision, request_id: randomUUID(),
          device_time: new Date().toISOString(), photo };
        if (reason) input.reason = reason;
      }
      if (action === 'deliver') {
        await storage.setItem(pendingKey, JSON.stringify({
          id: job.id, version: job.version, request_id: input.request_id,
        }));
      }
      const receipt = await sendAction(api, session.token, job, input);
      setRetry(null);
      setNotice(receipt.action === 'deliver' ? 'Delivery confirmed.' : 'Recorded. Custody: ' + receipt.custody);
      if (action === 'deliver') await storage.removeItem(pendingKey).catch(() => {});
      refresh();
    } catch (error) {
      setNotice(error.message);
      if (input) setRetry({ id: job.id, input });
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    if (busy || response?.status?.state !== 'ready') return;
    let active = true;
    async function checkReceipt() {
      const keys = await storage.getAllKeys();
      for (const key of keys.filter(key => key.startsWith(pendingPrefix))) {
        const saved = await storage.getItem(key);
        if (!saved || !active) continue;
        const pending = JSON.parse(saved);
        const receipt = await recover(api, session.token, pending);
        if (!active) return;
        if (receipt?.action === 'deliver') {
          setNotice('Delivery confirmed for job ' + pending.id + '.');
          await storage.removeItem(key);
          setRetry(null);
          select(null);
        }
      }
    }
    checkReceipt().catch(() => { if (active) setNotice('Refresh to check the last delivery.'); });
    return () => { active = false; };
  }, [busy, response, session.token, pendingPrefix]);

  useEffect(() => {
    let active = true;
    summaries.read(account).then(data => { if (active && data) setSnapshot(old => old || data); }).catch(() => {});
    return () => { active = false; };
  }, [account]);

  useEffect(() => {
    if (!response) return;
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 15000);
    let active = true;
    function replace(jobs) {
      const synced = Date.now();
      setSnapshot({ jobs, synced });
      summaries.save(account, jobs, synced).catch(() => {});
    }
    async function sync() {
      if (response.denied || (response.status && response.status.state !== 'ready')) {
        replace([]);
        select(null);
        return;
      }
      if (!response.status) return;
      const list = await getJobData(api, session.token, null, controller.signal);
      if (!active) return;
      const jobs = list.revoked ? [] : list.data;
      replace(jobs);
      let detail;
      if (selected && jobs.some(job => job.id === selected)) {
        const checked = await getJobData(api, session.token, selected, controller.signal);
        if (!active) return;
        if (checked.revoked) {
          replace(jobs.filter(job => job.id !== selected));
          select(null);
        } else detail = checked.data;
      } else if (selected) select(null);
      setResult({ response, selected, jobs, detail });
    }
    sync().catch(() => { if (active) setResult({ response, selected, error: true }); });
    return () => { active = false; controller.abort(); clearTimeout(timer); };
  }, [response, session, selected, account]);

  if (response?.denied || (response?.status && response.status.state !== 'ready')) return null;
  const latest = response && result?.response === response && result.selected === selected ? result : null;
  const offline = response?.error || latest?.error;
  const detail = latest?.detail;
  if (detail) {
    const url = pickupDirections(detail.pickup);
    return <View style={styles.panel}>
      <Button title="Back to Today" onPress={() => select(null)} />
      <Text style={styles.title}>Job details</Text><Text selectable>{detail.tracking}</Text>
      <Text style={styles.heading}>{detail.parcel || 'Parcel'}</Text>
      {[detail.description, detail.handling, detail.vehicle].filter(Boolean).map((s, i) => <Text key={i}>{s}</Text>)}
      {!!notice && <Text accessibilityLiveRegion="polite">{notice}</Text>}
      <Actions key={detail.revision} job={detail} busy={busy} submit={(action, reason) => submit(detail, action, reason)} />
      {retry?.id === detail.id && retry.input.revision === detail.revision &&
        <Button disabled={busy} title="Retry confirmation" onPress={() => submit(detail, retry.input.action, null, retry.input)} />}
      <Stop title="Pickup" stop={detail.pickup} />
      {url ? <Button title="Navigate to pickup" onPress={() => Linking.openURL(url).catch(() => setMapError('Could not open Google Maps. Use the pickup address above.'))} />
        : <Text>Pickup directions unavailable</Text>}
      {!!mapError && <Text>{mapError}</Text>}
      <Stop title="Delivery" stop={detail.delivery} />
    </View>;
  }
  return <View style={styles.panel}><Text style={styles.title}>Today</Text>
    {!!notice && <Text accessibilityLiveRegion="polite">{notice}</Text>}
    {offline ? <>
      <Text>Could not sync assignments.</Text><Button title="Retry jobs" onPress={refresh} />
      {snapshot && Date.now() - snapshot.synced < 12 * 3600000 && <>
        <Text>Cached · Last synced {new Date(snapshot.synced).toLocaleString()}</Text>
        {snapshot.jobs.map(job => <Text key={job.id}>{job.tracking}</Text>)}
      </>}
    </> : !latest ? <Text>Loading assignments…</Text> : latest.jobs.length ? latest.jobs.map(job =>
      <Button key={job.id} title={job.tracking} onPress={() => { setMapError(''); setNotice(''); select(job.id); }} />)
      : <Text>No current assignments.</Text>}
  </View>;
}
