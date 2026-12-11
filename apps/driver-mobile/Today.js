import React, { useEffect, useState } from 'react';
import { Button, Linking, StyleSheet, Text, View } from 'react-native';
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

export default function Today({ session, response, refresh }) {
  const [snapshot, setSnapshot] = useState(null);
  const [selected, select] = useState(null);
  const [result, setResult] = useState(null);
  const [mapError, setMapError] = useState('');
  const account = session.accountId;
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
      <Stop title="Pickup" stop={detail.pickup} />
      {url ? <Button title="Navigate to pickup" onPress={() => Linking.openURL(url).catch(() => setMapError('Could not open Google Maps. Use the pickup address above.'))} />
        : <Text>Pickup directions unavailable</Text>}
      {!!mapError && <Text>{mapError}</Text>}
      <Stop title="Delivery" stop={detail.delivery} />
    </View>;
  }
  return <View style={styles.panel}><Text style={styles.title}>Today</Text>
    {offline ? <>
      <Text>Could not sync assignments.</Text><Button title="Retry jobs" onPress={refresh} />
      {snapshot && Date.now() - snapshot.synced < 12 * 3600000 && <>
        <Text>Cached · Last synced {new Date(snapshot.synced).toLocaleString()}</Text>
        {snapshot.jobs.map(job => <Text key={job.id}>{job.tracking}</Text>)}
      </>}
    </> : !latest ? <Text>Loading assignments…</Text> : latest.jobs.length ? latest.jobs.map(job =>
      <Button key={job.id} title={job.tracking} onPress={() => { setMapError(''); select(job.id); }} />)
      : <Text>No current assignments.</Text>}
  </View>;
}
