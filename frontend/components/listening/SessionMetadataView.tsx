import { useEffect, useState } from 'react';
import { ScrollView, StyleSheet } from 'react-native';
import { Text } from 'react-native-paper';
import { AppButton } from '../ui/AppButton';
import { EmptyState } from '../ui/EmptyState';
import { ErrorState } from '../ui/ErrorState';
import { LoadingState } from '../ui/LoadingState';
import { StatusBanner } from '../ui/StatusBanner';
import { getRestClient } from '../../src/api/client';
import { readSessionCredential } from '../../src/auth/session';
import { getSession, terminateSession } from '../../src/generated/sdk.gen';
import type { SessionView } from '../../src/generated/types.gen';
import { colors, foundations } from '../../src/design/theme';

type SessionRole = 'caller' | 'guest' | 'helper';

export function SessionMetadataView({
  sessionId,
  role,
}: {
  sessionId?: string;
  role: SessionRole;
}) {
  const [session, setSession] = useState<SessionView>();
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  const [terminated, setTerminated] = useState(false);

  useEffect(() => {
    let active = true;
    async function load() {
      if (!sessionId) {
        if (active) setLoading(false);
        return;
      }
      try {
        const client = getRestClient(await readSessionCredential());
        if (!client) throw new Error('API_NOT_CONFIGURED');
        const result = await getSession({
          client,
          path: { sessionId },
          throwOnError: true,
        });
        if (active) setSession(result.data);
      } catch {
        if (active) setError('I metadati della sessione non sono disponibili.');
      } finally {
        if (active) setLoading(false);
      }
    }
    void load();
    return () => {
      active = false;
    };
  }, [sessionId]);

  async function endSession() {
    if (!session) return;
    setBusy(true);
    setError(undefined);
    try {
      const client = getRestClient(await readSessionCredential());
      if (!client) throw new Error('API_NOT_CONFIGURED');
      await terminateSession({
        client,
        path: { sessionId: session.sessionId },
        throwOnError: true,
      });
      setTerminated(true);
    } catch {
      setError(
        'La sessione non può essere chiusa ora. Potrebbe esserci un intervento attivo.',
      );
    } finally {
      setBusy(false);
    }
  }

  if (loading)
    return <LoadingState label="Recupero dei metadati di sessione" />;
  if (!sessionId) {
    return (
      <EmptyState
        title="Nessuna sessione assegnata"
        message="Le informazioni della sessione saranno mostrate dopo l’assegnazione."
      />
    );
  }
  if (error && !session) {
    return <ErrorState title="Sessione non disponibile" message={error} />;
  }
  if (!session) return null;

  return (
    <ScrollView contentContainerStyle={styles.content}>
      <Text
        accessibilityRole="header"
        variant="headlineSmall"
        style={styles.title}
      >
        Sessione di ascolto
      </Text>
      {error ? (
        <StatusBanner
          title="Sessione non chiusa"
          message={error}
          tone="error"
        />
      ) : null}
      {terminated ? (
        <StatusBanner
          title="Sessione terminata"
          message={
            role === 'guest'
              ? 'La sessione è terminata.'
              : 'La sessione è terminata. Il feedback obbligatorio sarà disponibile nel flusso integrato.'
          }
          tone="information"
        />
      ) : null}
      <Text>Nickname dell’altra persona: {session.peerNickname}</Text>
      <Text>
        Canale richiesto: {session.channel === 'CHAT' ? 'chat' : 'audio'}
      </Text>
      {role === 'helper' && session.callerIsMinor !== undefined ? (
        <Text>Caller minorenne: {session.callerIsMinor ? 'sì' : 'no'}</Text>
      ) : null}
      {role === 'caller' && session.feedbackRequired ? (
        <StatusBanner
          title="Feedback richiesto"
          message="Il feedback è necessario per completare questa sessione."
          tone="information"
        />
      ) : null}
      <StatusBanner
        title="Metadati pronti"
        message="Questa schermata conferma l’assegnazione e il nickname. La comunicazione audio o chat non è attiva in questa vista."
      />
      {!terminated && session.status === 'ACTIVE' ? (
        <AppButton
          kind="critical"
          disabled={busy}
          onPress={() => void endSession()}
        >
          {busy ? 'Chiusura in corso' : 'Termina sessione'}
        </AppButton>
      ) : null}
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  content: { gap: foundations.space.m, padding: foundations.space.l },
  title: { color: colors.text },
});
