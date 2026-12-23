/**
 * E3: the unit's software. The update flow needs a unit that reports the "ota" capability, and there
 * is no update path in the app yet, so only demo mode steps through it.
 */
import { router, useFocusEffect } from 'expo-router';
import { useCallback, useState } from 'react';
import { ActivityIndicator } from 'react-native';

import { Button } from '@/components/button';
import { Car } from '@/components/car';
import { Scene, TitleCard } from '@/components/flow';
import { DashboardUnit, type GlyphName } from '@/components/illustrations';
import { ProgressBar } from '@/components/progress-bar';
import { Text } from '@/components/text';
import { UPDATE_STATES, useSettingsDemo, type UpdateState } from '@/demo/settings';
import { useT, type StringKey } from '@/i18n';
import { pi } from '@/services/pi';
import { useLive } from '@/state/live';
import { useTheme } from '@/theme';

import { Page } from './page';

type UnitSoftware = { version: string | null; ota: boolean };

const text = (v: unknown) => (typeof v === 'string' && v ? v : null);
const software = (health: unknown): UnitSoftware | null => {
  if (typeof health !== 'object' || health === null) return null;
  const h = health as { software_version?: unknown; capabilities?: unknown };
  return { version: text(h.software_version), ota: Array.isArray(h.capabilities) && h.capabilities.includes('ota') };
};

const read = () => pi().get('/health', 3000).then(software, () => null);

const VIEWS: Record<UpdateState, { art: GlyphName | 'drive'; title: StringKey; copy: StringKey }> = {
  current: { art: 'check', title: 'update.current', copy: 'update.currentCopy' },
  available: { art: 'update', title: 'update.available', copy: 'update.availableCopy' },
  moving: { art: 'drive', title: 'update.moving', copy: 'update.movingCopy' },
  downloading: { art: 'update', title: 'update.downloading', copy: 'update.downloadingCopy' },
  restarting: { art: 'retry', title: 'update.restarting', copy: 'update.restartingCopy' },
  done: { art: 'check', title: 'update.done', copy: 'update.doneCopy' },
  rollback: { art: 'retry', title: 'update.rollback', copy: 'update.rollbackCopy' },
  failed: { art: 'failed', title: 'update.failed', copy: 'update.failedCopy' },
  offline: { art: 'minus', title: 'update.offline', copy: 'update.offlineCopy' },
};

function DemoUpdate({ demo }: { demo: NonNullable<ReturnType<typeof useSettingsDemo>> }) {
  const t = useT();
  const { colors } = useTheme();
  const [state, setState] = useState<UpdateState>('current');
  const view = VIEWS[state];
  const go = (next: UpdateState, title: StringKey, variant: 'primary' | 'ghost' = 'primary') =>
    <Button title={t(title)} variant={variant} onPress={() => setState(next)} />;
  return (
    <Page title={t('settings.update')}>
      <Scene caption={t('live.demo')}>{view.art === 'drive' ? <Car face="drive" height={150} /> : <DashboardUnit mode={view.art} />}</Scene>
      <TitleCard title={t(view.title)} copy={t(view.copy, { version: demo.version, next: demo.next })}>
        {state === 'downloading' ? (
          <>
            <Text variant="label">{t('update.progress', { next: demo.next, percent: demo.percent })}</Text>
            <ProgressBar label={t('update.downloading')} value={demo.percent} />
          </>
        ) : null}
        {state === 'restarting' ? <ActivityIndicator color={colors.text} accessibilityLabel={t('update.restarting')} /> : null}
        {state === 'current' ? go('available', 'update.check')
          : state === 'available' ? <>{go('downloading', 'update.now')}{go('current', 'update.later', 'ghost')}</>
          : state === 'failed' ? go('available', 'common.retry')
          : state === 'offline' ? go('current', 'common.retry')
          : state === 'done' || state === 'rollback' ? go('current', 'update.ok') : null}
        {/* Demo only: walk every state without pretending a real unit did anything. */}
        <Button title={t('update.demoNext')} variant="ghost"
          onPress={() => setState(UPDATE_STATES[(UPDATE_STATES.indexOf(state) + 1) % UPDATE_STATES.length]!)} />
      </TitleCard>
    </Page>
  );
}

export default function Update() {
  const t = useT();
  const demo = useSettingsDemo();
  const online = useLive((s) => s.connection === 'online');
  const [unit, setUnit] = useState<UnitSoftware | null | 'loading'>('loading');
  useFocusEffect(useCallback(() => {
    if (!online || demo) return;
    let alive = true;
    void read().then((result) => { if (alive) setUnit(result); });
    return () => { alive = false; };
  }, [online, demo]));

  if (demo) return <DemoUpdate demo={demo} />;
  if (online && unit === 'loading') {
    return (
      <Page title={t('settings.update')}>
        <Scene><DashboardUnit mode="clock" /></Scene>
        <TitleCard title={t('update.checking')} />
      </Page>
    );
  }
  if (!online || !unit || unit === 'loading') {
    return (
      <Page title={t('settings.update')}>
        <Scene><DashboardUnit mode="minus" /></Scene>
        <TitleCard title={t('update.offline')} copy={t('update.offlineUnit')}>
          <Button title={t('common.retry')} onPress={() => { setUnit('loading'); void read().then(setUnit); }} />
          <Button title={t('update.checkUnit')} variant="secondary" onPress={() => router.push('/settings/unit')} />
        </TitleCard>
      </Page>
    );
  }
  return (
    <Page title={t('settings.update')}>
      <Scene><DashboardUnit mode="check" /></Scene>
      <TitleCard
        title={unit.version ? t('update.version', { version: unit.version }) : t('update.versionUnknown')}
        copy={t(unit.ota ? 'update.notInApp' : 'update.withService')}
      />
    </Page>
  );
}
