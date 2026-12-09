import { router, useNavigation } from 'expo-router';
import { useEffect, useRef, useState } from 'react';
import { ScrollView, StyleSheet, View } from 'react-native';
import {
  Dialog,
  Portal,
  RadioButton,
  Text,
  TextInput,
} from 'react-native-paper';
import { AppButton } from '../ui/AppButton';
import { SessionLayout } from '../layouts/SessionLayout';
import { HelperEscalation } from '../escalation/HelperEscalation';
import { EmptyState } from '../ui/EmptyState';
import { ErrorState } from '../ui/ErrorState';
import { LoadingState } from '../ui/LoadingState';
import { StatusBanner } from '../ui/StatusBanner';
import { getApiErrorCode, getRestClient } from '../../src/api/client';
import { readSessionCredential } from '../../src/auth/session';
import {
  activateEscalation,
  getSession,
  reportSapAbuse,
  submitSessionFeedback,
  terminateSession,
} from '../../src/generated/sdk.gen';
import type {
  FeedbackSubmission,
  SessionView,
} from '../../src/generated/types.gen';
import {
  ListeningPeer,
  type ChatMessage,
  type PeerStatus,
} from '../../src/rtc/listeningPeer';
import { colors, foundations } from '../../src/design/theme';

type SessionRole = 'caller' | 'guest' | 'helper';

const connectionLabel: Record<PeerStatus, string> = {
  waiting: 'In attesa dell’altra persona',
  negotiating: 'Connessione in corso',
  connected: 'Connessione attiva',
  reconnecting: 'Connessione interrotta. Riconnessione in corso…',
  ended: 'Connessione chiusa',
};

async function sessionClient() {
  const client = getRestClient(await readSessionCredential());
  if (!client) throw new Error('API_NOT_CONFIGURED');
  return client;
}

