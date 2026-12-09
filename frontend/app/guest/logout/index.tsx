import { useState } from 'react';
import { router } from 'expo-router';
import { View } from 'react-native';
import { Text } from 'react-native-paper';
import {
  AppPage,
  PageHeading,
  layoutStyles,
} from '../../../components/layouts/AppPage';
import { AppCard } from '../../../components/ui/AppCard';
import { AppButton } from '../../../components/ui/AppButton';
import { StatusBanner } from '../../../components/ui/StatusBanner';
import { getRestClient } from '../../../src/api/client';
import { logout } from '../../../src/generated/sdk.gen';

export default function GuestLogout() {
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);

  async function endGuestSession() {
    const client = getRestClient();
    if (!client) {
      setFailed(true);
      return;
    }
    setBusy(true);
    setFailed(false);
    try {
      await logout({ client, throwOnError: true });
      router.replace('/access/');
    } catch {
      setFailed(true);
    } finally {
      setBusy(false);
    }
  }

  return (
    <AppPage narrow>
      <PageHeading title="Uscita ospite" />
      <AppCard>
        <Text variant="bodyLarge" style={layoutStyles.muted}>
          La sessione ospite termina. I limiti di accesso restano associati a
          questo browser o all’installazione dell’app.
        </Text>
        {failed ? (
          <StatusBanner
            title="Uscita non completata"
            message="Non è stato possibile revocare la sessione. Riprova."
            tone="error"
          />
        ) : null}
        <View style={layoutStyles.actions}>
          <AppButton disabled={busy} onPress={() => void endGuestSession()}>
            Esci dalla sessione ospite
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
