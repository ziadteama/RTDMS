import { router, Stack } from 'expo-router';
import type { ReactNode } from 'react';

import { GuidedPage } from '@/components/flow';
import { useT, type StringKey } from '@/i18n';

/** Steps of the first run, in order: the progress bar of the approved design. */
const STEPS = {
  consent: 'setup.title.consent',
  permissions: 'setup.title.permissions',
  keepRunning: 'setup.title.phone',
  pair: 'setup.title.pair',
  calibrate: 'cal.title',
  contacts: 'setup.title.contacts',
  test: 'setup.title.test',
  ready: 'setup.title.ready',
} as const satisfies Record<string, StringKey>;

export type StepName = keyof typeof STEPS;

/** A guided page under its own header. `progress={false}` when opened after setup. */
export function SetupPage({ step, progress = true, onBack, actions, children }: {
  step: StepName;
  progress?: boolean;
  onBack?: () => void;
  actions?: ReactNode;
  children: ReactNode;
}) {
  const t = useT();
  const names = Object.keys(STEPS);
  return (
    <>
      <Stack.Screen options={{ headerShown: false }} />
      <GuidedPage
        title={t(STEPS[step])}
        onBack={onBack ?? (router.canGoBack() ? () => router.back() : undefined)}
        progress={progress ? { step: names.indexOf(step) + 1, total: names.length } : undefined}
        actions={actions}
      >
        {children}
      </GuidedPage>
    </>
  );
}
