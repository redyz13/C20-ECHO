import Constants from 'expo-constants';
import { Link, router } from 'expo-router';
import { useEffect, useState } from 'react';
import { ScrollView, StyleSheet, View } from 'react-native';
import {
  Checkbox,
  Dialog,
  Portal,
  RadioButton,
  Text,
} from 'react-native-paper';
import { InformationNotice } from '../../components/access/InformationNotice';
import { AppButton } from '../../components/ui/AppButton';
import { StatusBanner } from '../../components/ui/StatusBanner';
import { getRestClient } from '../../src/api/client';
import {
  getAccessInformation,
  requestParentalAuthorization,
  startOrdinaryAccess,
} from '../../src/generated/sdk.gen';
import type {
  AccessOutcome,
  OrdinaryAccessRequest,
} from '../../src/generated/types.gen';
import { colors, foundations } from '../../src/design/theme';

type DeclaredAgeCategory = OrdinaryAccessRequest['declaredAgeCategory'];

function hasApiEndpoint(): boolean {
  const configured: unknown = Constants.expoConfig?.extra?.publicEnvironment;
  if (typeof configured !== 'object' || configured === null) return false;
  const apiUrl = Reflect.get(configured, 'apiUrl') as unknown;
  return typeof apiUrl === 'string' && apiUrl.length > 0;
}

function isPagesLoopback(): boolean {
  const configured: unknown = Constants.expoConfig?.extra?.publicEnvironment;
  if (typeof configured !== 'object' || configured === null) return false;
  const basePath = Reflect.get(configured, 'basePath') as unknown;
  const apiUrl = Reflect.get(configured, 'apiUrl') as unknown;
  return (
    typeof basePath === 'string' &&
    basePath.length > 0 &&
    typeof apiUrl === 'string' &&
    apiUrl.startsWith('http://localhost:')
  );
}

function routeForRole(role: NonNullable<AccessOutcome['session']>['role']) {
  switch (role) {
    case 'CALLER':
      router.replace('/caller/');
      break;
    case 'HELPER':
      router.replace('/helper/');
      break;
    case 'SUPERVISOR':
      router.replace('/supervisor/');
      break;
  }
}