export function SessionMetadataView({
  sessionId,
  role,
}: {
  sessionId?: string;
  role: SessionRole;
}) {
  const [session, setSession] = useState<SessionView>();
  const [loading, setLoading] = useState(Boolean(sessionId));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  const [mediaError, setMediaError] = useState<string>();
  const [confirm, setConfirm] = useState(false);
  const [started, setStarted] = useState(false);
  const [audioBlocked, setAudioBlocked] = useState(false);
  const [status, setStatus] = useState<PeerStatus>('waiting');
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [draft, setDraft] = useState('');
  const [sendError, setSendError] = useState(false);
  const [rating, setRating] = useState<number>();
  const [issue, setIssue] = useState<FeedbackSubmission['issue']>('NONE');
  const [submitted, setSubmitted] = useState(false);
  const [reported, setReported] = useState(false);
  const peer = useRef<ListeningPeer | null>(null);
  const navigation = useNavigation();
  const feedbackPending = Boolean(session?.feedbackRequired && !submitted);
  const activeId = session?.status === 'ACTIVE' ? session.sessionId : undefined;
  const channel = session?.channel;

  useEffect(() => {
    if (!sessionId) return;
    let cancelled = false;
    let retry: ReturnType<typeof setTimeout>;
    async function refresh(id: string) {
      try {
        const { data } = await getSession({
          client: await sessionClient(),
          path: { sessionId: id },
          throwOnError: true,
        });
        if (cancelled) return;
        setSession(data);
        if (data.status === 'ACTIVE')
          retry = setTimeout(() => void refresh(id), 1250);
      } catch {
        if (cancelled) return;
        setError('Impossibile aggiornare la sessione.');
        retry = setTimeout(() => void refresh(id), 2500);
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    void refresh(sessionId);
    return () => {
      cancelled = true;
      clearTimeout(retry);
    };
  }, [sessionId]);

  useEffect(() => {
    if (!activeId || !channel || (channel === 'AUDIO' && !started)) return;
    const client = new ListeningPeer(
      activeId,
      channel,
      role !== 'helper',
      setStatus,
      setMessages,
      setAudioBlocked,
    );
    peer.current = client;
    void client.start().catch(() => {
      if (peer.current !== client) return;
      setMediaError(
        channel === 'AUDIO'
          ? 'Consenti l’accesso al microfono e riprova.'
          : 'Connessione alla chat non disponibile.',
      );
      setStarted(false);
    });
    return () => {
      peer.current = null;
      client.dispose();
      setDraft('');
    };
  }, [activeId, channel, role, started]);

  useEffect(() => {
    if (!feedbackPending) return;
    return navigation.addListener('beforeRemove', (event) => {
      event.preventDefault();
      setError('Invia il feedback per completare la sessione.');
    });
  }, [feedbackPending, navigation]);

  async function escalate() {
    if (!activeId) return;
    setBusy(true);
    setError(undefined);
    try {
      await activateEscalation({
        client: await sessionClient(),
        path: { sessionId: activeId },
        throwOnError: true,
      });
    } catch {
      setError('Safe Escalation non avviata. Riprova.');
    } finally {
      setBusy(false);
    }
  }

  async function endSession() {
    if (!session) return;
    setConfirm(false);
    setBusy(true);
    setError(undefined);
    try {
      const client = await sessionClient();
      const path = { sessionId: session.sessionId };
      await terminateSession({ client, path });
      const { data } = await getSession({ client, path, throwOnError: true });
      setSession(data);
    } catch (failure) {
      setError(
        getApiErrorCode(failure) === 'STATE_CONFLICT'
          ? 'La sessione non può essere chiusa in questo momento.'
          : 'Chiusura non riuscita. Riprova.',
      );
    } finally {
      setBusy(false);
    }
  }

  async function sendFeedback() {
    if (!session || !rating) {
      setError('Seleziona un voto da 1 a 5.');
      return;
    }
    setBusy(true);
    setError(undefined);
    try {
      await submitSessionFeedback({
        client: await sessionClient(),
        path: { sessionId: session.sessionId },
        body: { rating, issue },
      });
      setSubmitted(true);
    } catch {
      setError('Il feedback non è stato registrato. Riprova.');
    } finally {
      setBusy(false);
    }
  }

  async function reportMisuse() {
    if (!session) return;
    setBusy(true);
    setError(undefined);
    try {
      await reportSapAbuse({
        client: await sessionClient(),
        body: { sessionId: session.sessionId, category: 'SUSPECTED_MISUSE' },
      });
      setReported(true);
    } catch {
      setError('Invio della segnalazione non riuscito. Riprova.');
    } finally {
      setBusy(false);
    }
  }

  if (loading) return <LoadingState label="Caricamento sessione" />;
  if (!sessionId)
    return (
      <EmptyState
        title="Nessuna sessione assegnata"
        message="La sessione si apre dopo l’assegnazione."
      />
    );
  if (!session)
    return (
      <ErrorState
        title="Sessione non disponibile"
        message={error ?? 'Riprova tra poco.'}
      />
    );

  return (
    <SessionLayout
      actionRegion={
        activeId && role === 'helper' ? (
          <View style={styles.actions}>
            <AppButton
              kind="critical"
              disabled={busy || session.closureAllowed === false}
              onPress={() => void escalate()}
            >
              Safe Escalation
            </AppButton>
          </View>
        ) : undefined
      }
    >
      <View style={styles.content}>
        <View style={styles.heading}>
          <View style={styles.identity}>
            <Text accessibilityRole="header" variant="headlineSmall">
              {session.peerNickname}
            </Text>
            <Text>
              {session.channel === 'CHAT'
                ? 'Chat di ascolto'
                : 'Chiamata di ascolto'}
            </Text>
            {role === 'helper' && session.callerIsMinor ? (
              <Text>Caller minorenne</Text>
            ) : null}
          </View>
          {activeId ? (
            <AppButton
              kind="secondary"
              disabled={busy || session.closureAllowed === false}
              onPress={() => setConfirm(true)}
            >
              Termina sessione
            </AppButton>
          ) : null}
        </View>
        {error ? (
          <StatusBanner title="Sessione" message={error} tone="error" />
        ) : null}
        {activeId ? (
          <>
            {session.closureAllowed === false ? (
              <Text>Chiusura della sessione sospesa.</Text>
            ) : null}
            {session.escalationStatus ? (
              <HelperEscalation
                key={session.escalationStatus.escalationId}
                escalation={session.escalationStatus}
              />
            ) : null}
            <Text accessibilityLiveRegion="polite">
              {channel === 'AUDIO' && !started
                ? 'Il microfono è spento'
                : connectionLabel[status]}
            </Text>
            {mediaError ? (
              <Text accessibilityRole="alert">{mediaError}</Text>
            ) : null}
            {channel === 'AUDIO' && !started ? (
              <AppButton
                onPress={() => {
                  setMediaError(undefined);
                  setStarted(true);
                }}
              >
                Attiva microfono
              </AppButton>
            ) : null}
            {audioBlocked ? (
              <AppButton
                onPress={() =>
                  void peer.current
                    ?.playAudio()
                    .catch(() => setAudioBlocked(true))
                }
              >
                Ascolta l’audio
              </AppButton>
            ) : null}
            {channel === 'CHAT' ? (
              <>
                <ScrollView
                  style={styles.chat}
                  nestedScrollEnabled
                  keyboardShouldPersistTaps="handled"
                >
                  {messages.map((message) => (
                    <View
                      key={message.id}
                      style={[
                        styles.message,
                        message.own ? styles.own : undefined,
                      ]}
                    >
                      <Text variant="labelMedium">
                        {message.own ? 'Tu' : session.peerNickname}
                      </Text>
                      <Text selectable>{message.text}</Text>
                    </View>
                  ))}
                </ScrollView>
                <View style={styles.composer}>
                  <TextInput
                    accessibilityLabel="Messaggio"
                    label="Messaggio"
                    mode="outlined"
                    value={draft}
                    onChangeText={setDraft}
                    maxLength={2000}
                    style={styles.input}
                  />
                  <AppButton
                    disabled={!draft.trim() || status !== 'connected'}
                    onPress={() => {
                      const sent = peer.current?.send(draft);
                      setSendError(!sent);
                      if (sent) setDraft('');
                    }}
                  >
                    Invia
                  </AppButton>
                </View>
                {sendError ? (
                  <Text accessibilityRole="alert">
                    Messaggio non inviato. Riprova.
                  </Text>
                ) : null}
              </>
            ) : null}
          </>
        ) : (
          <>
            <Text accessibilityLiveRegion="polite" variant="titleMedium">
              {session.status === 'INTERRUPTED'
                ? 'Connessione scaduta'
                : 'Sessione terminata'}
            </Text>
            {feedbackPending ? (
              <>
                <Text variant="titleMedium">Com’è andata la sessione?</Text>
                <Text>Il feedback è obbligatorio ed è anonimo.</Text>
                <View
                  accessibilityLabel="Valutazione da 1 a 5"
                  style={styles.rating}
                >
                  {[1, 2, 3, 4, 5].map((value) => (
                    <AppButton
                      key={value}
                      accessibilityLabel={`Valutazione ${value} su 5`}
                      kind={rating === value ? 'primary' : 'secondary'}
                      onPress={() => setRating(value)}
                    >
                      {String(value)}
                    </AppButton>
                  ))}
                </View>
                <RadioButton.Group
                  value={issue ?? 'NONE'}
                  onValueChange={(value) =>
                    setIssue(value as FeedbackSubmission['issue'])
                  }
                >
                  <RadioButton.Item label="Nessuna segnalazione" value="NONE" />
                  <RadioButton.Item
                    label="Problema tecnico"
                    value="TECHNICAL_PROBLEM"
                  />
                  <RadioButton.Item
                    label="Interruzione volontaria non concordata"
                    value="NON_AGREED_DISCONNECTION"
                  />
                </RadioButton.Group>
                <AppButton disabled={busy} onPress={() => void sendFeedback()}>
                  Invia feedback
                </AppButton>
              </>
            ) : (
              <>
                {submitted ? (
                  <Text accessibilityLiveRegion="polite">
                    Feedback registrato.
                  </Text>
                ) : null}
                {reported ? (
                  <Text accessibilityLiveRegion="polite">
                    Segnalazione inviata.
                  </Text>
                ) : null}
                {role === 'helper' && session.sapSession && !reported ? (
                  <AppButton
                    kind="secondary"
                    disabled={busy}
                    onPress={() => void reportMisuse()}
                  >
                    Segnala uso improprio del SAP
                  </AppButton>
                ) : null}
                <AppButton
                  onPress={() =>
                    router.replace(
                      role === 'guest'
                        ? '/guest'
                        : role === 'caller'
                          ? '/caller'
                          : '/helper',
                    )
                  }
                >
                  Torna alla home
                </AppButton>
              </>
            )}
          </>
        )}
        <Portal>
          <Dialog visible={confirm} onDismiss={() => setConfirm(false)}>
            <Dialog.Title>Terminare la sessione?</Dialog.Title>
            <Dialog.Actions>
              <AppButton kind="secondary" onPress={() => setConfirm(false)}>
                Continua
              </AppButton>
              <AppButton kind="critical" onPress={() => void endSession()}>
                Conferma chiusura
              </AppButton>
            </Dialog.Actions>
          </Dialog>
        </Portal>
      </View>
    </SessionLayout>
  );
}

const styles = StyleSheet.create({
  actions: {
    width: '100%',
    maxWidth: 760,
    alignSelf: 'center',
    alignItems: 'flex-end',
  },
  content: {
    width: '100%',
    maxWidth: 760,
    alignSelf: 'center',
    padding: foundations.space.l,
    gap: foundations.space.m,
  },
  heading: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'center',
    gap: foundations.space.m,
  },
  identity: { flexGrow: 1 },
  chat: { minHeight: 160, maxHeight: 380 },
  message: {
    alignSelf: 'flex-start',
    maxWidth: '85%',
    padding: foundations.space.s,
    marginBottom: foundations.space.s,
    borderRadius: 12,
    backgroundColor: colors.background,
  },
  own: { alignSelf: 'flex-end' },
  composer: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: foundations.space.s,
  },
  input: { flex: 1, minWidth: 0 },
  rating: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: foundations.space.s,
  },
});
