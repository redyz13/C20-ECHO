import Constants from 'expo-constants';
import {
  clearPendingBinding,
  clearSessionCredential,
  getCsrfToken,
  isNativeSession,
  readPendingBinding,
  savePendingBinding,
  saveSessionCredential,
  setCsrfToken,
} from '../auth/session';
import { createClient } from '../generated/client';

export { getHealth } from '../generated/sdk.gen';

const API_ERROR_CODE = /^[A-Z][A-Z0-9_]*$/;

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null;
}

function configuredEndpoint(kind: 'apiUrl' | 'wsUrl'): string | undefined {
  const configured: unknown = Constants.expoConfig?.extra?.publicEnvironment;
  if (
    typeof configured !== 'object' ||
    configured === null ||
    !(kind in configured)
  )
    return;
  const value: unknown = Reflect.get(configured, kind);
  return typeof value === 'string' ? value : undefined;
}

export function getRestClient(bearerToken?: string) {
  const baseUrl = configuredEndpoint('apiUrl');
  return baseUrl
    ? createClient({
        baseUrl,
        auth: bearerToken,
        credentials: 'include',
        fetch: authenticatedFetch,
        throwOnError: true,
      })
    : undefined;
}

async function authenticatedFetch(
  input: RequestInfo | URL,
  init?: RequestInit,
): Promise<Response> {
  const request = input instanceof Request ? input : new Request(input, init);
  const headers = new Headers(request.headers);
  const native = isNativeSession();
  if (native) headers.set('X-Echo-Native', 'true');
  if (!['GET', 'HEAD', 'OPTIONS'].includes(request.method.toUpperCase())) {
    const csrf = getCsrfToken();
    if (csrf) headers.set('X-Echo-CSRF', csrf);
  }
  const url = new URL(request.url);
  if (native && url.pathname === '/api/v1/access/parental-authorization') {
    const pending = await readPendingBinding();
    if (pending) headers.set('X-Echo-Pending', pending);
  }
  const securedRequest = new Request(request, {
    headers,
    credentials: 'include',
  });
  const response = await globalThis.fetch(securedRequest);
  const responseCsrf = response.headers.get('X-Echo-CSRF');
  if (responseCsrf) setCsrfToken(responseCsrf);
  const sessionCredential = response.headers.get('X-Echo-Native-Session');
  if (native && sessionCredential !== null) {
    if (sessionCredential) await saveSessionCredential(sessionCredential);
    else await clearSessionCredential();
  }
  if (
    native &&
    (url.pathname === '/api/v1/access/ordinary' ||
      url.pathname === '/api/v1/access/parental-authorization')
  ) {
    const pendingBinding = response.headers.get('X-Echo-Pending');
    if (pendingBinding) await savePendingBinding(pendingBinding);
    else await clearPendingBinding();
  }
  if (
    native &&
    response.status === 401 &&
    url.pathname === '/api/v1/access/session'
  ) {
    await clearSessionCredential();
  }
  if (
    native &&
    request.method === 'DELETE' &&
    url.pathname === '/api/v1/access/session' &&
    response.status === 204
  ) {
    await clearSessionCredential();
    await clearPendingBinding();
  }
  return response;
}

export function getApiErrorCode(error: unknown): string | undefined {
  if (!isRecord(error)) return;
  const nested = error.error;
  const payload = isRecord(nested) ? nested : error;
  const code = payload.code;
  return typeof code === 'string' && API_ERROR_CODE.test(code)
    ? code
    : undefined;
}

export function getSignalingEndpoint(): string | undefined {
  return configuredEndpoint('wsUrl');
}
