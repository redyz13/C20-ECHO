import { MaterialDesignIcons } from '@react-native-vector-icons/material-design-icons/static';
import { Link, router } from 'expo-router';
import { useCallback, useEffect, useMemo, useState } from 'react';
import { Pressable, StyleSheet, useWindowDimensions, View } from 'react-native';
import { Text } from 'react-native-paper';
import {
  AppPage,
  PageHeading,
  SectionHeading,
  layoutStyles,
} from '../layouts/AppPage';
import { AppCard } from '../ui/AppCard';
import { MockupPanel } from '../layouts/MockupSurface';
import { mockup } from '../../src/design/mockup';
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
import { foundations } from '../../src/design/theme';

type CallerMode = 'caller' | 'guest';
type FlowState =
  | 'loading'
  | 'form'
  | 'waiting'
  | 'active'
  | 'unassigned'
  | 'cancelled'
  | 'error';
type Channel = 'CHAT' | 'AUDIO';

function utf16CodeUnitLength(value: string) {
  return value.length;
}

export function ListeningRequestFlow({
  mode,
  embedded = false,
}: {
  mode: CallerMode;
  embedded?: boolean;
}) {
  const Container = embedded ? View : RequestPage;
  const { width } = useWindowDimensions();
  const wide = width >= foundations.breakpoints.expanded;
  const [flow, setFlow] = useState<FlowState>('loading');
  const [categories, setCategories] = useState<ListeningCategory[]>([]);
  const [focusedCategory, setFocusedCategory] = useState<string>();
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
    (status: ListeningRequestStatus, initial = false) => {
      setRequest(status);
      setMessage(undefined);
      if (
        status.sessionId &&
        ['IN_PROGRESS', 'AWAITING_FEEDBACK', 'COMPLETED'].includes(
          status.status,
        )
      ) {
        if (initial && embedded) {
          setFlow('active');
        } else {
          router.replace(
            `/${mode}/session?sessionId=${encodeURIComponent(status.sessionId)}`,
          );
        }
      } else if (status.status === 'UNASSIGNED') {
        setFlow('unassigned');
      } else if (status.status === 'CANCELLED') {
        setFlow('cancelled');
      } else {
        setFlow('waiting');
      }
    },
    [embedded, mode],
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
          handleRequestStatus(current.data, true);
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
  if (flow === 'active' && request?.sessionId) {
    const feedback = request.status === 'AWAITING_FEEDBACK';
    return (
      <Container>
        <MockupPanel
          title={feedback ? 'Feedback della sessione' : 'Ascolto in corso'}
          icon="message-text-outline"
        >
          <Text>
            {feedback
              ? 'Completa il feedback anonimo.'
              : 'Puoi tornare alla conversazione.'}
          </Text>
          <Link
            href={`/${mode}/session?sessionId=${encodeURIComponent(request.sessionId)}`}
            asChild
          >
            <AppButton>
              {feedback ? 'Completa il feedback' : 'Riprendi la sessione'}
            </AppButton>
          </Link>
        </MockupPanel>
      </Container>
    );
  }
  if (flow === 'waiting') {
    return (
      <Container>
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
      </Container>
    );
  }
  if (flow === 'unassigned') {
    return (
      <Container>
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
      </Container>
    );
  }
  if (flow === 'cancelled') {
    return (
      <Container>
        <StatusBanner
          title="Richiesta annullata"
          message="Puoi tornare alla tua area."
        />
        <View style={layoutStyles.actions}>
          <Link href={`/${mode}/`} asChild>
            <AppButton>Vai alla schermata iniziale</AppButton>
          </Link>
        </View>
      </Container>
    );
  }

  return (
    <Container>
      {!embedded ? <PageHeading title="Richiesta di ascolto" /> : null}
      <MockupPanel
        title="Richiedi supporto da un Helper"
        icon="message-processing-outline"
        contentStyle={[styles.form, wide && styles.formWide]}
      >
        <SectionHeading
          title="Di cosa vorresti parlare?"
          description="Puoi scegliere più argomenti."
        />
        <View style={styles.choices}>
          {categories.map((category) => {
            const selected = selectedCategories.includes(category.categoryId);
            return (
              <Pressable
                key={category.categoryId}
                accessibilityRole="checkbox"
                accessibilityLabel={category.label}
                accessibilityState={{ checked: selected, disabled: submitting }}
                disabled={submitting}
                onPress={() => toggleCategory(category.categoryId)}
                onFocus={() => setFocusedCategory(category.categoryId)}
                onBlur={() => setFocusedCategory(undefined)}
                style={[
                  styles.category,
                  wide && styles.categoryWide,
                  selected && styles.categorySelected,
                  focusedCategory === category.categoryId &&
                    styles.categoryFocused,
                ]}
              >
                <MaterialDesignIcons
                  name={selected ? 'checkbox-marked' : 'checkbox-blank-outline'}
                  size={20}
                  color={mockup.rail}
                  aria-hidden
                />
                <Text variant="labelLarge" style={styles.categoryLabel}>
                  {category.label}
                </Text>
              </Pressable>
            );
          })}
        </View>
        <View>
          <AppField
            label="Come ti senti? (facoltativo)"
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
          <Text style={styles.counter}>{descriptionLength} / 500</Text>
        </View>
        <View style={[styles.channel, styles.choices]}>
          <Text variant="titleSmall">Come preferisci parlare?</Text>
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
        </View>
        {message ? (
          <StatusBanner
            title="Verifica la richiesta"
            message={message}
            tone="error"
          />
        ) : null}
        <View style={[styles.formFooter, styles.choices]}>
          <View style={styles.privacy}>
            <Text variant="titleSmall">La tua richiesta è riservata</Text>
            <Text style={layoutStyles.muted} variant="bodySmall">
              Condividi solo ciò che ti senti di raccontare, senza nomi o
              recapiti.
            </Text>
          </View>
          <AppButton
            icon="arrow-right"
            disabled={submitting || overLimit}
            onPress={() => void submit()}
          >
            {submitting ? 'Invio in corso' : 'Invia richiesta'}
          </AppButton>
        </View>
      </MockupPanel>
    </Container>
  );
}

