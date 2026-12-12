import React, { useEffect, useState } from 'react';
import { AppState, Button, SafeAreaView, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';
import * as SecureStore from 'expo-secure-store';
import { createClient, processLock } from '@supabase/supabase-js';
import PartnerHome, { leave } from './PartnerHome';
import Today, { summaries } from './Today';
import { driverSession, messages } from './access.mjs';

const api = process.env.EXPO_PUBLIC_API_BASE_URL;
const url = process.env.EXPO_PUBLIC_SUPABASE_URL;
const key = process.env.EXPO_PUBLIC_SUPABASE_PUBLISHABLE_KEY;
const client = api && url && key && createClient(url, key, { auth: {
  storage: { getItem: SecureStore.getItemAsync, setItem: SecureStore.setItemAsync, removeItem: SecureStore.deleteItemAsync },
  persistSession: true, autoRefreshToken: true, detectSessionInUrl: false, lock: processLock,
} });

export default function App() {
  const [session, setSession] = useState(undefined);
  const [attempt, retry] = useState(0);
  const [result, setResult] = useState(null);
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [notice, setNotice] = useState('');
  const [jobsVersion, reloadJobs] = useState(0);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (!client) return;
    const { data } = client.auth.onAuthStateChange((_event, next) => {
      summaries.select(next?.user.id ?? null).catch(() => {});
      setSession(previous => driverSession(previous, next, api));
    });
    const focus = state => {
      if (state === 'active') {
        client.auth.startAutoRefresh();
        retry(n => n + 1);
      } else client.auth.stopAutoRefresh();
    };
    focus(AppState.currentState);
    const listener = AppState.addEventListener('change', focus);
    return () => { listener.remove(); data.subscription.unsubscribe(); client.auth.stopAutoRefresh(); };
  }, []);
  useEffect(() => {
    if (!session) return;
    const controller = new AbortController();
    let current = true;
    const timeout = setTimeout(() => controller.abort(), 15000);
    session.loadAccess(session.token, controller.signal).then(outcome => {
      if (current) setResult({ session, attempt, ...outcome });
    }).finally(() => clearTimeout(timeout));
    return () => { current = false; clearTimeout(timeout); controller.abort(); };
  }, [session, attempt]);

  async function authenticate() {
    setNotice('');
    setBusy(true);
    try {
      if (session && result?.status?.kind !== 'fleet') await leave(session).catch(() => {});
      const { error } = session ? await client.auth.signOut({ scope: 'local' })
        : await client.auth.signInWithPassword({ email: email.trim(), password });
      if (error) throw error;
      setPassword('');
      if (session) setResult(null);
    } catch (error) { setNotice(error.message); }
    finally { setBusy(false); }
  }
  const response = result?.session === session && result?.attempt === attempt ? result : null;
  const partner = response?.status?.kind === 'partner' && response.status.state === 'ready';
  return <SafeAreaView style={styles.screen}><ScrollView keyboardShouldPersistTaps="handled" contentContainerStyle={styles.body}>
    <Text style={styles.brand}>Sender+ Driver</Text><Text accessibilityRole="header" style={styles.title}>{partner ? 'Welcome' + (session.name ? ', ' + session.name : '') : session ? 'Driver access' : 'Driver sign-in'}</Text>
    {!client ? <Text>Driver app configuration is missing.</Text> : session === undefined ? <Text>Restoring sign-in…</Text> : session ? <>
      {partner ? !busy && <PartnerHome key={session.accountId} session={session} vehicles={response.status.eligible_vehicles}
        refreshJobs={() => reloadJobs(n => n + 1)} /> : response?.status ? <View style={styles.card}><Text style={styles.copy}>{messages[response.status.state]}</Text>
        {response.status.eligible_vehicles.map(vehicle => <Text key={vehicle.id} style={styles.copy}>{vehicle.label}</Text>)}</View>
        : <Text accessibilityLiveRegion="polite">{response?.error || 'Checking current approval…'}</Text>}
      <Button title={response?.error ? 'Retry' : 'Refresh access'} onPress={() => retry(n => n + 1)} />
      <Today jobsVersion={jobsVersion} key={session.accountId} session={session} response={response} refresh={() => retry(n => n + 1)} />
      <Button title="Sign out" disabled={busy} onPress={authenticate} />
    </> : <>
      <Text>Email</Text><TextInput style={styles.input} accessibilityLabel="Email" autoCapitalize="none" keyboardType="email-address" value={email} onChangeText={setEmail} />
      <Text>Password</Text><TextInput style={styles.input} accessibilityLabel="Password" secureTextEntry value={password} onChangeText={setPassword} />
      <Button title={busy ? 'Signing in…' : 'Sign in'} disabled={busy || !email.trim() || !password} onPress={authenticate} />
    </>}
    {!!notice && <Text accessibilityRole="alert">{notice}</Text>}
  </ScrollView></SafeAreaView>;
}
const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: '#f5f8f6' }, body: { padding: 24, paddingTop: 60, gap: 16 },
  brand: { color: '#286173', fontWeight: '700' }, title: { fontSize: 32, fontWeight: '700', color: '#18312f' },
  copy: { color: '#18312f', fontSize: 18 }, card: { backgroundColor: '#e0f1ef', borderRadius: 12, padding: 16, gap: 12 },
  input: { backgroundColor: 'white', borderWidth: 1, borderColor: '#68827c', borderRadius: 8, padding: 12, fontSize: 16 },
});
