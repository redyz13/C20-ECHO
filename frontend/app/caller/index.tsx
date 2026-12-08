import { Link } from 'expo-router';
import { useEffect, useState } from 'react';
import { ScrollView, StyleSheet } from 'react-native';
import { Text } from 'react-native-paper';
import { AppButton } from '../../components/ui/AppButton';
import { StatusBanner } from '../../components/ui/StatusBanner';
import { getRestClient } from '../../src/api/client';
import { getAccessSession } from '../../src/generated/sdk.gen';
import type { AccessSession } from '../../src/generated/types.gen';
import { colors, foundations } from '../../src/design/theme';

export default function CallerDashboard() {
  const [session, setSession] = useState<AccessSession>();
  const [error, setError] = useState<string>();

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
        if (active && data.role === 'CALLER') setSession(data);
        else if (active)
          setError('La sessione non corrisponde al ruolo Caller.');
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
        Area Caller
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
        Accedi al profilo e alle funzioni disponibili per il tuo account.
      </Text>
      <Link href="/caller/profile/" asChild>
        <AppButton>Profilo personale</AppButton>
      </Link>
      <Link href="/caller/request/" asChild>
        <AppButton kind="secondary">Richiedi ascolto</AppButton>
      </Link>
      <Link href="/caller/session/" asChild>
        <AppButton kind="secondary">Sessione</AppButton>
      </Link>
      <Link href="/caller/logout/" asChild>
        <AppButton kind="secondary">Esci</AppButton>
      </Link>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  content: { gap: foundations.space.m, padding: foundations.space.l },
  title: { color: colors.text },
});
