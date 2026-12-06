import * as SecureStore from 'expo-secure-store';
import { Platform } from 'react-native';
import {
  clearPendingBinding,
  clearSessionCredential,
  readSessionCredential,
  savePendingBinding,
  saveSessionCredential,
} from '../../src/auth/session';

jest.mock('expo-secure-store', () => ({
  getItemAsync: jest.fn(),
  setItemAsync: jest.fn(),
  deleteItemAsync: jest.fn(),
}));

describe('ordinary access native session storage', () => {
  beforeEach(() => {
    jest.clearAllMocks();
    jest.replaceProperty(Platform, 'OS', 'ios');
  });

  afterEach(() => {
    jest.restoreAllMocks();
  });

  it('TC_1.1 - RF_GA_4 provider denial leaves no native session credential', async () => {
    await clearSessionCredential();
    expect(SecureStore.deleteItemAsync).toHaveBeenCalledWith(
      'echo.ordinary-session.v1',
    );
  });

  it('TC_2.4 - RF_GA_3 parental pending binding is stored only in SecureStore', async () => {
    await savePendingBinding('pending-binding');
    expect(SecureStore.setItemAsync).toHaveBeenCalledWith(
      'echo.parental-continuation.v1',
      'pending-binding',
    );
  });

  it('IV_5_68cc54d991934d2a - RF_GA_5 logout clears session and pending credentials', async () => {
    await clearSessionCredential();
    await clearPendingBinding();
    expect(SecureStore.deleteItemAsync).toHaveBeenCalledWith(
      'echo.ordinary-session.v1',
    );
    expect(SecureStore.deleteItemAsync).toHaveBeenCalledWith(
      'echo.parental-continuation.v1',
    );
  });

  it('TC_2.9 - RF_GA_4 existing minor access reads the opaque native credential', async () => {
    jest.mocked(SecureStore.getItemAsync).mockResolvedValue('opaque-session');
    await expect(readSessionCredential()).resolves.toBe('opaque-session');
  });

  it('TC_1.3 - RF_GA_1 first adult access saves an opaque native credential', async () => {
    await saveSessionCredential('opaque-session');
    expect(SecureStore.setItemAsync).toHaveBeenCalledWith(
      'echo.ordinary-session.v1',
      'opaque-session',
    );
  });
});
