import type { CallTarget } from '@/state/settings';

/** Who the SOS calls after the messages. Emergency services are never dialled automatically (FR-SOS-7: tap to call). */
export function callNumber(target: CallTarget, contacts: readonly { phone: string }[]): string | null {
  return target === 'contact' ? contacts[0]?.phone || null : null;
}
