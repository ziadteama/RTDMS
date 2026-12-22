import { router, useFocusEffect } from 'expo-router';
import { useCallback, useEffect, useRef, useState } from 'react';
import { AppState, Linking } from 'react-native';

import { Button } from '@/components/button';
import { Scene, TitleCard } from '@/components/flow';
import type { IconName } from '@/components/icon';
import { PhoneSettings } from '@/components/illustrations';
import { Row, Section } from '@/components/list';
import { useT, type StringKey } from '@/i18n';
import { permission, type PermissionKey, type PermissionState } from '@/services/permissions';
import { useSettings } from '@/state/settings';

import { useSetupStep } from './progress';
import { SetupPage } from './setup-page';

// FR-SET-2. Driver only; the contact path never reaches this screen. Asked in this order.
const ITEMS: { key: PermissionKey; icon: IconName; name: StringKey; why: StringKey; blocked: StringKey }[] = [
  { key: 'notifications', icon: 'notifications', name: 'onb.perm.notifications', why: 'onb.perm.notificationsWhy', blocked: 'onb.perm.notificationsBlocked' },
  { key: 'location', icon: 'location', name: 'onb.perm.location', why: 'onb.perm.locationWhy', blocked: 'onb.perm.locationBlocked' },
  { key: 'bluetooth', icon: 'bluetooth', name: 'onb.perm.bluetooth', why: 'onb.perm.bluetoothWhy', blocked: 'onb.perm.bluetoothBlocked' },
  { key: 'sms', icon: 'sms', name: 'onb.perm.sms', why: 'onb.perm.smsWhy', blocked: 'onb.perm.smsBlocked' },
];

type States = Partial<Record<PermissionKey, PermissionState>>;
const passes = (s: PermissionState | undefined) => s === 'granted' || s === 'unsupported';

export default function Permissions() {
  const t = useT();
  const [state, setState] = useState<States>({});
  const [blockedKey, setBlockedKey] = useState<PermissionKey | null>(null);
  const [busy, setBusy] = useState(false);
  const blockedNow = useRef<PermissionKey | null>(null);
  const onboarded = useSettings((s) => s.onboarded);
  useSetupStep('/permissions');

  // A check cannot tell "blocked" from "not asked": keep what a request told us until it is granted.
  const check = useCallback(async () => {
    const results = await Promise.all(ITEMS.map(async (i) => [i.key, await permission(i.key, false)] as const));
    setState(Object.fromEntries(results));
    const key = blockedNow.current;
    if (key && passes(results.find(([k]) => k === key)?.[1])) {
      blockedNow.current = null;
      setBlockedKey(null);
    }
  }, []);
  useFocusEffect(useCallback(() => { void check(); }, [check]));
  useEffect(() => {
    const sub = AppState.addEventListener('change', (s) => { if (s === 'active') void check(); });
    return () => sub.remove();
  }, [check]);

  const allow = async () => {
    setBusy(true);
    let blocked: PermissionKey | null = null;
    for (const i of ITEMS) {
      if (passes(state[i.key])) continue;
      const result = await permission(i.key, true);
      setState((prev) => ({ ...prev, [i.key]: result }));
      if (result === 'denied') blocked ??= i.key;
    }
    blockedNow.current = blocked;
    setBlockedKey(blocked);
    setBusy(false);
  };

  const blocked = ITEMS.find((i) => i.key === blockedKey);
  if (blocked) {
    const name = t(blocked.name);
    return (
      <SetupPage step="permissions" progress={!onboarded} onBack={() => setBlockedKey(null)}>
        <Scene><PhoneSettings glyph="pin" switches={false} /></Scene>
        <TitleCard title={t('onb.perm.blockedTitle', { name })} copy={t(blocked.blocked)}>
          <Button title={t('onb.perm.openSettings')} onPress={() => void Linking.openSettings()} />
          <Button title={t('onb.perm.back')} variant="ghost" onPress={() => setBlockedKey(null)} />
        </TitleCard>
      </SetupPage>
    );
  }

  const all = ITEMS.every((i) => passes(state[i.key]));
  return (
    <SetupPage
      step="permissions"
      progress={!onboarded}
      actions={all
        // Opened from Settings there is no next step.
        ? <Button title={t('onb.continue')} onPress={() => (onboarded ? router.back() : router.push('/keep-running'))} />
        : <Button title={t('onb.perm.allow')} loading={busy} onPress={() => void allow()} />}
    >
      <TitleCard title={t(all ? 'onb.perm.allTitle' : 'onb.perm.askTitle')} copy={t(all ? 'onb.perm.allCopy' : 'onb.perm.askCopy')} />
      <Section title={t('onb.perm.list')}>
        {ITEMS.map((i) => (
          <Row
            key={i.key}
            icon={passes(state[i.key]) ? 'check' : i.icon}
            label={t(i.name)}
            detail={state[i.key] === 'granted' ? t('onb.perm.granted') : state[i.key] === 'unsupported' ? t('onb.perm.unsupported') : t(i.why)}
          />
        ))}
      </Section>
    </SetupPage>
  );
}
