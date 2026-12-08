import { router, useLocalSearchParams } from 'expo-router';
import { useState } from 'react';
import { ScrollView, StyleSheet } from 'react-native';
import { Text } from 'react-native-paper';
import { AppButton } from '../../../components/ui/AppButton';
import { StatusBanner } from '../../../components/ui/StatusBanner';
import { getRestClient } from '../../../src/api/client';
import { readSessionCredential } from '../../../src/auth/session';
import { cancelListeningRequest } from '../../../src/generated/sdk.gen';
import { colors, foundations } from '../../../src/design/theme';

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
    <ScrollView contentContainerStyle={styles.content}>
      <Text
        accessibilityRole="header"
        variant="headlineSmall"
        style={styles.title}
      >
        Annullamento richiesta
      </Text>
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
            message="La richiesta è stata annullata."
            tone="success"
          />
          <AppButton onPress={() => router.replace('/caller/request/')}>
            Torna alle richieste
          </AppButton>
        </>
      ) : (
        <>
          <Text>Vuoi annullare la richiesta di ascolto in attesa?</Text>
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
        </>
      )}
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  content: { gap: foundations.space.m, padding: foundations.space.l },
  title: { color: colors.text },
});
