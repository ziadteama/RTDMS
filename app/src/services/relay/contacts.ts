import type { Contact, ContactRegisterStatus } from '@/state/secure';

import { normalizeE164 } from '../phone';
import { relay, type SosClient } from './client';
import type { CloudContact } from './types';

const STATUS: Record<CloudContact['status'], ContactRegisterStatus> = {
  invited: 'pending', accepted: 'ok', declined: 'opted_out', opted_out: 'opted_out', invalid: 'invalid',
};

/**
 * Mirrors the emergency contacts to the cloud SOS service. Phone SMS never depends on it:
 * without a configured service contacts stay as saved, and a failure only marks them.
 */
export async function syncRelayContacts(driverName: string, contacts: Contact[], client: SosClient = relay): Promise<Contact[]> {
  // Demo and an unconfigured build never fabricate a registration result.
  if (!client.configured()) return contacts;
  // Nothing to remove for an install the service has never seen.
  if (!contacts.length && !client.registered()) return contacts;
  const saved = contacts.map((c) => ({ ...c, phone: normalizeE164(c.phone) }));
  const remote = await client.syncContacts(driverName, saved).catch(() => null);
  return saved.map((c) => {
    const match = remote?.find((r) => r.phone_last4 === c.phone.slice(-4) && r.name === c.name.slice(0, 60).trim());
    return { ...c, relayStatus: !remote ? 'failed' as const : match ? STATUS[match.status] : 'pending' as const };
  });
}
