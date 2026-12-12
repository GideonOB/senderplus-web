import React, { useEffect, useRef, useState } from 'react';
import { AppState, Pressable, StyleSheet, Text, View } from 'react-native';
import * as Location from 'expo-location';
import { randomUUID } from 'expo-crypto';
import storage from 'expo-sqlite/kv-store';
import { dispatchApi, outcomes, position, reply, secondsLeft, sharedNotice } from './offers.mjs';

const base = process.env.EXPO_PUBLIC_API_BASE_URL;
const dark = '#142C37';
const red = '#B22222';
const teal = '#77C4E0';
const s = StyleSheet.create({
  stack: { gap: 12 },
  panel: { backgroundColor: dark, padding: 16, borderRadius: 18, gap: 14 },
  light: { color: 'white', lineHeight: 23, fontSize: 16 },
  label: { color: teal, fontWeight: '700', letterSpacing: 1.2 },
  button: { minHeight: 52, justifyContent: 'center', borderRadius: 12, padding: 12 },
  buttonText: { fontSize: 17, fontWeight: '700', textAlign: 'center' },
  card: { backgroundColor: 'white', padding: 16, gap: 12, borderRadius: 18, borderTopWidth: 6, borderColor: teal },
  title: { color: dark, fontWeight: '700', fontSize: 21 },
  amount: { color: dark, fontSize: 32, fontWeight: '800' },
  body: { fontSize: 16, lineHeight: 23, color: dark },
  alert: { color: red, fontWeight: '700', fontSize: 17 },
});

function Control({ title, onPress, disabled, color = teal }) {
  return <Pressable accessibilityRole="button" disabled={disabled} onPress={onPress}
    style={({ pressed }) => [s.button, { backgroundColor: color, opacity: disabled || pressed ? .55 : 1 }]}>
    <Text style={[s.buttonText, { color: color === red ? 'white' : dark }]}>{title}</Text>
  </Pressable>;
}

function Card({ item, snapshot, busy, submit }) {
  const [tick, setTick] = useState(performance.now());
  useEffect(() => {
    const interval = setInterval(() => setTick(performance.now()), 1000);
    return () => clearInterval(interval);
  }, []);
  const left = secondsLeft(item.deadline, snapshot.now, tick - snapshot.start);
  return <View style={s.card}>
    <Text style={s.alert}>{left ? 'NEW OFFER   ·   ' + Math.floor(left / 60) + ':' + String(left % 60).padStart(2, '0') + ' left' : 'Offer expired'}</Text>
    <Text style={s.body}>Proposed earnings</Text>
    <Text style={s.amount}>{item.currency} {item.earnings}</Text>
    <Text style={s.body}>PICKUP  ·  ~{item.proximity_km} km straight-line</Text>
    <Text style={s.title}>{item.pickup}</Text>
    {item.pickup_minutes != null && <Text style={s.body}>Estimated approach: {item.pickup_minutes} min</Text>}
    <Text style={s.body}>↓  DELIVERY  ·  ~{item.route_km} km reviewed route</Text>
    <Text style={s.title}>{item.delivery}</Text>
    <Text style={s.body}>{item.count} × {item.size} · {item.category} · {item.weight_kg} kg total · {item.load}{item.special_handling ? ' · Special handling required' : ''}</Text>
    {!!item.others && <Text style={s.body}>{sharedNotice(item.others)}</Text>}
    <Control title="Accept Delivery" disabled={!left || busy} onPress={() => submit(item.id, 'accept')} />
    <Control title="Ignore" color="#E9EFF2" disabled={!left || busy} onPress={() => submit(item.id, 'ignore')} />
  </View>;
}

export async function leave(session) {
  const key = 'stop-offers:' + session.accountId;
  await storage.setItem(key, '1');
  await dispatchApi(base, session.token)('availability', { offline: true });
  await storage.removeItem(key);
}

