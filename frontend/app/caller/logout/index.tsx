import { router } from 'expo-router';
import { useState } from 'react';
import { View } from 'react-native';
import { Text } from 'react-native-paper';
import { useQueryClient } from '@tanstack/react-query';
import {
  AppPage,
  PageHeading,
  layoutStyles,
} from '../../../components/layouts/AppPage';
import { AppCard } from '../../../components/ui/AppCard';
import { AppButton } from '../../../components/ui/AppButton';
import { StatusBanner } from '../../../components/ui/StatusBanner';
import { getRestClient } from '../../../src/api/client';
import {
  clearPendingBinding,
  clearSessionCredential,
  readSessionCredential,
} from '../../../src/auth/session';
import { logout } from '../../../src/generated/sdk.gen';

export default function CallerLogout() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(false);
  const queryClient = useQueryClient();

  async function endSession() {
    setBusy(true);
    setError(false);
    try {
      const client = getRestClient(await readSessionCredential());
      if (!client) throw new Error('Access API is not configured');
      await logout({ client, throwOnError: true });
      await clearSessionCredential();
      await clearPendingBinding();
      queryClient.clear();
      router.replace('/');
    } catch {
      setError(true);
    } finally {
      setBusy(false);
    }
  }

  return (
    <AppPage narrow>
      <PageHeading title="Uscire dall’account" />
      <AppCard>
        <Text variant="bodyMedium" style={layoutStyles.muted}>
          La sessione verrà revocata e le informazioni di accesso rimosse da
          questo dispositivo.
        </Text>
        {error ? (
          <StatusBanner
            title="Uscita non completata"
            message="Non è stato possibile revocare la sessione. Riprova."
            tone="error"
          />
        ) : null}
        <View style={layoutStyles.actions}>
          <AppButton disabled={busy} onPress={() => void endSession()}>
            {busy ? 'Uscita in corso…' : 'Esci'}
          </AppButton>
          <AppButton
            kind="secondary"
            disabled={busy}
            onPress={() => router.back()}
          >
            Annulla
          </AppButton>
        </View>
      </AppCard>
    </AppPage>
  );
}
