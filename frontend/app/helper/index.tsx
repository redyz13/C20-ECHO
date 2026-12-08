import { Link, router } from 'expo-router';
import { useEffect, useState } from 'react';
import { ScrollView, StyleSheet } from 'react-native';
import { Text } from 'react-native-paper';
import { AppButton } from '../../components/ui/AppButton';
import { StatusBanner } from '../../components/ui/StatusBanner';
import { getRestClient } from '../../src/api/client';
import { getAccessSession, logout } from '../../src/generated/sdk.gen';
import type { AccessSession } from '../../src/generated/types.gen';
import { colors, foundations } from '../../src/design/theme';

export default function HelperDashboard() {
  const [session, setSession] = useState<AccessSession>();
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);

  async function endSession() {
    const client = getRestClient();
    if (!client) return;
    setBusy(true);
    try {
      await logout({ client, throwOnError: true });
      router.replace('/');
    } catch {
      setError('Non è stato possibile chiudere la sessione. Riprova.');
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    let active = true;
    const client = getRestClient();
    if (!client) {
      void Promise.resolve().then(() => {
        if (active) setError('Il servizio di accesso non è configurato.');
      });
      return () => {
        active = false;
      };
    }
    void getAccessSession({ client, throwOnError: true })
      .then(({ data }) => {
        if (active && data.role === 'HELPER') setSession(data);
        else if (active)
          setError('La sessione non corrisponde al ruolo Helper.');
      })
      .catch(() => {
        if (active) setError('Sessione non disponibile. Accedi di nuovo.');
      });
    return () => {
      active = false;
    };
  }, []);

  return (
    <ScrollView contentContainerStyle={styles.content}>
      <Text
        accessibilityRole="header"
        variant="headlineSmall"
        style={styles.title}
      >
        Area Helper
      </Text>
      {error ? (
        <StatusBanner
          title="Sessione non disponibile"
          message={error}
          tone="error"
        />
      ) : null}
      {session ? (
        <Text>
          Sessione verificata, valida fino al{' '}
          {new Date(session.expiresAt).toLocaleString('it-IT')}.
        </Text>
      ) : null}
      <Text>
        Gestisci il profilo e gli intervalli di disponibilità verificati.
      </Text>
      <Link href="/helper/profile/" asChild>
        <AppButton>Profilo Helper</AppButton>
      </Link>
      <Link href="/helper/availability/" asChild>
        <AppButton kind="secondary">Disponibilità</AppButton>
      </Link>
      <Link href="/helper/session/" asChild>
        <AppButton kind="secondary">Sessione attiva</AppButton>
      </Link>
      <AppButton
        kind="secondary"
        disabled={busy}
        onPress={() => void endSession()}
      >
        Esci
      </AppButton>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  content: { gap: foundations.space.m, padding: foundations.space.l },
  title: { color: colors.text },
});