export default function AccessInformation() {
  const apiConfigured = hasApiEndpoint();
  const [declaredAgeCategory, setDeclaredAgeCategory] =
    useState<DeclaredAgeCategory | null>(null);
  const [consentAccepted, setConsentAccepted] = useState(false);
  const [noticeVersion, setNoticeVersion] = useState<string>();
  const [informationRetry, setInformationRetry] = useState(0);
  const [challengeId, setChallengeId] = useState<string>();
  const [busy, setBusy] = useState(false);
  const [parentalFailure, setParentalFailure] = useState<string>();
  const [registeredRole, setRegisteredRole] =
    useState<NonNullable<AccessOutcome['session']>['role']>();
  const [message, setMessage] = useState<string>();
  const [messageTone, setMessageTone] = useState<
    'information' | 'error' | 'success'
  >('information');
  const visibleMessage =
    message ??
    (apiConfigured
      ? undefined
      : 'Il servizio di accesso non è configurato in questo ambiente.');
  const visibleMessageTone = message ? messageTone : 'error';

  useEffect(() => {
    let active = true;
    const client = getRestClient();
    if (!client) {
      return () => {
        active = false;
      };
    }
    void getAccessInformation({ client, throwOnError: true })
      .then(({ data }) => {
        if (active) setNoticeVersion(data.noticeVersion);
      })
      .catch(() => {
        if (active) {
          setMessage(
            isPagesLoopback()
              ? 'Il browser non consente l’accesso al servizio locale. Abilita l’autorizzazione alla rete locale per questo sito tramite le normali impostazioni del browser, poi riprova. Non disattivare le protezioni del browser.'
              : 'Non è stato possibile contattare il servizio. Controlla la connessione e riprova.',
          );
          setMessageTone('error');
        }
      });
    return () => {
      active = false;
    };
  }, [informationRetry]);

  function completeAccess(
    outcome: AccessOutcome,
    source: 'identity' | 'parental',
  ) {
    if (outcome.status === 'PARENTAL_AUTHORIZATION_REQUIRED') {
      setChallengeId(outcome.accessChallengeId);
      setMessage('È necessaria l’autorizzazione di un genitore o tutore.');
      setMessageTone('information');
      return;
    }
    if (outcome.status === 'AUTHENTICATED' && outcome.session) {
      setChallengeId(undefined);
      setMessageTone('success');
      if (outcome.accountCreated === true) {
        setRegisteredRole(outcome.session.role);
      } else {
        setMessage('Accesso verificato. Apertura dell’area personale.');
        routeForRole(outcome.session.role);
      }
      return;
    }
    setChallengeId(undefined);
    if (
      source === 'parental' &&
      (outcome.status === 'REFUSED' || outcome.status === 'EXPIRED')
    ) {
      setParentalFailure(
        outcome.status === 'EXPIRED'
          ? 'L’autorizzazione del genitore o tutore è scaduta. Non puoi completare la registrazione.'
          : 'Senza l’autorizzazione del genitore o tutore non puoi completare la registrazione.',
      );
      return;
    }
    setMessageTone('error');
    setMessage(
      outcome.status === 'CANCELLED'
        ? 'Autenticazione SPID/CIE annullata. Non è stata aperta una sessione.'
        : outcome.status === 'EXPIRED'
          ? 'La richiesta di autorizzazione è scaduta. Torna all’inizio e riprova.'
          : 'Accesso SPID/CIE non riuscito: autenticazione rifiutata o dati verificati non compatibili con il percorso scelto. Se hai meno di 14 anni, consulta il Telefono Azzurro su azzurro.it o i servizi per i minorenni del tuo territorio. Nessuna nuova sessione è stata aperta.',
    );
  }

  async function beginAuthentication(authenticationMethod: 'SPID' | 'CIE') {
    if (!declaredAgeCategory || !consentAccepted || !noticeVersion) return;
    if (declaredAgeCategory === 'UNDER_14') {
      setMessage(
        'Il servizio è riservato a chi ha almeno 14 anni. Per informazioni sul benessere online, consulta il Telefono Azzurro su azzurro.it o i servizi per i minorenni del tuo territorio.',
      );
      setMessageTone('information');
      return;
    }
    const client = getRestClient();
    if (!client) {
      setMessage(
        'Il servizio di accesso non è configurato in questo ambiente.',
      );
      setMessageTone('error');
      return;
    }
    setBusy(true);
    setMessage(undefined);
    try {
      const request: OrdinaryAccessRequest = {
        declaredAgeCategory,
        consentAccepted: true,
        consentVersion: noticeVersion,
        authenticationMethod,
      };
      const { data } = await startOrdinaryAccess({
        client,
        body: request,
        throwOnError: true,
      });
      completeAccess(data, 'identity');
    } catch {
      setMessage(
        isPagesLoopback()
          ? 'Il browser non consente l’accesso al servizio locale. Abilita l’autorizzazione alla rete locale per questo sito tramite le normali impostazioni del browser, poi riprova. Non disattivare le protezioni del browser.'
          : 'Autenticazione SPID/CIE non riuscita o annullata. Non è stata aperta una sessione; puoi riprovare.',
      );
      setMessageTone('error');
    } finally {
      setBusy(false);
    }
  }

  async function requestParentAuthorization() {
    const client = getRestClient();
    if (!client || !challengeId) return;
    setBusy(true);
    setMessage(undefined);
    try {
      const { data } = await requestParentalAuthorization({
        client,
        body: { accessChallengeId: challengeId },
        throwOnError: true,
      });
      completeAccess(data, 'parental');
    } catch {
      setChallengeId(undefined);
      setMessage(
        'Non è stato possibile verificare l’autorizzazione. La richiesta non apre una sessione al genitore.',
      );
      setMessageTone('error');
    } finally {
      setBusy(false);
    }
  }

  return (
    <ScrollView contentContainerStyle={styles.content}>
      <Text
        accessibilityRole="header"
        variant="headlineSmall"
        style={styles.title}
      >
        Prima di accedere
      </Text>
      <InformationNotice accessFlow />
      <View style={styles.questionnaire}>
        <Text
          accessibilityRole="header"
          variant="titleMedium"
          style={styles.sectionTitle}
        >
          Quanti anni hai?
        </Text>
        <Text variant="bodyMedium" style={styles.copy}>
          La risposta serve a scegliere il percorso; l’età viene verificata
          tramite il servizio di identità.
        </Text>
        <RadioButton.Group
          onValueChange={(value) =>
            setDeclaredAgeCategory(value as DeclaredAgeCategory)
          }
          value={declaredAgeCategory ?? ''}
        >
          <RadioButton.Item label="Meno di 14 anni" value="UNDER_14" />
          <RadioButton.Item label="Da 14 a 17 anni" value="MINOR" />
          <RadioButton.Item label="18 anni o più" value="ADULT" />
        </RadioButton.Group>
        <Checkbox.Item
          label="Ho letto le informazioni e accetto l’informativa indicata."
          status={consentAccepted ? 'checked' : 'unchecked'}
          onPress={() => setConsentAccepted((accepted) => !accepted)}
        />
      </View>
      {declaredAgeCategory === 'UNDER_14' ? (
        <StatusBanner
          title="Informazioni per chi ha meno di 14 anni"
          message="Non puoi registrarti o avviare un accesso ospite. Per informazioni sul benessere online, consulta il Telefono Azzurro su azzurro.it o i servizi per i minorenni del tuo territorio."
        />
      ) : (
        <View style={styles.actions}>
          <AppButton
            disabled={
              busy || !declaredAgeCategory || !consentAccepted || !noticeVersion
            }
            onPress={() => void beginAuthentication('SPID')}
          >
            Continua con SPID (simulazione)
          </AppButton>
          <AppButton
            kind="secondary"
            disabled={
              busy || !declaredAgeCategory || !consentAccepted || !noticeVersion
            }
            onPress={() => void beginAuthentication('CIE')}
          >
            Continua con CIE (simulazione)
          </AppButton>
          {challengeId ? (
            <AppButton
              disabled={busy}
              onPress={() => void requestParentAuthorization()}
            >
              Verifica autorizzazione genitore/tutore
            </AppButton>
          ) : null}
        </View>
      )}
      {visibleMessage ? (
        <StatusBanner
          title={
            visibleMessageTone === 'error'
              ? 'Accesso non completato'
              : 'Stato accesso'
          }
          message={visibleMessage}
          tone={visibleMessageTone}
        />
      ) : null}
      {!noticeVersion && isPagesLoopback() ? (
        <AppButton
          kind="secondary"
          disabled={busy}
          onPress={() => setInformationRetry((attempt) => attempt + 1)}
        >
          Riprova il collegamento al servizio locale
        </AppButton>
      ) : null}
      <Portal>
        <Dialog
          visible={registeredRole !== undefined}
          dismissable={false}
          dismissableBackButton={false}
        >
          <Dialog.Title>Registrazione completata</Dialog.Title>
          <Dialog.Content>
            <Text>
              La registrazione è riuscita. Puoi accedere alla tua area
              personale.
            </Text>
          </Dialog.Content>
          <Dialog.Actions>
            <AppButton
              onPress={() => {
                if (registeredRole !== undefined) {
                  setRegisteredRole(undefined);
                  routeForRole(registeredRole);
                }
              }}
            >
              Accedi all’area personale
            </AppButton>
          </Dialog.Actions>
        </Dialog>
        <Dialog
          visible={parentalFailure !== undefined}
          dismissable={false}
          dismissableBackButton={false}
        >
          <Dialog.Title>Registrazione non completata</Dialog.Title>
          <Dialog.Content>
            <Text>{parentalFailure}</Text>
          </Dialog.Content>
          <Dialog.Actions>
            <AppButton
              onPress={() => {
                setParentalFailure(undefined);
                router.replace('/');
              }}
            >
              Torna alla pagina iniziale
            </AppButton>
          </Dialog.Actions>
        </Dialog>
      </Portal>
      <Link href="/" asChild>
        <AppButton kind="secondary">Pagina iniziale</AppButton>
      </Link>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  content: {
    width: '100%',
    maxWidth: 760,
    alignSelf: 'center',
    padding: foundations.space.l,
    gap: foundations.space.l,
  },
  title: { color: colors.text },
  questionnaire: {
    gap: foundations.space.s,
    padding: foundations.space.m,
    borderRadius: foundations.radius.card,
    backgroundColor: colors.surface,
  },
  sectionTitle: { color: colors.text },
  copy: { color: colors.text },
  actions: { gap: foundations.space.s },
});
