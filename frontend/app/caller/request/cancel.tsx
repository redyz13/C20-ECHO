import { router, useLocalSearchParams } from 'expo-router';
import { useState } from 'react';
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
import { readSessionCredential } from '../../../src/auth/session';
import { cancelListeningRequest } from '../../../src/generated/sdk.gen';

export default function CancelCallerRequest() {
  const { requestId } = useLocalSearchParams<{ requestId?: string }>();
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string>();
  const [done, setDone] = useState(false);

  async function cancel() {
    if (!requestId) {
      setMessage('La richiesta da annullare non è disponibile.');
      return;
    }
    setBusy(true);
    setMessage(undefined);
    try {
      const client = getRestClient(await readSessionCredential());
      if (!client) throw new Error('API_NOT_CONFIGURED');
      await cancelListeningRequest({
        client,
        path: { requestId },
        throwOnError: true,
      });
      setDone(true);
    } catch {
      setMessage(
        'Non è stato possibile annullare la richiesta. Potrebbe essere già stata assegnata.',
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <AppPage narrow>
      <PageHeading title="Annullamento richiesta" />
      <AppCard>
        {message ? (
          <StatusBanner
            title="Richiesta non annullata"
            message={message}
            tone="error"
          />
        ) : null}
        {done ? (
          <>
            <StatusBanner
              title="Richiesta annullata"
              message="Puoi tornare alla schermata delle richieste."
              tone="success"
            />
            <AppButton onPress={() => router.replace('/caller/request/')}>
              Torna alle richieste
            </AppButton>
          </>
        ) : (
          <>
            <Text>Vuoi annullare la richiesta di ascolto in attesa?</Text>
            <View style={layoutStyles.actions}>
              <AppButton
                kind="critical"
                disabled={busy}
                onPress={() => void cancel()}
              >
                {busy ? 'Annullamento in corso' : 'Conferma annullamento'}
              </AppButton>
              <AppButton
                kind="secondary"
                disabled={busy}
                onPress={() => router.back()}
              >
                Continua ad attendere
              </AppButton>
            </View>
          </>
        )}
      </AppCard>
    </AppPage>
  );
}
