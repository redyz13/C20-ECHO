import { router } from 'expo-router';
import { useState } from 'react';
import { Dialog, Portal, Text } from 'react-native-paper';
import { getApiErrorCode, getRestClient } from '../../src/api/client';
import {
  clearSessionCredential,
  readSessionCredential,
} from '../../src/auth/session';
import { deleteMyProfile } from '../../src/generated/sdk.gen';
import { AppButton } from '../ui/AppButton';

export function DeleteAccountButton({
  disabled = false,
}: {
  disabled?: boolean;
}) {
  const [visible, setVisible] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();

  async function remove() {
    setBusy(true);
    setError(undefined);
    try {
      const client = getRestClient(await readSessionCredential());
      if (!client) throw new Error('API unavailable');
      await deleteMyProfile({ client, throwOnError: true });
    } catch (failure) {
      setError(
        getApiErrorCode(failure) === 'ACCESS_DENIED'
          ? 'Cancellazione non autorizzata.'
          : 'Cancellazione non riuscita. Riprova.',
      );
      setBusy(false);
      return;
    }
    await clearSessionCredential().catch(() => undefined);
    setVisible(false);
    router.replace('/access/');
  }

  return (
    <>
      <AppButton
        kind="destructive"
        size="compact"
        disabled={disabled || busy}
        onPress={() => setVisible(true)}
      >
        Elimina account
      </AppButton>
      <Portal>
        <Dialog
          visible={visible}
          dismissable={!busy}
          onDismiss={() => setVisible(false)}
        >
          <Dialog.Title>Eliminare l’account?</Dialog.Title>
          <Dialog.Content>
            <Text>
              L’accesso verrà revocato e i dati dell’account saranno cancellati
              o anonimizzati.
            </Text>
            {error ? <Text accessibilityRole="alert">{error}</Text> : null}
          </Dialog.Content>
          <Dialog.Actions>
            <AppButton
              kind="text"
              disabled={busy}
              onPress={() => setVisible(false)}
            >
              Annulla
            </AppButton>
            <AppButton
              kind="critical"
              disabled={busy}
              onPress={() => void remove()}
            >
              Conferma eliminazione
            </AppButton>
          </Dialog.Actions>
        </Dialog>
      </Portal>
    </>
  );
}
