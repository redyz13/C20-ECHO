import { Link, router } from 'expo-router';
import { useCallback, useEffect, useMemo, useState } from 'react';
import { ScrollView, StyleSheet, View } from 'react-native';
import { Checkbox, RadioButton, Text } from 'react-native-paper';
import { AppButton } from '../ui/AppButton';
import { AppField } from '../ui/AppField';
import { EmptyState } from '../ui/EmptyState';
import { ErrorState } from '../ui/ErrorState';
import { LoadingState } from '../ui/LoadingState';
import { StatusBanner } from '../ui/StatusBanner';
import { getApiErrorCode, getRestClient } from '../../src/api/client';
import { readSessionCredential } from '../../src/auth/session';
import {
  createListeningRequest,
  getCurrentListeningRequest,
  getListeningRequest,
  listListeningCategories,
} from '../../src/generated/sdk.gen';
import type {
  ListeningCategory,
  ListeningRequestStatus,
} from '../../src/generated/types.gen';
import { colors, foundations } from '../../src/design/theme';

type CallerMode = 'caller' | 'guest';
type FlowState =
  'loading' | 'form' | 'waiting' | 'unassigned' | 'cancelled' | 'error';
type Channel = 'CHAT' | 'AUDIO';

function utf16CodeUnitLength(value: string) {
  return value.length;
}

