import { Link, router } from 'expo-router';
import { useCallback, useEffect, useMemo, useState } from 'react';
import { StyleSheet, useWindowDimensions, View } from 'react-native';
import { Checkbox, Text } from 'react-native-paper';
import {
  AppPage,
  PageHeading,
  SectionHeading,
  layoutStyles,
} from '../layouts/AppPage';
import { AppCard } from '../ui/AppCard';
import { ChoiceGroup, ChoiceRow } from '../ui/ChoiceList';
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
  const { width } = useWindowDimensions();
  const wide = width >= foundations.breakpoints.expanded;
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
      setMessage('La descrizione può contenere al massimo 500 caratteri.');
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
        setMessage('La descrizione può contenere al massimo 500 caratteri.');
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
      <AppPage narrow>
        <PageHeading title="Richiesta in attesa" />
        <AppCard>
          <StatusBanner
            title={reconnecting ? 'Riconnessione in corso' : 'Ricerca Helper'}
            message={
              reconnecting
                ? 'La richiesta è stata inviata. Stiamo recuperando lo stato.'
                : 'Stiamo cercando una persona disponibile ad ascoltarti.'
            }
            tone={reconnecting ? 'warning' : 'information'}
          />
          <View style={layoutStyles.actions}>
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
          </View>
        </AppCard>
      </AppPage>
    );
  }
  if (flow === 'unassigned') {
    return (
      <AppPage narrow>
        <PageHeading title="Richiesta di ascolto" />
        <AppCard>
          <EmptyState
            title="Nessun Helper disponibile"
            message="Puoi riprovare più tardi o consultare la guida per orientarti."
          />
          <View style={layoutStyles.actions}>
            <AppButton onPress={() => setFlow('form')}>
              Invia una nuova richiesta
            </AppButton>
            <Link href="/guide/" asChild>
              <AppButton kind="secondary">Risorse informative</AppButton>
            </Link>
          </View>
        </AppCard>
      </AppPage>
    );
  }
  if (flow === 'cancelled') {
    return (
      <AppPage narrow>
        <StatusBanner
          title="Richiesta annullata"
          message="Puoi tornare alla tua area."
        />
        <View style={layoutStyles.actions}>
          <Link href={`/${mode}/`} asChild>
            <AppButton>Vai alla schermata iniziale</AppButton>
          </Link>
        </View>
      </AppPage>
    );
  }

  return (
    <AppPage>
      <PageHeading
        title="Richiesta di ascolto"
        description="Scegli di cosa parlare e come preferisci farlo."
      />
      <View style={wide ? layoutStyles.columns : layoutStyles.stack}>
        <View style={wide && layoutStyles.mainColumn}>
          <AppCard>
            <SectionHeading
              title="Di cosa vorresti parlare?"
              description="Scegli una o più categorie."
            />
            <View style={styles.choices}>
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
                  position="leading"
                  style={styles.category}
                />
              ))}
            </View>
            <View>
              <AppField
                label="Descrizione facoltativa"
                value={description}
                onChangeText={setDescription}
                editable={!submitting}
                multiline
                error={
                  overLimit
                    ? 'Descrizione oltre il limite di 500 caratteri.'
                    : undefined
                }
              />
              <Text style={styles.counter}>{descriptionLength}/500</Text>
            </View>
            <View style={layoutStyles.divider} />
            <SectionHeading title="Come preferisci parlare?" />
            <ChoiceGroup
              label="Canale di ascolto"
              value={channel}
              onChange={(value) => {
                if (value === 'CHAT' || value === 'AUDIO') setChannel(value);
              }}
              style={styles.choices}
            >
              <ChoiceRow label="Chat" value="CHAT" disabled={submitting} />
              <ChoiceRow label="Audio" value="AUDIO" disabled={submitting} />
            </ChoiceGroup>
            {message ? (
              <StatusBanner
                title="Verifica la richiesta"
                message={message}
                tone="error"
              />
            ) : null}
            <View style={layoutStyles.actions}>
              <AppButton
                disabled={submitting || overLimit}
                onPress={() => void submit()}
              >
                {submitting ? 'Invio in corso' : 'Invia richiesta'}
              </AppButton>
            </View>
          </AppCard>
        </View>
        <View style={wide && layoutStyles.sideColumn}>
          <AppCard tone="brand">
            <SectionHeading title="Prima di inviare" icon="shield-account" />
            <Text>
              Evita di inserire nomi, recapiti o altri dati personali. Durante
              l’ascolto userai uno pseudonimo.
            </Text>
            <View style={layoutStyles.divider} />
            <Text style={layoutStyles.muted}>
              Dopo l’invio puoi annullare la richiesta finché sei in attesa.
            </Text>
          </AppCard>
        </View>
      </View>
    </AppPage>
  );
}

const styles = StyleSheet.create({
  choices: { flexDirection: 'row', flexWrap: 'wrap', gap: foundations.space.s },
  category: {
    minHeight: 48,
    paddingHorizontal: foundations.space.s,
  },
  counter: {
    color: colors.mutedText,
    textAlign: 'right',
    marginTop: foundations.space.xs,
  },
});
