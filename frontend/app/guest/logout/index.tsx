import { useState } from 'react';
import { router } from 'expo-router';
import { StyleSheet, View } from 'react-native';
import { Text } from 'react-native-paper';
import { AppButton } from '../../../components/ui/AppButton';
import { StatusBanner } from '../../../components/ui/StatusBanner';
import { getRestClient } from '../../../src/api/client';
import { logout } from '../../../src/generated/sdk.gen';
import { colors, foundations } from '../../../src/design/theme';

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
    <View style={styles.content}>
      <Text
        accessibilityRole="header"
        variant="headlineSmall"
        style={styles.copy}
      >
        Uscita ospite
      </Text>
      <Text variant="bodyLarge" style={styles.copy}>
        Uscire revoca questa sessione ospite; la credenziale persistente
        dell’installazione viene conservata.
      </Text>
      {failed ? (
        <StatusBanner
          title="Uscita non completata"
          message="Non è stato possibile revocare la sessione. Riprova."
          tone="error"
        />
      ) : null}
      <AppButton disabled={busy} onPress={() => void endGuestSession()}>
        Esci dalla sessione ospite
      </AppButton>
    </View>
  );
}

const styles = StyleSheet.create({
  content: {
    flex: 1,
    gap: foundations.space.m,
    padding: foundations.space.l,
  },
  copy: { color: colors.text },
});
