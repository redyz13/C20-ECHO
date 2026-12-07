import { Platform } from 'react-native';
import * as SecureStore from 'expo-secure-store';

const INSTALLATION_KEY = 'echo.sap-installation.v1';
const ADMISSION_KEY = 'echo.sap-admission-attempt.v1';
const WEB_ADMISSION_KEY = 'echo.sap-admission-attempt.v1';
let admissionKeyPromise: Promise<string> | undefined;

export async function readSapInstallationCredential(): Promise<
  string | undefined
> {
  if (Platform.OS === 'web') return;
  return (await SecureStore.getItemAsync(INSTALLATION_KEY)) ?? undefined;
}

export async function saveSapInstallationCredential(
  value: string,
): Promise<void> {
  if (Platform.OS !== 'web') {
    await SecureStore.setItemAsync(INSTALLATION_KEY, value);
  }
}

export function admissionIdempotencyKey(): Promise<string> {
  if (!admissionKeyPromise) {
    admissionKeyPromise = getOrCreateAdmissionKey().catch((error: unknown) => {
      admissionKeyPromise = undefined;
      throw error;
    });
  }
  return admissionKeyPromise;
}

export async function clearAdmissionIdempotencyKey(): Promise<void> {
  if (Platform.OS !== 'web') {
    await SecureStore.deleteItemAsync(ADMISSION_KEY);
  } else {
    globalThis.localStorage.removeItem(WEB_ADMISSION_KEY);
  }
  admissionKeyPromise = undefined;
}

async function getOrCreateAdmissionKey(): Promise<string> {
  if (Platform.OS !== 'web') {
    const saved = await SecureStore.getItemAsync(ADMISSION_KEY);
    if (saved && isUuid(saved)) return saved;
    const value = globalThis.crypto.randomUUID();
    await SecureStore.setItemAsync(ADMISSION_KEY, value);
    return value;
  }

  const storage = globalThis.localStorage;
  const saved = storage.getItem(WEB_ADMISSION_KEY);
  if (saved && isUuid(saved)) return saved;
  const value = globalThis.crypto.randomUUID();
  storage.setItem(WEB_ADMISSION_KEY, value);
  return value;
}

function isUuid(value: string): boolean {
  return /^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i.test(
    value,
  );
}
