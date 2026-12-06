import { Platform } from 'react-native';
import * as SecureStore from 'expo-secure-store';

const SESSION_KEY = 'echo.ordinary-session.v1';
const PENDING_KEY = 'echo.parental-continuation.v1';
let csrfToken: string | undefined;

export function isNativeSession(): boolean {
  return Platform.OS !== 'web';
}

export async function readSessionCredential(): Promise<string | undefined> {
  if (!isNativeSession()) return;
  return (await SecureStore.getItemAsync(SESSION_KEY)) ?? undefined;
}

export async function saveSessionCredential(value: string): Promise<void> {
  if (isNativeSession()) await SecureStore.setItemAsync(SESSION_KEY, value);
}

export async function clearSessionCredential(): Promise<void> {
  if (isNativeSession()) await SecureStore.deleteItemAsync(SESSION_KEY);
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
