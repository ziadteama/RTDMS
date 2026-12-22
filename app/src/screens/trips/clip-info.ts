import { t } from '@/i18n';
import { MB } from '@/services/clips';
import type { Clip } from '@/state/db-api';
import { formatDateTime, formatTime } from '@/utils/format';

export const clipKind = (clip: Clip) =>
  t(clip.kind === 'crash' || clip.kind === 'manual' || clip.kind === 'unresponsive' ? `clips.kind.${clip.kind}` : 'clips.kind.other');

export const mb = (bytes: number) => Math.round(bytes / MB);
export const clipSize = (clip: Clip) => (clip.size === null ? t('clips.sizeUnknown') : t('clips.size', { mb: mb(clip.size) }));
export const clipTime = (clip: Clip) => (clip.eventTime === null ? t('common.unknown') : formatTime(clip.eventTime));
export const clipWhen = (clip: Clip) => (clip.eventTime === null ? t('common.unknown') : formatDateTime(clip.eventTime));
