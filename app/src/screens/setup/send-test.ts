/** A8: one real test text per contact, only ever called from a tap. The result is what Android reported. */
import { create } from 'zustand';

import SahiNative from '@modules/sahi-native';
import { t } from '@/i18n';
import { db } from '@/state/db';
import type { Contact } from '@/state/secure';
import { useSettings } from '@/state/settings';

export const useSending = create<{ ids: readonly string[] }>(() => ({ ids: [] }));

export async function sendTest(contact: Contact): Promise<void> {
  if (useSettings.getState().demo || useSending.getState().ids.includes(contact.id)) return;
  useSending.setState((s) => ({ ids: [...s.ids, contact.id] }));
  const at = Date.now();
  const store = (result: 'sent' | 'delivered' | 'failed' | 'unknown') => {
    const info = db.contact(contact.id) ?? { id: contact.id, role: 'sms' as const, active: true, enrolment: 'unknown' as const };
    db.saveContact({ ...info, lastTest: { at, result } });
  };
  try {
    // Stored before sending: if the app is closed now, the test reads as not confirmed.
    store('unknown');
    const send = SahiNative?.sendTestSms;
    store(send ? await SahiNative!.sendTestSms!(contact.phone, t('test.sms')) : 'failed');
  } catch {
    store('unknown');
  } finally {
    useSending.setState((s) => ({ ids: s.ids.filter((id) => id !== contact.id) }));
  }
}
