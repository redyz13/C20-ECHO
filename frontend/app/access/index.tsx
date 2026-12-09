import Constants from 'expo-constants';
import { Link, router } from 'expo-router';
import { useEffect, useRef, useState } from 'react';
import { StyleSheet, View } from 'react-native';
import { useViewportWidth } from '../../src/design/useViewportWidth';
import { Checkbox, Dialog, Portal, Text, TextInput } from 'react-native-paper';
import { InformationNotice } from '../../components/access/InformationNotice';
import { PublicLayout } from '../../components/layouts/PublicLayout';
import {
  PageHeading,
  SectionHeading,
  layoutStyles,
} from '../../components/layouts/AppPage';
import { AppCard } from '../../components/ui/AppCard';
import { AppButton } from '../../components/ui/AppButton';
import { ChoiceGroup, ChoiceRow } from '../../components/ui/ChoiceList';
import { LoadingState } from '../../components/ui/LoadingState';
import { StatusBanner } from '../../components/ui/StatusBanner';
import { getApiErrorCode, getRestClient } from '../../src/api/client';
import {
  admitGuest,
  getAccessInformation,
  requestParentalAuthorization,
  startOrdinaryAccess,
} from '../../src/generated/sdk.gen';
import type {
  AccessOutcome,
  GuestAdmissionRequest,
  OrdinaryAccessRequest,
} from '../../src/generated/types.gen';
import { colors, foundations } from '../../src/design/theme';
import {
  admissionIdempotencyKey,
  clearAdmissionIdempotencyKey,
} from '../../src/auth/sapInstallation';

type DeclaredAgeCategory = OrdinaryAccessRequest['declaredAgeCategory'];
type AdultDemoIdentity = Exclude<
  NonNullable<OrdinaryAccessRequest['demoIdentity']>,
  'CALLER_MINOR' | 'CALLER_MINOR_2'
>;
type MinorDemoIdentity = 'CALLER_MINOR' | 'CALLER_MINOR_2';

const ages: Record<DeclaredAgeCategory, string> = {
  UNDER_14: 'Meno di 14 anni',
  MINOR: 'Da 14 a 17 anni',
  ADULT: '18 anni o più',
};

