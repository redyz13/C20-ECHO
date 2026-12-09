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

export default function SupervisorDashboard() {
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
        if (active && data.role === 'SUPERVISOR') setSession(data);
        else if (active)
          setError('La sessione non corrisponde al ruolo Supervisor.');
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
        Area Supervisor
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
      <Text>Gestisci le qualifiche Helper nell’affiliazione autorizzata.</Text>
      <Link href="/supervisor/profile/" asChild>
        <AppButton>Profilo Supervisor</AppButton>
      </Link>
      <Link href="/supervisor/helper-management/" asChild>
        <AppButton kind="secondary">Gestione Helper</AppButton>
      </Link>
      <Link href="/supervisor/reporting/escalation" asChild>
        <AppButton kind="secondary">Safe Escalation</AppButton>
      </Link>
      <Link href="/supervisor/reporting/reviewed" asChild>
        <AppButton kind="secondary">Report di fallback</AppButton>
      </Link>
      <Link href="/supervisor/reporting/" asChild>
        <AppButton kind="secondary">Segnalazioni</AppButton>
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