export function ListeningRequestFlow({ mode }: { mode: CallerMode }) {
  const [flow, setFlow] = useState<FlowState>('loading');
  const [categories, setCategories] = useState<ListeningCategory[]>([]);
  const [selectedCategories, setSelectedCategories] = useState<string[]>([]);
  const [description, setDescription] = useState('');
  const [channel, setChannel] = useState<Channel>('CHAT');
  const [request, setRequest] = useState<ListeningRequestStatus>();
  const [message, setMessage] = useState<string>();
  const [submitting, setSubmitting] = useState(false);
  const [reconnecting, setReconnecting] = useState(false);

  const descriptionLength = useMemo(
    () => utf16CodeUnitLength(description),
    [description],
  );
  const overLimit = descriptionLength > 500;

  const handleRequestStatus = useCallback(
    (status: ListeningRequestStatus) => {
      setRequest(status);
      setMessage(undefined);
      if (
        status.sessionId &&
        ['IN_PROGRESS', 'AWAITING_FEEDBACK', 'COMPLETED'].includes(
          status.status,
        )
      ) {
        router.replace(
          `/${mode}/session?sessionId=${encodeURIComponent(status.sessionId)}`,
        );
      } else if (status.status === 'UNASSIGNED') {
        setFlow('unassigned');
      } else if (status.status === 'CANCELLED') {
        setFlow('cancelled');
      } else {
        setFlow('waiting');
      }
    },
    [mode],
  );

  useEffect(() => {
    let active = true;
    async function initialize() {
      try {
        const client = getRestClient(await readSessionCredential());
        if (!client) throw new Error('API_NOT_CONFIGURED');
        try {
          const current = await getCurrentListeningRequest({
            client,
            throwOnError: true,
          });
          if (!active) return;
          handleRequestStatus(current.data);
          return;
        } catch (error) {
          if (getApiErrorCode(error) !== 'NOT_FOUND') throw error;
        }
        const result = await listListeningCategories({
          client,
          throwOnError: true,
        });
        if (!active) return;
        setCategories(result.data);
        setFlow('form');
      } catch {
        if (active) {
          setMessage('Non è stato possibile recuperare la richiesta. Riprova.');
          setFlow('error');
        }
      }
    }
    void initialize();
    return () => {
      active = false;
    };
  }, [handleRequestStatus]);

  const activeRequestId = request?.requestId;
  useEffect(() => {
    if (flow !== 'waiting' || !activeRequestId) return;
    const requestId = activeRequestId;
    let active = true;
    async function refresh() {
      try {
        const client = getRestClient(await readSessionCredential());
        if (!client) throw new Error('API_NOT_CONFIGURED');
        const result = await getListeningRequest({
          client,
          path: { requestId },
          throwOnError: true,
        });
        if (active) {
          setReconnecting(false);
          handleRequestStatus(result.data);
        }
      } catch {
        if (active) setReconnecting(true);
      }
    }
    const timer = setInterval(() => void refresh(), 5000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [activeRequestId, flow, handleRequestStatus]);

  function toggleCategory(categoryId: string) {
    setSelectedCategories((current) =>
      current.includes(categoryId)
        ? current.filter((value) => value !== categoryId)
        : [...current, categoryId],
    );
    setMessage(undefined);
  }

  async function submit() {
    if (selectedCategories.length === 0) {
      setMessage('Seleziona almeno una categoria.');
      return;
    }
    if (overLimit) {
      setMessage('La descrizione non può superare 500 unità di codice UTF-16.');
      return;
    }
    setSubmitting(true);
    setMessage(undefined);
    try {
      const client = getRestClient(await readSessionCredential());
      if (!client) throw new Error('API_NOT_CONFIGURED');
      const result = await createListeningRequest({
        client,
        body: {
          categoryIds: selectedCategories,
          ...(description.length > 0 ? { description } : {}),
          desiredChannel: channel,
        },
        throwOnError: true,
      });
      handleRequestStatus(result.data);
    } catch (error) {
      const code = getApiErrorCode(error);
      if (code === 'ACTIVE_REQUEST_EXISTS') {
        setMessage(
          'Hai già una richiesta attiva. Sto recuperando il suo stato.',
        );
        try {
          const client = getRestClient(await readSessionCredential());
          if (!client) throw new Error('API_NOT_CONFIGURED');
          const current = await getCurrentListeningRequest({
            client,
            throwOnError: true,
          });
          handleRequestStatus(current.data);
        } catch {
          setMessage('La richiesta attiva non è al momento raggiungibile.');
        }
      } else if (code === 'DESCRIPTION_TOO_LONG') {
        setMessage(
          'La descrizione non può superare 500 unità di codice UTF-16.',
        );
      } else if (code === 'CATEGORY_REQUIRED') {
        setMessage('Seleziona almeno una categoria.');
      } else {
        setMessage('La richiesta non è stata inviata. Riprova.');
      }
    } finally {
      setSubmitting(false);
    }
  }

  if (flow === 'loading')
    return <LoadingState label="Recupero della richiesta" />;
  if (flow === 'error') {
    return (
      <ErrorState
        title="Richiesta non disponibile"
        message={message ?? 'Non è stato possibile recuperare la richiesta.'}
      />
    );
  }
  if (flow === 'waiting') {
    return (
      <ScrollView contentContainerStyle={styles.content}>
        <Text
          accessibilityRole="header"
          variant="headlineSmall"
          style={styles.title}
        >
          Richiesta in attesa
        </Text>
        <StatusBanner
          title={reconnecting ? 'Riconnessione in corso' : 'Ricerca Helper'}
          message={
            reconnecting
              ? 'La richiesta è stata inviata. Stiamo tentando di ripristinare lo stato di attesa.'
              : 'La richiesta è stata inviata. Attendi una risposta; non è mostrata una stima del tempo.'
          }
          tone={reconnecting ? 'warning' : 'information'}
        />
        <Text>
          Stato: {request?.status === 'WAITING' ? 'In attesa' : request?.status}
        </Text>
        <AppButton
          kind="critical"
          onPress={() =>
            router.push({
              pathname: `/${mode}/request/cancel`,
              params: { requestId: request?.requestId ?? '' },
            })
          }
        >
          Annulla richiesta
        </AppButton>
      </ScrollView>
    );
  }
  if (flow === 'unassigned') {
    return (
      <ScrollView contentContainerStyle={styles.content}>
        <EmptyState
          title="Nessun Helper disponibile"
          message="Al momento non è stato possibile assegnare la richiesta. Puoi riprovare più tardi, consultare le risorse informative o contattare un servizio qualificato."
        />
        <Link href="/guide/" asChild>
          <AppButton kind="secondary">Risorse informative</AppButton>
        </Link>
        <AppButton onPress={() => setFlow('form')}>
          Invia una nuova richiesta
        </AppButton>
      </ScrollView>
    );
  }
  if (flow === 'cancelled') {
    return (
      <ScrollView contentContainerStyle={styles.content}>
        <StatusBanner
          title="Richiesta annullata"
          message="La richiesta è stata annullata. Puoi tornare alla schermata iniziale."
          tone="information"
        />
        <Link href={`/${mode}/`} asChild>
          <AppButton>Vai alla schermata iniziale</AppButton>
        </Link>
      </ScrollView>
    );
  }

  return (
    <ScrollView contentContainerStyle={styles.content}>
      <Text
        accessibilityRole="header"
        variant="headlineSmall"
        style={styles.title}
      >
        Richiesta di ascolto
      </Text>
      <Text>Seleziona una o più categorie tematiche.</Text>
      {categories.map((category) => (
        <Checkbox.Item
          key={category.categoryId}
          label={category.label}
          status={
            selectedCategories.includes(category.categoryId)
              ? 'checked'
              : 'unchecked'
          }
          onPress={() => toggleCategory(category.categoryId)}
          accessibilityLabel={category.label}
        />
      ))}
      <AppField
        label="Descrizione facoltativa"
        value={description}
        onChangeText={setDescription}
        editable={!submitting}
        multiline
        error={
          overLimit
            ? 'La descrizione supera il limite di 500 unità di codice UTF-16.'
            : undefined
        }
      />
      <Text accessibilityLiveRegion="polite" style={styles.counter}>
        {descriptionLength}/500 unità di codice UTF-16
      </Text>
      <Text variant="titleMedium" style={styles.subtitle}>
        Canale desiderato
      </Text>
      <RadioButton.Group
        value={channel}
        onValueChange={(value) => {
          if (value === 'CHAT' || value === 'AUDIO') setChannel(value);
        }}
      >
        <RadioButton.Item label="Chat" value="CHAT" />
        <RadioButton.Item label="Audio" value="AUDIO" />
      </RadioButton.Group>
      {message ? (
        <StatusBanner
          title="Verifica la richiesta"
          message={message}
          tone="error"
        />
      ) : null}
      <AppButton
        disabled={submitting || selectedCategories.length === 0 || overLimit}
        onPress={() => void submit()}
      >
        {submitting ? 'Invio in corso' : 'Invia richiesta'}
      </AppButton>
      <View style={styles.note}>
        <Text style={styles.noteText}>
          Il conteggio usa unità di codice UTF-16, come il limite verificato dal
          server.
        </Text>
      </View>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  content: {
    gap: foundations.space.m,
    padding: foundations.space.l,
  },
  title: { color: colors.text },
  subtitle: { color: colors.text },
  counter: { color: colors.mutedText, textAlign: 'right' },
  note: {
    borderLeftColor: colors.controlBorder,
    borderLeftWidth: 3,
    paddingLeft: foundations.space.s,
  },
  noteText: { color: colors.mutedText },
});
