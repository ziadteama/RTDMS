import type {
  ContactRegisterStatus,
  DeleteRegisterResponse,
  HealthResponse,
  RegisterResponse,
  RegisterResponseContact,
} from './types';

const isObj = (v: unknown): v is Record<string, unknown> => typeof v === 'object' && v !== null && !Array.isArray(v);
const isStr = (v: unknown): v is string => typeof v === 'string';

const REGISTER_STATUSES: readonly ContactRegisterStatus[] = ['pending', 'ok', 'opted_out', 'invalid', 'failed'];

export function parseRegisterResponse(v: unknown): RegisterResponse | null {
  if (!isObj(v) || !Array.isArray(v.contacts)) return null;
  const contacts: RegisterResponseContact[] = [];
  for (const item of v.contacts) {
    if (!isObj(item) || !isStr(item.phone_last4)) return null;
    if (!REGISTER_STATUSES.includes(item.status as ContactRegisterStatus)) return null;
    contacts.push({
      phone_last4: item.phone_last4,
      status: item.status as ContactRegisterStatus,
    });
  }
  return { contacts };
}

export function parseDeleteResponse(v: unknown): DeleteRegisterResponse | null {
  if (!isObj(v) || typeof v.ok !== 'boolean') return null;
  return { ok: v.ok };
}

export function parseHealthResponse(v: unknown): HealthResponse | null {
  if (!isObj(v) || !isStr(v.whatsapp) || !isStr(v.version)) return null;
  if (!['connected', 'disconnected', 'pairing'].includes(v.whatsapp)) return null;
  return {
    whatsapp: v.whatsapp as 'connected' | 'disconnected' | 'pairing',
    version: v.version,
  };
}