const adultIdentities: {
  label: string;
  options: { value: AdultDemoIdentity; label: string }[];
}[] = [
  {
    label: 'Caller',
    options: [
      { value: 'CALLER_ADULT', label: 'Caller maggiorenne' },
      { value: 'CALLER_ADULT_2', label: 'Caller maggiorenne 2' },
    ],
  },
  {
    label: 'Operatori Helper',
    options: [
      { value: 'HELPER_ADULT', label: 'Helper' },
      { value: 'HELPER_ADULT_2', label: 'Helper 2 · Ansia adulti' },
      { value: 'HELPER_ADULT_3', label: 'Helper 3 · Solitudine' },
    ],
  },
  {
    label: 'Supervisione',
    options: [
      { value: 'SUPERVISOR_ADULT', label: 'Supervisor' },
      { value: 'SUPERVISOR_ADULT_2', label: 'Supervisor 2' },
    ],
  },
];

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
  const width = useViewportWidth();
  const wide = width >= foundations.breakpoints.expanded;
  const apiConfigured = hasApiEndpoint();
  const [declaredAgeCategory, setDeclaredAgeCategory] =
    useState<DeclaredAgeCategory | null>(null);
  const [choosingAge, setChoosingAge] = useState(true);
  const [consentAccepted, setConsentAccepted] = useState(false);
  const [entityCode, setEntityCode] = useState('');
  const [demoIdentitiesEnabled, setDemoIdentitiesEnabled] = useState(false);
  const [adultDemoIdentity, setAdultDemoIdentity] =
    useState<AdultDemoIdentity>('CALLER_ADULT');
  const [minorDemoIdentity, setMinorDemoIdentity] =
    useState<MinorDemoIdentity>('CALLER_MINOR');
  const [parentInvolvementProblematic, setParentInvolvementProblematic] =
    useState(false);
  const [noticeVersion, setNoticeVersion] = useState<string>();
  const [informationRetry, setInformationRetry] = useState(0);
  const [challengeId, setChallengeId] = useState<string>();
  const [busy, setBusy] = useState<'identity' | 'parental' | 'guest'>();
  const [registeredRole, setRegisteredRole] =
    useState<NonNullable<AccessOutcome['session']>['role']>();
  const submitting = useRef(false);
  const mounted = useRef(false);
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);
  const minor = !choosingAge && declaredAgeCategory === 'MINOR';
  const guest = minor && parentInvolvementProblematic;
  const underage = !choosingAge && declaredAgeCategory === 'UNDER_14';
  const ordinary = Boolean(
    !choosingAge && declaredAgeCategory && !underage && !guest,
  );
  const editing = !busy && !registeredRole;
  const partnerCodeNeeded =
    declaredAgeCategory === 'ADULT' &&
    (!demoIdentitiesEnabled || !adultDemoIdentity.startsWith('CALLER'));

  function clearProgress() {
    setChallengeId(undefined);
    setMessage(undefined);
    setParentalFailure(undefined);
  }

  function changeAge(value: DeclaredAgeCategory) {
    if (submitting.current || !editing) return;
    clearProgress();
    setParentInvolvementProblematic(false);
    setEntityCode('');
    setDeclaredAgeCategory(value);
    setChoosingAge(false);
    if (value === 'UNDER_14') setConsentAccepted(false);
  }

  function changeMinorPath() {
    if (submitting.current || !editing) return;
    clearProgress();
    setParentInvolvementProblematic((previous) => !previous);
  }

  function startOperation(operation: 'identity' | 'parental' | 'guest') {
    if (submitting.current) return false;
    submitting.current = true;
    setBusy(operation);
    setMessage(undefined);
    return true;
  }

  function finishOperation() {
    submitting.current = false;
    if (mounted.current) setBusy(undefined);
  }
  const [parentalFailure, setParentalFailure] = useState<string>();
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
        if (active) {
          setNoticeVersion(data.noticeVersion);
          setDemoIdentitiesEnabled(data.demoIdentitiesEnabled === true);
        }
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
    if (
      !declaredAgeCategory ||
      !ordinary ||
      challengeId ||
      !consentAccepted ||
      !noticeVersion ||
      !editing
    )
      return;
    const client = getRestClient();
    if (!client) {
      setMessage(
        'Il servizio di accesso non è configurato in questo ambiente.',
      );
      setMessageTone('error');
      return;
    }
    if (!startOperation('identity')) return;
    try {
      const request: OrdinaryAccessRequest = {
        declaredAgeCategory,
        consentAccepted: true,
        consentVersion: noticeVersion,
        authenticationMethod,
        ...(demoIdentitiesEnabled
          ? {
              demoIdentity:
                declaredAgeCategory === 'MINOR'
                  ? minorDemoIdentity
                  : adultDemoIdentity,
            }
          : {}),
        ...(partnerCodeNeeded && entityCode.trim()
          ? { entityCode: entityCode.trim() }
          : {}),
      };
      const { data } = await startOrdinaryAccess({
        client,
        body: request,
        throwOnError: true,
      });
      if (mounted.current) completeAccess(data, 'identity');
    } catch {
      if (!mounted.current) return;
      setMessage(
        isPagesLoopback()
          ? 'Il browser non consente l’accesso al servizio locale. Abilita l’autorizzazione alla rete locale per questo sito tramite le normali impostazioni del browser, poi riprova. Non disattivare le protezioni del browser.'
          : 'Autenticazione SPID/CIE non riuscita o annullata. Non è stata aperta una sessione; puoi riprovare.',
      );
      setMessageTone('error');
    } finally {
      finishOperation();
    }
  }

  async function requestParentAuthorization() {
    const client = getRestClient();
    if (
      !client ||
      !challengeId ||
      !ordinary ||
      !minor ||
      !editing ||
      !startOperation('parental')
    )
      return;
    try {
      const { data } = await requestParentalAuthorization({
        client,
        body: { accessChallengeId: challengeId },
        throwOnError: true,
      });
      if (mounted.current) completeAccess(data, 'parental');
    } catch {
      if (!mounted.current) return;
      setChallengeId(undefined);
      setMessage(
        'Non è stato possibile verificare l’autorizzazione. La richiesta non apre una sessione al genitore.',
      );
      setMessageTone('error');
    } finally {
      finishOperation();
    }
  }

  async function beginSapAdmission() {
    if (!guest || !editing || !consentAccepted || !noticeVersion) {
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
    if (!startOperation('guest')) return;
    try {
      const request: GuestAdmissionRequest = {
        declaredAgeCategory: 'AGE_14_TO_17',
        parentInvolvementProblematic: true,
        consentAccepted: true,
        consentVersion: noticeVersion,
      };
      const { data } = await admitGuest({
        client,
        body: request,
        headers: { 'Idempotency-Key': await admissionIdempotencyKey() },
        throwOnError: true,
      });
      if (
        data.status !== 'ADMITTED' ||
        data.session.mode !== 'SAP_GUEST' ||
        data.session.role !== 'CALLER'
      ) {
        throw new Error('SAP admission response was invalid');
      }
      await clearAdmissionIdempotencyKey();
      if (mounted.current) router.replace('/guest/');
    } catch (error) {
      if (!mounted.current) return;
      const code = getApiErrorCode(error);
      setMessage(
        code === 'SAP_QUOTA_EXCEEDED'
          ? 'Il limite di utilizzo del percorso ospite è stato raggiunto. Non è stata aperta una nuova sessione.'
          : code === 'SAP_ADMISSION_BINDING_CONFLICT'
            ? 'Il tentativo precedente è associato a un’installazione non disponibile. Non è stata aperta una nuova sessione.'
            : code === 'SAP_INSTALLATION_INVALID' ||
                code === 'SAP_ACCESS_DENIED'
              ? 'Non è stato possibile autorizzare il percorso ospite con queste informazioni.'
              : 'Non è stato possibile completare l’accesso ospite. Puoi riprovare.',
      );
      setMessageTone('error');
    } finally {
      finishOperation();
    }
  }

  const formLocked = !editing;
  const canContinue = consentAccepted && Boolean(noticeVersion);

  return (
    <PublicLayout
      section="access"
      style={styles.content}
      navigationLocked={formLocked}
    >
      <PageHeading title="Prima di accedere" />
      <View style={[styles.layout, wide && styles.wide]}>
        {wide ? (
          <View style={styles.information}>
            <InformationNotice
              accessFlow
              accessPath={
                guest ? 'guest' : minor && !challengeId ? 'minor' : 'general'
              }
            />
          </View>
        ) : null}
        <View style={[styles.form, !wide && styles.compactForm]}>
          <AppCard contentStyle={styles.questionnaire}>
            {choosingAge ? (
              <View style={styles.section}>
                <SectionHeading title="Quanti anni hai?" />
                <ChoiceGroup<DeclaredAgeCategory>
                  label="Fascia d’età"
                  value=""
                  onChange={changeAge}
                >
                  {Object.entries(ages).map(([value, label]) => (
                    <ChoiceRow
                      key={value}
                      label={label}
                      value={value}
                      disabled={formLocked}
                    />
                  ))}
                </ChoiceGroup>
              </View>
            ) : declaredAgeCategory ? (
              <View style={styles.ageSummary}>
                <Text variant="titleSmall">{ages[declaredAgeCategory]}</Text>
                <AppButton
                  kind="text"
                  size="compact"
                  disabled={formLocked}
                  onPress={() => {
                    clearProgress();
                    setChoosingAge(true);
                  }}
                >
                  Cambia fascia d’età
                </AppButton>
              </View>
            ) : null}
            {minor ? (
              <Checkbox.Item
                label="Coinvolgere un genitore o tutore non è possibile o mi mette a disagio."
                position="leading"
                status={guest ? 'checked' : 'unchecked'}
                disabled={formLocked}
                onPress={changeMinorPath}
                style={styles.checkbox}
                labelStyle={styles.checkboxLabel}
              />
            ) : null}
            {underage ? (
              <StatusBanner
                title="Informazioni per chi ha meno di 14 anni"
                message="E.C.H.O. è riservato a chi ha almeno 14 anni. Per informazioni sul benessere online, consulta il Telefono Azzurro su azzurro.it o i servizi per i minorenni del tuo territorio."
              />
            ) : null}
            {challengeId ? (
              <View style={styles.section}>
                <SectionHeading title="Autorizzazione di un genitore o tutore" />
                <Text>
                  Per continuare con l’accesso ordinario serve la sua
                  autorizzazione. Il genitore o tutore non accede alla tua area
                  personale.
                </Text>
                <View style={layoutStyles.actions}>
                  <AppButton
                    loading={busy === 'parental'}
                    onPress={() => void requestParentAuthorization()}
                  >
                    Verifica autorizzazione genitore/tutore
                  </AppButton>
                  <AppButton
                    kind="text"
                    disabled={formLocked}
                    onPress={clearProgress}
                  >
                    Torna alla scelta
                  </AppButton>
                </View>
              </View>
            ) : ordinary || guest ? (
              <View style={styles.section}>
                <SectionHeading
                  title={
                    guest ? 'Accesso come ospite' : 'Accesso con SPID o CIE'
                  }
                />
                {guest ? (
                  <Text style={layoutStyles.muted}>
                    Puoi chiedere ascolto con uno pseudonimo. Gli accessi ospite
                    sono limitati per browser o installazione dell’app.
                  </Text>
                ) : (
                  <>
                    <Text style={layoutStyles.muted}>
                      L’identità digitale viene verificata in modalità simulata.
                    </Text>
                    {demoIdentitiesEnabled ? (
                      <View style={styles.section}>
                        <Text accessibilityRole="header" variant="titleSmall">
                          Identità per la demo
                        </Text>
                        {minor ? (
                          <ChoiceGroup<MinorDemoIdentity>
                            label="Identità minorenne"
                            value={minorDemoIdentity}
                            onChange={setMinorDemoIdentity}
                          >
                            <ChoiceRow
                              label="Caller minorenne 1"
                              value="CALLER_MINOR"
                              disabled={formLocked}
                            />
                            <ChoiceRow
                              label="Caller minorenne 2"
                              value="CALLER_MINOR_2"
                              disabled={formLocked}
                            />
                          </ChoiceGroup>
                        ) : (
                          <ChoiceGroup<AdultDemoIdentity>
                            label="Identità maggiorenne"
                            value={adultDemoIdentity}
                            onChange={(value) => {
                              setAdultDemoIdentity(value);
                              setEntityCode('');
                            }}
                            style={styles.identityGroups}
                          >
                            {adultIdentities.map((group) => (
                              <View
                                key={group.label}
                                style={styles.identityGroup}
                              >
                                <Text
                                  accessibilityRole="header"
                                  variant="labelMedium"
                                  style={layoutStyles.muted}
                                >
                                  {group.label}
                                </Text>
                                {group.options.map((option) => (
                                  <ChoiceRow
                                    key={option.value}
                                    {...option}
                                    disabled={formLocked}
                                  />
                                ))}
                              </View>
                            ))}
                          </ChoiceGroup>
                        )}
                      </View>
                    ) : null}
                    {partnerCodeNeeded ? (
                      <View style={styles.section}>
                        <TextInput
                          mode="outlined"
                          label="Codice ente partner"
                          value={entityCode}
                          onChangeText={setEntityCode}
                          autoCapitalize="characters"
                          maxLength={40}
                          accessibilityLabel="Codice ente partner"
                          editable={!formLocked}
                        />
                        <Text variant="bodySmall" style={layoutStyles.muted}>
                          {demoIdentitiesEnabled
                            ? 'Per la demo usa ECHO-PARTNER.'
                            : 'Per Helper e Supervisor, inserisci il codice ricevuto dal tuo ente.'}
                        </Text>
                      </View>
                    ) : null}
                  </>
                )}
                {!wide ? (
                  <View style={styles.inlineNotice}>
                    <InformationNotice accessFlow />
                  </View>
                ) : null}
                <Checkbox.Item
                  label="Ho letto le informazioni e accetto l’informativa indicata."
                  position="leading"
                  status={consentAccepted ? 'checked' : 'unchecked'}
                  onPress={() => setConsentAccepted((accepted) => !accepted)}
                  disabled={formLocked}
                  style={styles.checkbox}
                  labelStyle={styles.checkboxLabel}
                />
                {busy === 'identity' ? (
                  <LoadingState label="Verifica dell’identità in corso" />
                ) : (
                  <View style={layoutStyles.actions}>
                    {guest ? (
                      <AppButton
                        disabled={!canContinue}
                        loading={busy === 'guest'}
                        onPress={() => void beginSapAdmission()}
                      >
                        Continua in modalità ospite
                      </AppButton>
                    ) : (
                      <>
                        <AppButton
                          accessibilityLabel="Continua con SPID (simulazione)"
                          disabled={!canContinue || formLocked}
                          onPress={() => void beginAuthentication('SPID')}
                        >
                          Continua con SPID
                        </AppButton>
                        <AppButton
                          accessibilityLabel="Continua con CIE (simulazione)"
                          kind="secondary"
                          disabled={!canContinue || formLocked}
                          onPress={() => void beginAuthentication('CIE')}
                        >
                          Continua con CIE
                        </AppButton>
                      </>
                    )}
                  </View>
                )}
              </View>
            ) : null}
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
            {!noticeVersion && visibleMessage ? (
              <AppButton
                kind="secondary"
                disabled={formLocked}
                onPress={() => {
                  setMessage(undefined);
                  setInformationRetry((attempt) => attempt + 1);
                }}
              >
                Riprova il collegamento al servizio locale
              </AppButton>
            ) : null}
          </AppCard>
          {!formLocked ? (
            <Link href="/" asChild>
              <AppButton kind="text">Pagina iniziale</AppButton>
            </Link>
          ) : null}
        </View>
      </View>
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
    </PublicLayout>
  );
}