export default function PartnerHome({ session, vehicles, refreshJobs }) {
  const [snapshot, update] = useState(null);
  const [vehicle, choose] = useState(vehicles[0].id);
  const [busy, setBusy] = useState('');
  const [notice, notify] = useState('');
  const [error, fail] = useState('');
  const [active, focus] = useState(AppState.currentState === 'active');
  const current = useRef(null);
  const api = dispatchApi(base, session.token);
  const account = session.accountId;
  const online = snapshot?.online;
  const consent = 'offer-session:' + account;

  async function sync(operation, input) {
    if (current.current || AppState.currentState !== 'active') return;
    const ticket = {};
    current.current = ticket;
    const valid = () => current.current === ticket && AppState.currentState === 'active';
    setBusy(operation);
    try {
      let result;
      const stopping = operation === 'Offline' || await storage.getItem('stop-offers:' + account);
      if (!valid()) return;
      if (stopping) {
        await leave(session);
        if (valid()) notify('Offline. Your current job stays in Today.');
      } else if (input) {
        result = await reply(api, storage, account, input);
      } else {
        result = await reply(api, storage, account);
        if (!valid()) return;
        const automatic = operation === 'Sync' && !error && online &&
          Date.parse(snapshot.now) - Date.parse(snapshot.captured_at) >= snapshot.gps_seconds * 1000 &&
          await storage.getItem(consent) === snapshot.session;
        if (!valid()) return;
        if (automatic || operation === 'GPS') {
          let fix;
          try { fix = await position(Location, !automatic, valid); }
          catch (e) {
            if (valid() && online) await leave(session);
            throw new Error('Location unavailable. ' + e.message);
          }
          if (!valid()) return;
          const response = await api('availability', { ...fix, vehicle, session: online ? snapshot.session : undefined });
          await storage.setItem(consent, response.session);
        }
      }
      if (!valid()) return;
      if (result) {
        notify(outcomes[result] || 'No confirmation yet. Check Today or retry the offer.');
        if (result === 'accepted') refreshJobs();
      }
      const start = performance.now();
      const data = await api('offers');
      if (!valid()) return;
      // Keep just the IDs that were visible, so a return from Maps can show a lost race.
      const seenKey = 'seen-offers:' + account;
      const seen = JSON.parse(await storage.getItem(seenKey) || '[]');
      if (!valid()) return;
      const changed = data.recent.find(row => seen.includes(row.id));
      await storage.setItem(seenKey, JSON.stringify(data.offers.map(item => item.id)));
      if (!valid()) return;
      if (!result && changed) notify(outcomes[changed.outcome]);
      if (!result && snapshot && snapshot.busy !== data.busy) refreshJobs();
      if (data.vehicle) choose(data.vehicle);
      update({ ...data, start });
      fail('');
    } catch (e) {
      if (valid()) fail(/location|GPS|eligibility|availability|device time/i.test(e.message) ? e.message
        : 'Connection lost. Check for confirmation before travelling. Retry sync.');
    } finally {
      if (current.current === ticket) {
        current.current = null;
        setBusy('');
      }
    }
  }

  useEffect(() => {
    const listener = AppState.addEventListener('change', state => {
      focus(state === 'active');
      if (state !== 'active') { current.current = null; setBusy(''); }
    });
    return () => { current.current = null; listener.remove(); };
  }, []);
  useEffect(() => {
    if (!active || busy) return;
    if (!snapshot && !error) { sync('Sync'); return; }
    if (!online && !error) return;
    const timer = setTimeout(() => sync('Sync'), (snapshot?.refresh_seconds || 20) * 1000);
    return () => clearTimeout(timer);
  }, [snapshot, active, busy, error, online]);

  const submit = (id, action) => sync(action === 'accept' ? 'Accepting' : 'Ignoring', { id, action, request_id: randomUUID() });
  return <View style={s.stack}>
    <View style={s.panel}>
      <Text style={s.label}>{error ? 'SYNC PAUSED' : !snapshot ? 'CHECKING AVAILABILITY…' : online ? 'ONLINE' : 'OFFLINE'}</Text>
      {vehicles.map(v => <Control key={v.id} title={(v.id === vehicle ? '✓  ' : '') + v.label}
        color={v.id === vehicle ? teal : 'white'} disabled={!!busy || online}
        onPress={() => choose(v.id)} />)}
      <Text style={s.light}>{online ? 'Go offline to switch vehicles. ' : ''}Sender+ uses foreground GPS to find nearby pickups while you’re online. No background tracking.</Text>
      {!!snapshot && !error && <Text style={s.light}>{snapshot.location_error || (online ? 'GPS fresh' : 'GPS off')} · Synced {new Date(snapshot.now).toLocaleTimeString()}</Text>}
      {(online || error) && <Control title="Go Offline" color={red} disabled={!!busy} onPress={() => sync('Offline')} />}
      {!!snapshot && <Control title={online ? 'Refresh location' : 'Go Online'} disabled={!!busy} onPress={() => sync('GPS')} />}
      {!!error && <Control color="white" title="Retry sync" disabled={!!busy} onPress={() => sync('Sync')} />}
    </View>
    {!!error && <Text accessibilityRole="alert" style={s.alert}>{error}</Text>}
    {!!busy && busy !== 'Sync' && <Text style={s.body}>{busy}…</Text>}
    {!!notice && <Text accessibilityLiveRegion="polite" style={s.title}>{notice}</Text>}
    {active && !error && online && (snapshot.busy ? <Text style={s.body}>Active delivery · See Today below.</Text>
      : snapshot.offers.length ? snapshot.offers.map(item =>
        <Card key={item.id} item={item} snapshot={snapshot} busy={!!busy} submit={submit} />)
        : <Text style={s.body}>No nearby deliveries yet. Searching while you’re online…</Text>)}
  </View>;
}
