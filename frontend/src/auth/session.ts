import { Platform } from 'react-native';
import * as SecureStore from 'expo-secure-store';

const SESSION_KEY = 'echo.ordinary-session.v1';
const SAP_SESSION_KEY = 'echo.sap-session.v1';
const ACTIVE_SESSION_KEY = 'echo.active-session.v1';
const PENDING_KEY = 'echo.parental-continuation.v1';
let csrfToken: string | undefined;

export function isNativeSession(): boolean {
  return Platform.OS !== 'web';
}

export async function readSessionCredential(): Promise<string | undefined> {
  if (!isNativeSession()) return;
  const active = await SecureStore.getItemAsync(ACTIVE_SESSION_KEY);
  if (active === 'NONE') return;
  const key = active === 'SAP_GUEST' ? SAP_SESSION_KEY : SESSION_KEY;
  return (await SecureStore.getItemAsync(key)) ?? undefined;
}

export async function saveSessionCredential(value: string): Promise<void> {
  if (isNativeSession()) {
    await SecureStore.deleteItemAsync(SAP_SESSION_KEY);
    await SecureStore.setItemAsync(SESSION_KEY, value);
    await SecureStore.setItemAsync(ACTIVE_SESSION_KEY, 'ORDINARY');
  }
}

export async function saveSapSessionCredential(value: string): Promise<void> {
  if (isNativeSession()) {
    await SecureStore.deleteItemAsync(SESSION_KEY);
    await SecureStore.setItemAsync(SAP_SESSION_KEY, value);
    await SecureStore.setItemAsync(ACTIVE_SESSION_KEY, 'SAP_GUEST');
  }
}

export async function clearSessionCredential(): Promise<void> {
  if (isNativeSession()) {
    const active = await SecureStore.getItemAsync(ACTIVE_SESSION_KEY);
    const key = active === 'SAP_GUEST' ? SAP_SESSION_KEY : SESSION_KEY;
    await SecureStore.deleteItemAsync(key);
    await SecureStore.setItemAsync(ACTIVE_SESSION_KEY, 'NONE');
  }
  csrfToken = undefined;
}

export async function readPendingBinding(): Promise<string | undefined> {
  if (!isNativeSession()) return;
  return (await SecureStore.getItemAsync(PENDING_KEY)) ?? undefined;
}

export async function savePendingBinding(value: string): Promise<void> {
  if (isNativeSession()) await SecureStore.setItemAsync(PENDING_KEY, value);
}

export async function clearPendingBinding(): Promise<void> {
  if (isNativeSession()) await SecureStore.deleteItemAsync(PENDING_KEY);
}

export function getCsrfToken(): string | undefined {
  return csrfToken;
}

export function setCsrfToken(value: string | undefined): void {
  csrfToken = value;
}