const styles = StyleSheet.create({
  content: {
    maxWidth: 1110,
    paddingVertical: foundations.space.xxl,
    gap: foundations.space.l,
  },
  layout: { gap: foundations.space.l },
  wide: {
    flexDirection: 'row-reverse',
    alignItems: 'flex-start',
    gap: foundations.space.xl,
  },
  information: {
    flexBasis: 274,
    flexShrink: 1,
    minWidth: 0,
    padding: foundations.space.l,
    backgroundColor: colors.tint,
    borderRadius: foundations.radius.card,
  },
  form: {
    flexGrow: 1,
    flexShrink: 1,
    flexBasis: 0,
    minWidth: 0,
    gap: foundations.space.s,
  },
  compactForm: { flexBasis: 'auto' },
  ageSummary: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'center',
    justifyContent: 'space-between',
    borderBottomWidth: 1,
    borderColor: colors.hairline,
  },
  inlineNotice: {
    backgroundColor: colors.softSurface,
    padding: foundations.space.m,
    borderRadius: foundations.radius.input,
    marginTop: foundations.space.s,
  },
  questionnaire: { gap: foundations.space.l },
  section: { gap: foundations.space.s },
  identityGroups: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: foundations.space.m,
  },
  identityGroup: { flexGrow: 1, flexBasis: 150, minWidth: 0 },
  checkbox: {
    paddingHorizontal: 0,
    paddingVertical: foundations.space.s,
    minHeight: 48,
  },
  checkboxLabel: { textAlign: 'left', marginLeft: foundations.space.s },
});
