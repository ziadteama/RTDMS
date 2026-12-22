import { router } from 'expo-router';

import { t } from '@/i18n';

import { ContentState } from './content-state';
import { GuidedPage } from './flow';

export function UnavailablePage({ title }: { title: string }) {
  return <GuidedPage title={title} onBack={router.canGoBack() ? () => router.back() : undefined}>
    <ContentState state="empty" title={t('common.notReady')} />
  </GuidedPage>;
}
