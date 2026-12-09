import { MaterialDesignIcons } from '@react-native-vector-icons/material-design-icons/static';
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
import { IconBadge } from '../ui/IconBadge';
import { AppButton } from '../ui/AppButton';
import { ListeningFootnote, MockupPanel } from '../layouts/MockupSurface';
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
import { mockup } from '../../src/design/mockup';
import { useViewportWidth } from '../../src/design/useViewportWidth';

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
  const wide = useViewportWidth() >= foundations.breakpoints.expanded;
  const messagesView = useRef<ScrollView>(null);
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
  const [elapsed, setElapsed] = useState(0);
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
  const startedAt = session?.startedAt;

  useEffect(() => {
    if (!activeId || channel !== 'AUDIO' || !startedAt) return;
    const start = Date.parse(startedAt);
    if (!Number.isFinite(start)) return;
    const update = () =>
      setElapsed(Math.max(0, Math.floor((Date.now() - start) / 1000)));
    update();
    const timer = setInterval(update, 1000);
    return () => clearInterval(timer);
  }, [activeId, channel, startedAt]);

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
      await terminateSession({ client, path, throwOnError: true });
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
        throwOnError: true,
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
        throwOnError: true,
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

  const voice = channel === 'AUDIO';
  const connected = status === 'connected';
  const showContext = Boolean(
    error || session.closureAllowed === false || session.escalationStatus,
  );
  const channelTitle = voice ? 'Chiamata di ascolto' : 'Chat di ascolto';
  const duration = [Math.floor(elapsed / 60), elapsed % 60]
    .map((part) => String(part).padStart(2, '0'))
    .join(':');
  const endAction = (
    <AppButton
      kind={voice ? 'critical' : 'secondary'}
      icon={voice ? 'phone-hangup' : undefined}
      accessibilityLabel="Termina sessione"
      disabled={busy || session.closureAllowed === false}
      onPress={() => setConfirm(true)}
    >
      {voice ? 'Termina sessione' : 'Termina chat'}
    </AppButton>
  );

  const showSapReport = role === 'helper' && session.sapSession && !reported;
  const summary = (
    <MockupPanel
      light
      title="Riepilogo sessione"
      icon={voice ? 'microphone-outline' : 'message-text-outline'}
    >
      <Text variant="titleMedium" style={styles.peer}>
        {session.peerNickname}
      </Text>
      <Text style={styles.muted}>{channelTitle}</Text>
      <Text style={styles.muted}>
        Inizio {new Date(session.startedAt).toLocaleString('it-IT')}
      </Text>
    </MockupPanel>
  );

  function returnHome() {
    router.replace(
      role === 'guest' ? '/guest' : role === 'caller' ? '/caller' : '/helper',
    );
  }

  return (
    <SessionLayout
      footer={activeId ? <ListeningFootnote /> : undefined}
      header={
        activeId ? (
          <View style={styles.connection}>
            <View style={[styles.dot, connected && styles.on]} aria-hidden />
            <Text
              accessibilityLiveRegion="polite"
              style={connected ? styles.online : styles.muted}
              variant="labelMedium"
            >
              {voice && !started
                ? 'Il microfono è spento'
                : connectionLabel[status]}
            </Text>
          </View>
        ) : null
      }
      actionRegion={
        activeId && (voice || role === 'helper') ? (
          <>
            {voice && !started ? (
              <AppButton
                icon="microphone-outline"
                onPress={() => {
                  setMediaError(undefined);
                  setStarted(true);
                }}
              >
                Attiva microfono
              </AppButton>
            ) : null}
            {voice && audioBlocked ? (
              <AppButton
                icon="volume-high"
                onPress={() =>
                  void peer.current
                    ?.playAudio()
                    .catch(() => setAudioBlocked(true))
                }
              >
                Ascolta l’audio
              </AppButton>
            ) : null}
            {voice ? endAction : null}
            {role === 'helper' ? (
              <AppButton
                kind="critical"
                icon="shield-alert-outline"
                disabled={busy || session.closureAllowed === false}
                onPress={() => void escalate()}
              >
                Safe Escalation
              </AppButton>
            ) : null}
          </>
        ) : undefined
      }
    >
      {activeId ? (
        <View style={[styles.active, wide && styles.activeWide]}>
          <View
            style={[styles.communication, voice && styles.voiceCommunication]}
          >
            {voice ? (
              <ScrollView
                contentContainerStyle={styles.voice}
                keyboardShouldPersistTaps="handled"
              >
                <View
                  style={[styles.avatar, wide && styles.avatarWide]}
                  aria-hidden
                >
                  <MaterialDesignIcons
                    name="account"
                    size={wide ? 148 : 100}
                    color={mockup.rail}
                  />
                </View>
                <Text
                  accessibilityRole="header"
                  variant={wide ? 'headlineLarge' : 'headlineSmall'}
                  style={styles.peer}
                >
                  {session.peerNickname}
                </Text>
                <Text variant="bodyMedium" style={styles.muted}>
                  {channelTitle}
                </Text>
                {role === 'helper' && session.callerIsMinor ? (
                  <Text style={styles.muted}>Caller minorenne</Text>
                ) : null}
                {startedAt ? (
                  <Text
                    accessibilityLabel={`Durata sessione ${duration}`}
                    style={styles.duration}
                  >
                    {duration}
                  </Text>
                ) : null}
                {!started ? (
                  <Text style={styles.voiceNote}>
                    Consenti l’accesso al microfono per parlare.
                  </Text>
                ) : null}
                {mediaError ? (
                  <Text accessibilityRole="alert" style={styles.notice}>
                    {mediaError}
                  </Text>
                ) : null}
              </ScrollView>
            ) : (
              <>
                <View style={styles.chatHeading}>
                  <View style={styles.chatIdentity}>
                    <Text
                      accessibilityRole="header"
                      variant="titleLarge"
                      style={styles.peer}
                    >
                      Chat
                    </Text>
                    <Text style={styles.muted} variant="bodySmall">
                      {session.peerNickname}
                    </Text>
                    {role === 'helper' && session.callerIsMinor ? (
                      <Text style={styles.muted} variant="bodySmall">
                        Caller minorenne
                      </Text>
                    ) : null}
                  </View>
                  {endAction}
                </View>
                <View style={styles.privacy}>
                  <MaterialDesignIcons
                    name="shield-outline"
                    size={20}
                    color={mockup.rail}
                    aria-hidden
                  />
                  <Text variant="bodySmall" style={styles.privacyCopy}>
                    In chat usi uno pseudonimo. I messaggi non vengono
                    conservati in modo permanente.
                  </Text>
                </View>
                {mediaError ? (
                  <Text accessibilityRole="alert" style={styles.sendError}>
                    {mediaError}
                  </Text>
                ) : null}
                <ScrollView
                  ref={messagesView}
                  style={styles.chat}
                  contentContainerStyle={styles.messages}
                  onContentSizeChange={() =>
                    messagesView.current?.scrollToEnd({ animated: false })
                  }
                  keyboardShouldPersistTaps="handled"
                  accessibilityLabel="Conversazione"
                >
                  {messages.length === 0 ? (
                    <View style={styles.empty}>
                      <IconBadge icon="message-text-outline" />
                      <Text variant="titleMedium">La chat inizia qui</Text>
                      <Text style={styles.muted}>
                        Scrivi quando ti senti pronto a parlare.
                      </Text>
                    </View>
                  ) : (
                    messages.map((message) => (
                      <View
                        key={message.id}
                        style={[styles.message, message.own && styles.own]}
                      >
                        <Text
                          variant="labelMedium"
                          style={message.own ? styles.ownText : styles.author}
                        >
                          {message.own ? 'Tu' : session.peerNickname}
                        </Text>
                        <Text
                          selectable
                          variant="bodyMedium"
                          style={
                            message.own ? styles.ownText : styles.messageText
                          }
                        >
                          {message.text}
                        </Text>
                      </View>
                    ))
                  )}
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
                    icon="send-outline"
                    size="compact"
                    accessibilityLabel="Invia"
                    disabled={!draft.trim() || !connected}
                    onPress={() => {
                      const sent = peer.current?.send(draft);
                      setSendError(!sent);
                      if (sent) setDraft('');
                    }}
                  />
                </View>
                {sendError ? (
                  <Text accessibilityRole="alert" style={styles.sendError}>
                    Messaggio non inviato. Riprova.
                  </Text>
                ) : null}
              </>
            )}
          </View>
          {showContext ? (
            <ScrollView
              style={[styles.context, wide && styles.contextWide]}
              contentContainerStyle={styles.contextContent}
              keyboardShouldPersistTaps="handled"
            >
              {error ? (
                <StatusBanner title="Sessione" message={error} tone="error" />
              ) : null}
              {session.closureAllowed === false ? (
                <Text style={styles.notice} accessibilityLiveRegion="polite">
                  Chiusura della sessione sospesa.
                </Text>
              ) : null}
              {session.escalationStatus ? (
                <HelperEscalation
                  key={session.escalationStatus.escalationId}
                  escalation={session.escalationStatus}
                />
              ) : null}
            </ScrollView>
          ) : null}
        </View>
      ) : (
        <ScrollView
          contentContainerStyle={[
            styles.ended,
            showSapReport && wide && styles.endedWide,
          ]}
          keyboardShouldPersistTaps="handled"
        >
          {error ? (
            <StatusBanner title="Sessione" message={error} tone="error" />
          ) : null}
          <Text accessibilityLiveRegion="polite" variant="titleMedium">
            {session.status === 'INTERRUPTED'
              ? 'Connessione scaduta'
              : 'Sessione terminata'}
          </Text>
          {showSapReport ? (
            <>
              <Text
                accessibilityRole="header"
                variant={wide ? 'headlineLarge' : 'headlineSmall'}
                style={styles.peer}
              >
                Report Safe Access Path
              </Text>
              <View
                style={[styles.reportColumns, wide && styles.reportColumnsWide]}
              >
                <View
                  style={[styles.reportColumn, wide && styles.summaryColumn]}
                >
                  {summary}
                </View>
                <View
                  style={[styles.reportColumn, wide && styles.mainReportColumn]}
                >
                  <MockupPanel
                    title="Segnalazione SAP"
                    icon="shield-alert-outline"
                  >
                    <Text>
                      Hai rilevato un possibile uso improprio del Safe Access
                      Path durante la sessione?
                    </Text>
                    <View style={styles.rating}>
                      <AppButton
                        disabled={busy}
                        onPress={() => void reportMisuse()}
                      >
                        Segnala uso improprio del SAP
                      </AppButton>
                      <AppButton
                        kind="secondary"
                        disabled={busy}
                        onPress={returnHome}
                      >
                        Nessun abuso rilevato
                      </AppButton>
                    </View>
                  </MockupPanel>
                </View>
              </View>
            </>
          ) : (
            summary
          )}
          {feedbackPending ? (
            <MockupPanel title="Com’è andata la sessione?">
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
            </MockupPanel>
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
              {!showSapReport ? (
                <AppButton onPress={returnHome}>Torna alla home</AppButton>
              ) : null}
            </>
          )}
        </ScrollView>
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
    </SessionLayout>
  );
}

const styles = StyleSheet.create({
  active: { flex: 1, minHeight: 0, gap: foundations.space.m },
  activeWide: { flexDirection: 'row' },
  context: {
    flexGrow: 0,
    flexShrink: 1,
    maxHeight: '37%',
    borderRadius: foundations.radius.large,
    backgroundColor: mockup.panel,
  },
  contextWide: {
    width: '33%',
    maxWidth: 390,
    maxHeight: '100%',
    flexShrink: 0,
  },
  contextContent: { gap: foundations.space.m },
  communication: {
    flex: 1,
    minHeight: 0,
    minWidth: 0,
    backgroundColor: mockup.panel,
    borderRadius: foundations.radius.large,
    overflow: 'hidden',
  },
  voiceCommunication: { backgroundColor: 'transparent' },
  connection: {
    flexDirection: 'row',
    gap: foundations.space.s,
    alignItems: 'center',
    maxWidth: '100%',
    paddingVertical: foundations.space.s,
    paddingHorizontal: foundations.space.m,
    backgroundColor: mockup.lavender,
    borderColor: mockup.lavender,
    borderWidth: 1,
    borderRadius: 24,
  },
  dot: {
    width: 8,
    height: 8,
    borderRadius: 4,
    backgroundColor: mockup.outline,
  },
  on: { backgroundColor: colors.success },
  online: { color: colors.success, flexShrink: 1 },
  muted: { color: mockup.subdued, flexShrink: 1 },
  voice: {
    flexGrow: 1,
    alignItems: 'center',
    justifyContent: 'center',
    padding: foundations.space.l,
    gap: foundations.space.m,
  },
  avatar: {
    width: 200,
    maxWidth: '100%',
    aspectRatio: 1,
    borderRadius: 140,
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: mockup.selected,
  },
  avatarWide: { width: 280 },
  peer: { color: mockup.rail, fontWeight: '700' },
  duration: {
    color: mockup.rail,
    backgroundColor: mockup.lavender,
    paddingHorizontal: foundations.space.m,
    paddingVertical: foundations.space.xs,
    borderRadius: 24,
  },
  voiceNote: { color: mockup.subdued, textAlign: 'center' },
  chatHeading: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'center',
    gap: foundations.space.s,
    paddingHorizontal: foundations.space.m,
    paddingVertical: foundations.space.s,
    backgroundColor: mockup.wash,
  },
  chatIdentity: { flex: 1, minWidth: 104 },
  privacy: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: foundations.space.s,
    paddingHorizontal: foundations.space.m,
    paddingVertical: foundations.space.s,
    backgroundColor: mockup.lavender,
  },
  privacyCopy: { flex: 1, minWidth: 0, color: mockup.ink },
  empty: {
    alignItems: 'center',
    justifyContent: 'center',
    flexGrow: 1,
    gap: foundations.space.s,
    padding: foundations.space.m,
  },
  chat: { flex: 1, minHeight: 0 },
  messages: {
    flexGrow: 1,
    padding: foundations.space.m,
    gap: foundations.space.m,
  },
  message: {
    alignSelf: 'flex-start',
    maxWidth: '80%',
    paddingHorizontal: foundations.space.m,
    paddingVertical: foundations.space.s,
    borderRadius: foundations.radius.large,
    borderBottomLeftRadius: foundations.radius.input,
    backgroundColor: mockup.incoming,
  },
  own: {
    alignSelf: 'flex-end',
    borderBottomLeftRadius: foundations.radius.large,
    borderBottomRightRadius: foundations.radius.input,
    backgroundColor: mockup.outgoing,
  },
  ownText: { color: colors.surface },
  messageText: { color: mockup.ink },
  author: { color: mockup.rail },
  composer: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: foundations.space.s,
    padding: foundations.space.m,
  },
  input: { flex: 1, minWidth: 0, backgroundColor: colors.surface },
  notice: { color: colors.warning, padding: foundations.space.s },
  sendError: {
    color: colors.danger,
    paddingHorizontal: foundations.space.m,
    paddingBottom: foundations.space.s,
  },
  ended: {
    width: '100%',
    maxWidth: 746,
    alignSelf: 'center',
    paddingVertical: foundations.space.l,
    gap: foundations.space.m,
  },
  endedWide: { maxWidth: 1050 },
  reportColumns: { gap: foundations.space.l },
  reportColumnsWide: { flexDirection: 'row-reverse', alignItems: 'flex-start' },
  reportColumn: { minWidth: 0 },
  summaryColumn: { flex: 1 },
  mainReportColumn: { flex: 2 },
  rating: { flexDirection: 'row', flexWrap: 'wrap', gap: foundations.space.s },
});
