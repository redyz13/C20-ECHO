import Constants from 'expo-constants';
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
    ? createClient({ baseUrl, auth: bearerToken, throwOnError: true })
    : undefined;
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
