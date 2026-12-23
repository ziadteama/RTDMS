/**
 * FR-CON-2: the invite code goes as an ordinary text from the driver's own SIM, only after the driver
 * has seen it and tapped send. The state shown is what Android reported, and lives in memory only.
 */
import { create } from 'zustand';

import SahiNative from '@modules/sahi-native';
import { t } from '@/i18n';
import { drivingNow } from '@/screens/drive/use-driving-lock';
import type { Contact } from '@/state/secure';
import { useSettings } from '@/state/settings';

import { active, snapshots } from './sos-controller';
import { fitted } from './sos-message';

export type InviteSend = 'sending' | 'sent' | 'delivered' | 'failed' | 'unknown' | 'blocked';
/** By phone number, so a changed number never inherits the old one's "sent". */
export const useInvites = create<{ byPhone: Record<string, InviteSend> }>(() => ({ byPhone: {} }));

export const inviteText = (driverName: string | undefined, code: string) =>
  fitted(driverName, (name) => t('invites.sms', { name, code }));

/** An unreadable SOS state counts as an SOS. */
function sosRunning(): boolean {
  try {
    return snapshots().some(active);
  } catch {
    return true;
  }
}

export async function sendInvite(contact: Contact, code: string): Promise<void> {
  const { demo, driverName } = useSettings.getState();
  if (demo || useInvites.getState().byPhone[contact.phone] === 'sending') return;
  const set = (state: InviteSend) => useInvites.setState((s) => ({ byPhone: { ...s.byPhone, [contact.phone]: state } }));
  if (drivingNow() || sosRunning()) return set('blocked');
  set('sending');
  try {
    // The same one-text native path as the test message.
    set(SahiNative?.sendTestSms ? await SahiNative.sendTestSms(contact.phone, inviteText(driverName, code)) : 'failed');
  } catch {
    set('unknown');
  }
}
