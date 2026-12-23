import type { CallTarget } from '@/state/settings';

/** Who the SOS calls after the messages: the first contact (else the emergency number), the emergency number, or nobody. */
export function callNumber(target: CallTarget, contacts: readonly { phone: string }[], emergencyNumber: string): string | null {
  if (target === 'off') return null;
  return target === 'contact' && contacts[0]?.phone ? contacts[0].phone : emergencyNumber;
}
