import Constants from 'expo-constants';
import { createClient } from '../generated/client';

export { getHealth } from '../generated/sdk.gen';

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

export function getRestClient() {
  const baseUrl = configuredEndpoint('apiUrl');
  return baseUrl ? createClient({ baseUrl }) : undefined;
}

export function getSignalingEndpoint(): string | undefined {
  return configuredEndpoint('wsUrl');
}