function RequestPage({ children }: React.PropsWithChildren) {
  return <AppPage>{children}</AppPage>;
}

const styles = StyleSheet.create({
  form: { gap: foundations.space.l },
  formWide: { padding: foundations.space.xl },
  choices: { flexDirection: 'row', flexWrap: 'wrap', gap: foundations.space.s },
  category: {
    flexBasis: '47%',
    flexGrow: 1,
    minWidth: 0,
    flexDirection: 'row',
    alignItems: 'center',
    gap: foundations.space.s,
    minHeight: 48,
    borderRadius: foundations.radius.input,
    backgroundColor: mockup.wash,
    borderWidth: 1,
    borderColor: 'transparent',
    paddingHorizontal: foundations.space.m,
    paddingVertical: foundations.space.s,
  },
  categoryWide: { flexBasis: '31%', flexGrow: 0 },
  categorySelected: {
    backgroundColor: mockup.lavender,
    borderColor: mockup.outline,
  },
  categoryFocused: { borderColor: mockup.rail, borderWidth: 2 },
  categoryLabel: { textAlign: 'left', color: mockup.ink, flexShrink: 1 },
  channel: { alignItems: 'center', gap: foundations.space.m },
  counter: {
    color: mockup.subdued,
    textAlign: 'right',
    marginTop: foundations.space.xs,
  },
  formFooter: {
    alignItems: 'center',
    justifyContent: 'space-between',
    columnGap: foundations.space.l,
  },
  privacy: {
    flexGrow: 1,
    flexShrink: 1,
    flexBasis: 240,
    gap: foundations.space.xs,
  },
});
