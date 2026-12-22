/** E1: the settings home. Parked only (app/_layout). */
import { router } from 'expo-router';
import { Pressable, View } from 'react-native';

import { Car } from '@/components/car';
import { Row, Section } from '@/components/list';
import { Card, PanelStatusBar, useInsets } from '@/components/panel';
import { Screen } from '@/components/screen';
import { Segmented } from '@/components/segmented';
import { Text } from '@/components/text';
import { useT } from '@/i18n';
import { useLive } from '@/state/live';
import { useSettings, type Units } from '@/state/settings';
import { spacing, TAB_BAR, useTheme } from '@/theme';

export function Settings() {
  const t = useT();
  const { scheme } = useTheme();
  const insets = useInsets();
  const online = useLive((s) => s.connection === 'online');
  const both = useSettings((s) => s.role === 'both');
  const units = useSettings((s) => s.units);
  const set = useSettings((s) => s.set);
  return (
    <Screen contentContainerStyle={{ paddingTop: insets.top + spacing.xs, paddingBottom: insets.bottom + TAB_BAR.space }}>
      <PanelStatusBar dark={false} />
      <Pressable accessibilityRole="button" accessibilityLabel={`${t('settings.title')}. ${t(online ? 'live.connected' : 'live.notConnected')}`} onPress={() => router.push('/health')}>
        <Card style={{ flexDirection: 'row', alignItems: 'center' }}>
          <View style={{ flex: 1, gap: spacing.xs }}>
            <Text variant="title" accessibilityRole="header">{t('settings.title')}</Text>
            <Text tone="secondary">{t(online ? 'live.connected' : 'live.notConnected')}</Text>
          </View>
          <Car face={online ? 'ok' : 'offline'} height={84} />
        </Card>
      </Pressable>
      <Section>
        <Row icon="camera" label={t('settings.unit')} chevron onPress={() => router.push('/settings/unit')} />
        <Row icon="download" label={t('settings.update')} chevron onPress={() => router.push('/settings/update')} />
      </Section>
      <Section>
        <Row icon="notifications" label={t('settings.alerts')} chevron onPress={() => router.push('/settings/alerts')} />
        <Row icon="crash" label={t('settings.emergency')} chevron onPress={() => router.push('/settings/emergency')} />
        <Row icon="person" label={t('settings.contacts')} chevron onPress={() => router.push('/contacts')} />
        {both ? <Row icon="sms" label={t('settings.inbox')} chevron onPress={() => router.push('/contact/inbox')} /> : null}
      </Section>
      <Section>
        <Row icon="info" label={t('settings.privacy')} chevron onPress={() => router.push('/privacy')} />
        <Row icon="phone" label={t('settings.devices')} chevron onPress={() => router.push('/settings/devices')} />
        <Row icon="check" label={t('settings.permissions')} chevron onPress={() => router.push('/settings/permissions')} />
        <Row icon="settings" label={t('settings.keepRunning')} chevron onPress={() => router.push('/keep-running')} />
        <Row icon="info" label={t('settings.about')} chevron onPress={() => router.push('/settings/about')} />
      </Section>
      <Card style={{ paddingHorizontal: 0, paddingVertical: spacing.sm, gap: 0 }}>
        <Segmented<'dark' | 'light'>
          label={t('settings.theme')}
          value={scheme}
          options={(['dark', 'light'] as const).map((v) => ({ value: v, label: t(`settings.theme.${v}`) }))}
          onChange={(theme) => set({ theme })}
        />
        <Segmented<Units>
          label={t('settings.units')}
          value={units}
          options={[{ value: 'kmh', label: t('common.kmh') }, { value: 'mph', label: t('common.mph') }]}
          onChange={(v) => set({ units: v })}
        />
      </Card>
    </Screen>
  );
}
