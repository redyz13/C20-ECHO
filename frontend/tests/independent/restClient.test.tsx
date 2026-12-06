/** @jest-environment node */

import { getApiErrorCode, getRestClient } from '../../src/api/client';
import { getHealth, getMyProfile } from '../../src/generated/sdk.gen';

jest.mock('expo-constants', () => ({
  __esModule: true,
  default: {
    expoConfig: {
      extra: {
        publicEnvironment: {
          apiUrl: 'https://api.example.test',
        },
      },
    },
  },
}));

describe('IV_1_2793f2e0b7b9b35e RNF_I_3 - configured REST client', () => {
  const fetchMock = jest.spyOn(globalThis, 'fetch');

  beforeEach(() => {
    fetchMock.mockReset();
  });

  afterAll(() => {
    fetchMock.mockRestore();
  });

  it('retains the health operation and calls the configured endpoint', async () => {
    fetchMock.mockResolvedValueOnce(
      new Response(JSON.stringify({ status: 'UP' }), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      }),
    );
    const client = getRestClient();
    if (!client) throw new Error('Configured REST endpoint was not available');

    const result = await getHealth({ client });

    expect(result.data).toEqual({ status: 'UP' });
    const request = fetchMock.mock.calls[0]?.[0];
    if (!(request instanceof Request))
      throw new Error('REST request was not a Request');
    expect(new URL(request.url).pathname).toBe('/actuator/health');
  });

  it('uses the configured versioned REST endpoint and exposes a stable API error code', async () => {
    fetchMock.mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          code: 'AUTHENTICATION_REQUIRED',
          correlationId: 'synthetic-correlation-id',
        }),
        {
          status: 401,
          headers: { 'Content-Type': 'application/json' },
        },
      ),
    );
    const client = getRestClient('synthetic-bearer-token');
    if (!client) throw new Error('Configured REST endpoint was not available');

    let failure: unknown;
    try {
      await getMyProfile({ client, throwOnError: true });
    } catch (error) {
      failure = error;
    }

    expect(getApiErrorCode(failure)).toBe('AUTHENTICATION_REQUIRED');
    const request = fetchMock.mock.calls[0]?.[0];
    if (!(request instanceof Request))
      throw new Error('REST request was not a Request');
    expect(new URL(request.url).pathname).toBe('/api/v1/profiles/me');
    expect(request.headers.get('Authorization')).toBe(
      'Bearer synthetic-bearer-token',
    );
  });

  it('does not expose malformed error codes as stable API codes', () => {
    expect(
      getApiErrorCode({ code: 'unexpected message with spaces' }),
    ).toBeUndefined();
  });

  it('IV_1_2793f2e0b7b9b35e RNF_I_3 - retains health and sends versioned REST requests with stable errors', async () => {
    fetchMock
      .mockResolvedValueOnce(Response.json({ status: 'UP' }))
      .mockResolvedValueOnce(
        Response.json({ code: 'AUTHENTICATION_REQUIRED' }, { status: 401 }),
      );
    const client = getRestClient('synthetic-bearer-token');
    if (!client) throw new Error('Configured REST endpoint was not available');

    const health = await getHealth({ client });
    expect(health.data).toEqual({ status: 'UP' });
    let failure: unknown;
    try {
      await getMyProfile({ client, throwOnError: true });
    } catch (error) {
      failure = error;
    }
    expect(getApiErrorCode(failure)).toBe('AUTHENTICATION_REQUIRED');
    expect(fetchMock).toHaveBeenCalledTimes(2);
    const requests = fetchMock.mock.calls.map(([request]) => {
      if (!(request instanceof Request))
        throw new Error('REST request was not a Request');
      return [request.method, request.url];
    });
    expect(requests).toEqual([
      ['GET', 'https://api.example.test/actuator/health'],
      ['GET', 'https://api.example.test/api/v1/profiles/me'],
    ]);
  });
});
