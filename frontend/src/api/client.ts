import Constants from 'expo-constants';
import {
  clearPendingBinding,
  clearSessionCredential,
  getCsrfToken,
  isNativeSession,
  readPendingBinding,
  readSessionCredential,
  savePendingBinding,
  saveSapSessionCredential,
  saveSessionCredential,
  setCsrfToken,
} from '../auth/session';
import {
  readSapInstallationCredential,
  saveSapInstallationCredential,
} from '../auth/sapInstallation';
import { createClient } from '../generated/client';
import { prepareSapInstallation } from '../generated/sdk.gen';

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
  const url = new URL(request.url);
  const admission = url.pathname === '/api/v1/sap/admissions';
  const preparation = url.pathname === '/api/v1/sap/installations';
  if (admission) {
    // The installation must already be durably held when the admission is sent.
    // This call uses the same transport, but the preparation path does not recurse.
    const client = getRestClient();
    if (!client) throw new Error('SAP transport is not configured');
    await prepareSapInstallation({ client, throwOnError: true });
    headers.set('X-Echo-SAP-Bound', 'true');
  }
  if (native) {
    headers.set('X-Echo-Native', 'true');
    if (
      !admission &&
      !preparation &&
      url.pathname !== '/api/v1/access/ordinary' &&
      url.pathname !== '/api/v1/access/parental-authorization'
    ) {
      const sessionCredential = await readSessionCredential();
      if (sessionCredential) {
        headers.set('Authorization', 'Bearer ' + sessionCredential);
      }
    }
    if (admission || preparation) {
      const installationCredential = await readSapInstallationCredential();
      if (installationCredential) {
        headers.set('X-Echo-SAP-Installation', installationCredential);
      } else if (admission) {
        throw new Error('SAP installation credential was not persisted');
      }
    }
  }
  if (!['GET', 'HEAD', 'OPTIONS'].includes(request.method.toUpperCase())) {
    const csrf = getCsrfToken();
    if (csrf) headers.set('X-Echo-CSRF', csrf);
  }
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
    if (sessionCredential && url.pathname === '/api/v1/sap/admissions') {
      await saveSapSessionCredential(sessionCredential);
    } else if (sessionCredential) {
      await saveSessionCredential(sessionCredential);
    } else {
      await clearSessionCredential();
    }
  }
  const sapInstallationCredential = response.headers.get(
    'X-Echo-Native-Installation',
  );
  if (native && sapInstallationCredential && response.ok) {
    await saveSapInstallationCredential(sapInstallationCredential);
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
