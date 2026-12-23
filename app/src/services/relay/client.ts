import { parseContact, parseContacts, parseEmergency } from './parse';
import { session, type CloudSession } from './session';
import type { CloudContact, CloudEmergency, EmergencyCreate } from './types';

export type EmergencyResult = { status: number; emergency: CloudEmergency | null };

/** The driver side of the v2 API. Null = not set up or unreachable. */
export function createSosClient(cloud: CloudSession) {
  const emergency = async (method: 'GET' | 'POST', path: string, body?: unknown, beforeSend?: () => boolean): Promise<EmergencyResult | null> => {
    const res = await cloud.request({ method, path, body, beforeSend });
    return res && { status: res.status, emergency: res.status < 300 ? parseEmergency(res.body) : null };
  };
  const at = (clientId: string) => `/emergencies/${encodeURIComponent(clientId)}`;
  const contactAction = async (id: string, action: 'invite' | 'revoke') => {
    const res = await cloud.request({ method: 'POST', path: `/contacts/${encodeURIComponent(id)}/${action}` });
    return res && { status: res.status, contact: res.status === 200 ? parseContact(res.body) : null };
  };
  return {
    configured: cloud.configured,
    registered: cloud.registered,
    /**
     * Replaces the cloud's contact list. A new contact's row carries its invite code, once.
     * `driverPhone`: a number to share, null to delete it, omitted to leave it as it is.
     */
    async syncContacts(
      driverName: string, contacts: { name: string; phone: string; active?: boolean }[], driverPhone?: string | null,
    ): Promise<CloudContact[] | null> {
      const res = await cloud.request({ method: 'PUT', path: '/contacts', body: {
        driver_name: driverName.slice(0, 60) || 'Driver',
        driver_phone: driverPhone,
        contacts: contacts.map(({ name, phone, active }) => ({ name: name.slice(0, 60), phone, active })),
      } });
      return res?.status === 200 ? parseContacts(res.body) : null;
    },
    /** A fresh invite code; any older one stops working. */
    invite: (contactId: string) => contactAction(contactId, 'invite'),
    revoke: (contactId: string) => contactAction(contactId, 'revoke'),
    create: (input: EmergencyCreate, beforeSend?: () => boolean) => emergency('POST', '/emergencies', input, beforeSend),
    get: (clientId: string) => emergency('GET', at(clientId)),
    /** Stops queued cloud sends without telling anyone. */
    cancel: (clientId: string) => emergency('POST', `${at(clientId)}/cancel`, { reason: 'driver_ok' }),
    /** Stops queued sends and tells those already reached that the driver is OK. */
    retract: (clientId: string) => emergency('POST', `${at(clientId)}/retract`, { reason: 'driver_ok' }),
    unregister: cloud.remove,
  };
}

export type SosClient = ReturnType<typeof createSosClient>;
export const relay = createSosClient(session);
