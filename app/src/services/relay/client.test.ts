import { createRelayClient } from './client';
import type { RegisterContact } from './types';

describe('RelayClient', () => {
  const fakeConfig = () => ({
    baseUrl: 'https://relay.example.com',
    apiKey: 'test-api-key',
  });
  const fakeInstallId = () => 'test-install-uuid-1234';

  it('sends proper headers including Bearer and X-Install-Id for register', async () => {
    let capturedUrl = '';
    let capturedInit: RequestInit | undefined;

    const fakeFetch: typeof fetch = async (input, init) => {
      capturedUrl = String(input);
      capturedInit = init;
      return {
        ok: true,
        json: async () => ({
          contacts: [{ phone_last4: '4567', status: 'pending' }],
        }),
      } as unknown as Response;
    };

    const client = createRelayClient({
      fetch: fakeFetch,
      getConfig: fakeConfig,
      getInstallId: fakeInstallId,
    });

    const contacts: RegisterContact[] = [{ name: 'Mum', phone: '+201001234567' }];
    const res = await client.register('Driver', contacts);

    expect(res).toEqual({
      contacts: [{ phone_last4: '4567', status: 'pending' }],
    });
    expect(capturedUrl).toBe('https://relay.example.com/v1/register');
    expect(capturedInit?.method).toBe('POST');
    const headers = capturedInit?.headers as Record<string, string>;
    expect(headers['Authorization']).toBe('Bearer test-api-key');
    expect(headers['X-Install-Id']).toBe('test-install-uuid-1234');
    expect(headers['Content-Type']).toBe('application/json');
    expect(JSON.parse(String(capturedInit?.body))).toEqual({
      driver_name: 'Driver',
      contacts,
    });
  });

  it('unregisters successfully with DELETE /v1/register', async () => {
    let capturedMethod = '';
    const fakeFetch: typeof fetch = async (_input, init) => {
      capturedMethod = init?.method ?? '';
      return {
        ok: true,
        json: async () => ({ ok: true }),
      } as unknown as Response;
    };

    const client = createRelayClient({
      fetch: fakeFetch,
      getConfig: fakeConfig,
      getInstallId: fakeInstallId,
    });

    const res = await client.unregister();
    expect(capturedMethod).toBe('DELETE');
    expect(res).toEqual({ ok: true });
  });

  it('queries health without requiring auth headers', async () => {
    let capturedHeaders: Record<string, string> = {};
    const fakeFetch: typeof fetch = async (_input, init) => {
      capturedHeaders = (init?.headers ?? {}) as Record<string, string>;
      return {
        ok: true,
        json: async () => ({ whatsapp: 'connected', version: '1' }),
      } as unknown as Response;
    };

    const client = createRelayClient({
      fetch: fakeFetch,
      getConfig: fakeConfig,
      getInstallId: fakeInstallId,
    });

    const res = await client.health();
    expect(res).toEqual({ whatsapp: 'connected', version: '1' });
    expect(capturedHeaders['Authorization']).toBeUndefined();
    expect(capturedHeaders['X-Install-Id']).toBeUndefined();
  });

  it('handles 429 rate limit response by returning null', async () => {
    const fakeFetch: typeof fetch = async () =>
      ({
        ok: false,
        status: 429,
        statusText: 'Too Many Requests',
        json: async () => ({ error: 'rate limited' }),
      }) as unknown as Response;

    const client = createRelayClient({
      fetch: fakeFetch,
      getConfig: fakeConfig,
      getInstallId: fakeInstallId,
    });

    const res = await client.register('Driver', []);
    expect(res).toBeNull();
  });

  it('handles bad JSON or invalid response schema by returning null', async () => {
    const fakeFetchBadJson: typeof fetch = async () =>
      ({
        ok: true,
        json: async () => {
          throw new Error('invalid json');
        },
      }) as unknown as Response;

    const clientBadJson = createRelayClient({
      fetch: fakeFetchBadJson,
      getConfig: fakeConfig,
      getInstallId: fakeInstallId,
    });
    expect(await clientBadJson.register('Driver', [])).toBeNull();

    const fakeFetchInvalidSchema: typeof fetch = async () =>
      ({
        ok: true,
        json: async () => ({ unknown_field: 123 }),
      }) as unknown as Response;

    const clientInvalid = createRelayClient({
      fetch: fakeFetchInvalidSchema,
      getConfig: fakeConfig,
      getInstallId: fakeInstallId,
    });
    expect(await clientInvalid.register('Driver', [])).toBeNull();
  });

  it('aborts when timeout is exceeded', async () => {
    const fakeFetch: typeof fetch = async (_input, init) => {
      return new Promise((resolve, reject) => {
        init?.signal?.addEventListener('abort', () => {
          reject(new Error('aborted'));
        });
      });
    };

    const client = createRelayClient({
      fetch: fakeFetch,
      getConfig: fakeConfig,
      getInstallId: fakeInstallId,
      timeoutDefaultMs: 50,
    });

    const res = await client.register('Driver', []);
    expect(res).toBeNull();
  });
});
