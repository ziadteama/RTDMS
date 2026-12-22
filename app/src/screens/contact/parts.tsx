/** What the emergency-contact screens share. */
import { router } from 'expo-router';
import { useEffect, useState, type ReactNode } from 'react';

import { GuidedPage, Scene, TitleCard } from '@/components/flow';
import { Envelope } from '@/components/illustrations';
import { t, type StringKey } from '@/i18n';
import type { ContactRequest } from '@/services/relay/contact-role';
import { formatDateTime } from '@/utils/format';

export const backTo = (fallback: '/role' | '/contact/inbox') => () =>
  (router.canGoBack() ? router.back() : router.replace(fallback));

export function Page({ title, onBack, step, children }: { title: string; onBack?: () => void; step?: number; children: ReactNode }) {
  return <GuidedPage title={title} onBack={onBack} progress={step ? { step, total: 3 } : undefined}>{children}</GuidedPage>;
}

/** Nothing here works without the cloud service, and nothing pretends to. */
export function Unavailable({ title, onBack }: { title: string; onBack?: () => void }) {
  return (
    <Page title={title} onBack={onBack}>
      <Scene><Envelope glyph="minus" /></Scene>
      <TitleCard title={t('cloud.unavailable')} copy={t('cloud.unavailableCopy')} />
    </Page>
  );
}

/** Navigates once the new role has been rendered, so the route guards already allow it. */
export function useGo() {
  const [to, setTo] = useState<'/contact/inbox' | '/contact/consent' | '/consent' | null>(null);
  useEffect(() => {
    if (to) router.replace(to);
  }, [to]);
  return setTo;
}

export const kindLabel = (r: ContactRequest) => t(`request.kind.${r.kind}` as StringKey);
export const when = (r: ContactRequest) => formatDateTime(r.createdAt);
export const who = (r: ContactRequest) => r.driverName && r.driverName !== 'Driver' ? r.driverName : t('request.driver');
