import { router } from 'expo-router';
import { useState } from 'react';
import { StyleSheet, View } from 'react-native';
import { Text } from 'react-native-paper';
import { useQueryClient } from '@tanstack/react-query';
import { AppButton } from '../../../components/ui/AppButton';
import { StatusBanner } from '../../../components/ui/StatusBanner';
import { getRestClient } from '../../../src/api/client';
import {
  clearPendingBinding,
  clearSessionCredential,
  readSessionCredential,
} from '../../../src/auth/session';
import { logout } from '../../../src/generated/sdk.gen';
import { colors, foundations } from '../../../src/design/theme';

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
    <View style={styles.content}>
      <Text
        accessibilityRole="header"
        variant="headlineSmall"
        style={styles.title}
      >
        Uscire dall’account
      </Text>
      <Text variant="bodyMedium" style={styles.copy}>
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
      <AppButton disabled={busy} onPress={() => void endSession()}>
        {busy ? 'Uscita in corso…' : 'Esci'}
      </AppButton>
    </View>
  );
}

const styles = StyleSheet.create({
  content: {
    flex: 1,
    justifyContent: 'center',
    padding: foundations.space.l,
    gap: foundations.space.m,
  },
  title: { color: colors.text },
  copy: { color: colors.text },
});
