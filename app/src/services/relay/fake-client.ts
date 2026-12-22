import type { RelayClient } from './client';
import type {
  DeleteRegisterResponse,
  HealthResponse,
  RegisterContact,
  RegisterResponse,
} from './types';

export function createFakeRelayClient(): RelayClient {
  return {
    async register(_driverName: string, contacts: RegisterContact[]): Promise<RegisterResponse> {
      return {
        contacts: contacts.map((c) => ({
          phone_last4: c.phone.slice(-4),
          status: 'ok',
        })),
      };
    },

    async unregister(): Promise<DeleteRegisterResponse> {
      return { ok: true };
    },

    async health(): Promise<HealthResponse> {
      return { whatsapp: 'connected', version: '1' };
    },
  };
}

export const fakeRelayClient = createFakeRelayClient();
