import { Link } from 'expo-router';
import { useCallback, useEffect, useRef, useState } from 'react';
import { Pressable, StyleSheet, useWindowDimensions, View } from 'react-native';
import { Checkbox, Dialog, Portal, Text } from 'react-native-paper';
import {
  AppPage,
  PageHeading,
  layoutStyles,
} from '../../../components/layouts/AppPage';
import { AppCard } from '../../../components/ui/AppCard';
import { AppButton } from '../../../components/ui/AppButton';
import { AppField } from '../../../components/ui/AppField';
import { ChoiceGroup, ChoiceRow } from '../../../components/ui/ChoiceList';
import { IconBadge } from '../../../components/ui/IconBadge';
import { EmptyState } from '../../../components/ui/EmptyState';
import { LoadingState } from '../../../components/ui/LoadingState';
import { StatusBanner } from '../../../components/ui/StatusBanner';
import { getRestClient } from '../../../src/api/client';
import { readSessionCredential } from '../../../src/auth/session';
import {
  getHelperQualifications,
  listEligibleHelpers,
  updateHelperQualifications,
  verifyHelperQualification,
} from '../../../src/generated/sdk.gen';
import type {
  HelperProfile,
  Qualification,
} from '../../../src/generated/types.gen';
import { colors, foundations } from '../../../src/design/theme';
import { serviceThemes, themeLabel } from '../../../src/design/themeLabels';

type Editor = {
  kind: 'assign' | 'eligibility' | 'remove';
  code: string;
  acceptsMinors: boolean;
};
type Outcome = {
  tone: 'success' | 'information' | 'error';
  title: string;
  message: string;
};

async function supervisorClient() {
  const client = getRestClient(await readSessionCredential());
  if (!client) throw new Error('Helper API unavailable');
  return client;
}

function qualificationStatus(item: Qualification) {
  if (!item.active) return 'Non assegnata';
  return item.partnerVerified ? 'Verificata dal partner' : 'Da verificare';
}

export default function HelperManagement() {
  const { width } = useWindowDimensions();
  const wide = width >= 1050;
  const [helpers, setHelpers] = useState<HelperProfile[]>();
  const [helperId, setHelperId] = useState<string>();
  const [editor, setEditor] = useState<Editor>();
  const [outcome, setOutcome] = useState<Outcome>();
  const [busy, setBusy] = useState(false);
  const [loadError, setLoadError] = useState(false);
  const [refresh, setRefresh] = useState(0);
  const running = useRef(false);

  const load = useCallback(async () => {
    const { data } = await listEligibleHelpers({
      client: await supervisorClient(),
      throwOnError: true,
    });
    return data.items;
  }, []);

  useEffect(() => {
    let active = true;
    void load()
      .then((items) => {
        if (active) setHelpers(items);
      })
      .catch(() => {
        if (active) setLoadError(true);
      });
    return () => {
      active = false;
    };
  }, [load, refresh]);

  const selected =
    helpers?.find((helper) => helper.helperId === helperId) ??
    (wide ? helpers?.[0] : undefined);
  const qualifications = selected?.qualifications.items ?? [];
  const available = [
    ...new Set([...serviceThemes, ...qualifications.map((item) => item.code)]),
  ].filter(
    (code) => !qualifications.some((item) => item.code === code && item.active),
  );
  const activeQualifications = qualifications.filter((item) => item.active);
  const [partnerCode, setPartnerCode] = useState('');
  const partnerIdentifier = editor?.code === 'partner:identifier';
  const chosenCode = partnerIdentifier
    ? partnerCode.trim()
    : (editor?.code ?? '');
  const alreadyAssigned =
    editor?.kind === 'assign' &&
    activeQualifications.some((item) => item.code === chosenCode);
  const validCode =
    /^[A-Za-z0-9_-]{1,40}$/.test(chosenCode) && !alreadyAssigned;

  function choose(id: string | undefined) {
    if (running.current) return;
    setOutcome(undefined);
    setHelperId(id);
  }

  function openEditor(next: Editor) {
    setPartnerCode('');
    setOutcome(undefined);
    setEditor(next);
  }

  async function mutate(code: string, operation?: Editor) {
    if (!selected || running.current) return;
    running.current = true;
    setBusy(true);
    setOutcome(undefined);
    const helper = selected;
    try {
      const client = await supervisorClient();
      if (operation) {
        const { data } = await updateHelperQualifications({
          client,
          path: { helperId: helper.helperId },
          body: {
            items: [
              {
                code,
                active: operation.kind !== 'remove',
                acceptsMinorCallers: operation.acceptsMinors,
              },
            ],
          },
          throwOnError: true,
        });
        const items = data.items;
        setHelpers((current) =>
          current?.map((row) =>
            row.helperId === helper.helperId
              ? {
                  ...row,
                  qualifications: data,
                  acceptsMinorCallers: items.some(
                    (item) =>
                      item.active &&
                      item.partnerVerified &&
                      item.acceptsMinorCallers,
                  ),
                }
              : row,
          ),
        );
        setOutcome({
          tone: 'success',
          title:
            operation.kind === 'remove'
              ? 'Qualifica rimossa'
              : operation.kind === 'assign'
                ? 'Qualifica assegnata'
                : 'Idoneità aggiornata',
          message: themeLabel(code),
        });
      } else {
        const { data } = await verifyHelperQualification({
          client,
          path: { helperId: helper.helperId },
          body: { qualificationCode: code },
          throwOnError: true,
        });
        setOutcome(
          data.status === 'VERIFIED'
            ? {
                tone: 'success',
                title: 'Qualifica verificata',
                message: themeLabel(code),
              }
            : {
                tone: 'information',
                title: 'Qualifica non verificata',
                message: 'Il partner non ha confermato il percorso formativo.',
              },
        );
        if (data.status === 'VERIFIED') {
          const { data: updated } = await getHelperQualifications({
            client,
            path: { helperId: helper.helperId },
            throwOnError: true,
          });
          setHelpers((current) =>
            current?.map((row) =>
              row.helperId === helper.helperId
                ? {
                    ...row,
                    qualifications: updated,
                    acceptsMinorCallers: updated.items.some(
                      (item) =>
                        item.active &&
                        item.partnerVerified &&
                        item.acceptsMinorCallers,
                    ),
                  }
                : row,
            ),
          );
        }
      }
      setEditor(undefined);
    } catch {
      setOutcome({
        tone: 'error',
        title: 'Operazione non completata',
        message: 'Controlla lo stato della qualifica e riprova.',
      });
    } finally {
      running.current = false;
      setBusy(false);
    }
  }

  return (
    <AppPage>
      <PageHeading title="Gestione Helper" />
      {loadError ? (
        <AppCard>
          <StatusBanner
            title="Elenco non disponibile"
            message="Non è stato possibile recuperare gli Helper del tuo ente."
            tone="error"
          />
          <AppButton
            kind="secondary"
            onPress={() => {
              setLoadError(false);
              setRefresh((value) => value + 1);
            }}
          >
            Riprova
          </AppButton>
        </AppCard>
      ) : !helpers ? (
        <LoadingState label="Caricamento Helper" />
      ) : helpers.length === 0 ? (
        <AppCard>
          <EmptyState title="Nessun Helper disponibile" />
        </AppCard>
      ) : (
        <View style={wide ? styles.workspace : layoutStyles.stack}>
          {wide || !selected ? (
            <View style={wide ? styles.directory : styles.full}>
              <AppCard contentStyle={styles.list}>
                <Text
                  accessibilityRole="header"
                  variant="titleMedium"
                  style={styles.listHeading}
                >
                  Helper dell’ente
                </Text>
                {helpers.map((helper) => {
                  const current = helper.helperId === selected?.helperId;
                  const activeCount = helper.qualifications.items.filter(
                    (item) => item.active,
                  ).length;
                  return (
                    <Pressable
                      key={helper.helperId}
                      accessibilityRole="button"
                      accessibilityLabel={`Qualifiche · ${helper.displayNickname}`}
                      accessibilityState={{ selected: current, disabled: busy }}
                      disabled={busy}
                      onPress={() => choose(helper.helperId)}
                      style={[styles.person, current && styles.selected]}
                    >
                      <IconBadge icon="account-outline" size={34} />
                      <View style={styles.grow}>
                        <Text variant="titleSmall">
                          {helper.displayNickname}
                        </Text>
                        <Text variant="bodySmall" style={layoutStyles.muted}>
                          {activeCount}{' '}
                          {activeCount === 1
                            ? 'qualifica attiva'
                            : 'qualifiche attive'}
                        </Text>
                      </View>
                    </Pressable>
                  );
                })}
              </AppCard>
            </View>
          ) : null}
          {selected ? (
            <View style={styles.detail}>
              {!wide ? (
                <AppButton
                  kind="text"
                  icon="arrow-left"
                  disabled={busy}
                  onPress={() => choose(undefined)}
                >
                  Elenco Helper
                </AppButton>
              ) : null}
              <AppCard contentStyle={styles.detailContent}>
                <View style={styles.personHeader}>
                  <View style={styles.personIdentity}>
                    <IconBadge icon="account-outline" />
                    <View style={styles.grow}>
                      <Text accessibilityRole="header" variant="headlineSmall">
                        {selected.displayNickname}
                      </Text>
                      <Text style={layoutStyles.muted}>
                        {selected.givenName} {selected.familyName}
                      </Text>
                    </View>
                  </View>
                  <Link
                    href={{
                      pathname: '/supervisor/helper-management/show-phone',
                      params: { helperId: selected.helperId },
                    }}
                    asChild
                  >
                    <AppButton
                      kind="text"
                      size="compact"
                      icon="phone-outline"
                      disabled={busy}
                    >
                      Contatto autorizzato
                    </AppButton>
                  </Link>
                </View>
                <View style={styles.heading}>
                  <View style={styles.grow}>
                    <Text accessibilityRole="header" variant="titleMedium">
                      Qualifiche
                    </Text>
                    <Text variant="bodySmall" style={layoutStyles.muted}>
                      Il matching usa le qualifiche attive e verificate.
                    </Text>
                  </View>
                  <AppButton
                    size="compact"
                    icon="plus"
                    onPress={() =>
                      openEditor({
                        kind: 'assign',
                        code: '',
                        acceptsMinors: false,
                      })
                    }
                    disabled={busy}
                  >
                    Assegna qualifica
                  </AppButton>
                </View>
                {outcome && !editor ? <StatusBanner {...outcome} /> : null}
                {qualifications.length === 0 ? (
                  <EmptyState title="Nessuna qualifica registrata" />
                ) : null}
                {qualifications.map((item) => (
                  <View key={item.code} style={styles.qualification}>
                    <View style={styles.grow}>
                      <Text variant="titleSmall">{themeLabel(item.code)}</Text>
                      <Text
                        variant="bodySmall"
                        style={
                          item.active && item.partnerVerified
                            ? styles.success
                            : layoutStyles.muted
                        }
                      >
                        {qualificationStatus(item)}
                      </Text>
                      {item.active ? (
                        <Text variant="bodySmall" style={layoutStyles.muted}>
                          {item.acceptsMinorCallers
                            ? 'Ascolto dei minorenni abilitato'
                            : 'Solo maggiorenni'}
                        </Text>
                      ) : null}
                    </View>
                    <View style={layoutStyles.actions}>
                      {item.active ? (
                        <>
                          <AppButton
                            kind="text"
                            size="compact"
                            disabled={busy}
                            accessibilityLabel={`Modifica idoneità · ${themeLabel(item.code)}`}
                            onPress={() =>
                              openEditor({
                                kind: 'eligibility',
                                code: item.code,
                                acceptsMinors: item.acceptsMinorCallers,
                              })
                            }
                          >
                            Idoneità
                          </AppButton>
                          <AppButton
                            kind="destructive"
                            size="compact"
                            disabled={busy}
                            accessibilityLabel={`Rimuovi qualifica · ${themeLabel(item.code)}`}
                            onPress={() =>
                              openEditor({
                                kind: 'remove',
                                code: item.code,
                                acceptsMinors: item.acceptsMinorCallers,
                              })
                            }
                          >
                            Rimuovi
                          </AppButton>
                        </>
                      ) : null}
                      <AppButton
                        kind="secondary"
                        size="compact"
                        disabled={busy}
                        accessibilityLabel={`Verifica con il partner · ${themeLabel(item.code)}`}
                        onPress={() => void mutate(item.code)}
                      >
                        {item.active && item.partnerVerified
                          ? 'Riverifica'
                          : 'Verifica con il partner'}
                      </AppButton>
                    </View>
                  </View>
                ))}
              </AppCard>
            </View>
          ) : null}
        </View>
      )}
      <Portal>
        <Dialog
          visible={Boolean(editor)}
          dismissable={!busy}
          onDismiss={() => {
            if (!busy) setEditor(undefined);
          }}
          style={styles.dialog}
        >
          <Dialog.Title>
            {editor?.kind === 'assign'
              ? 'Assegna una qualifica'
              : editor?.kind === 'eligibility'
                ? 'Idoneità all’ascolto'
                : 'Rimuovi qualifica'}
          </Dialog.Title>
          {editor ? (
            <Dialog.Content style={styles.dialogContent}>
              <Text>
                {selected?.displayNickname}
                {editor.kind === 'assign'
                  ? ''
                  : ` · ${themeLabel(editor.code)}`}
              </Text>
              {editor.kind === 'assign' ? (
                <>
                  <ChoiceGroup
                    label="Qualifiche disponibili"
                    value={editor.code}
                    onChange={(code) => setEditor({ ...editor, code })}
                  >
                    {available.map((code) => (
                      <ChoiceRow
                        key={code}
                        value={code}
                        label={themeLabel(code)}
                        disabled={busy}
                      />
                    ))}
                    <ChoiceRow
                      value="partner:identifier"
                      label="Usa un identificativo fornito dall’ente"
                      disabled={busy}
                    />
                  </ChoiceGroup>
                  {partnerIdentifier ? (
                    <AppField
                      label="Identificativo dell’ente"
                      value={partnerCode}
                      onChangeText={setPartnerCode}
                      editable={!busy}
                      maxLength={40}
                      error={
                        partnerCode && !validCode
                          ? 'Usa lettere, numeri, trattini o underscore e scegli un identificativo non ancora assegnato.'
                          : undefined
                      }
                    />
                  ) : null}
                </>
              ) : null}
              {editor.kind === 'remove' ? (
                <Text style={layoutStyles.muted}>
                  L’Helper perderà l’idoneità per questa qualifica.
                </Text>
              ) : (
                <Checkbox.Item
                  label="Abilita l’ascolto dei minorenni"
                  position="leading"
                  status={editor.acceptsMinors ? 'checked' : 'unchecked'}
                  disabled={busy}
                  onPress={() =>
                    setEditor({
                      ...editor,
                      acceptsMinors: !editor.acceptsMinors,
                    })
                  }
                  style={styles.checkbox}
                  labelStyle={styles.checkboxLabel}
                />
              )}
              {outcome ? <StatusBanner {...outcome} /> : null}
            </Dialog.Content>
          ) : null}
          <Dialog.Actions style={styles.dialogActions}>
            <AppButton
              kind="text"
              disabled={busy}
              onPress={() => setEditor(undefined)}
            >
              Annulla
            </AppButton>
            {editor ? (
              <AppButton
                kind={editor.kind === 'remove' ? 'critical' : 'primary'}
                loading={busy}
                disabled={!validCode}
                onPress={() => void mutate(chosenCode, editor)}
              >
                {editor.kind === 'remove'
                  ? 'Rimuovi qualifica'
                  : editor.kind === 'assign'
                    ? 'Assegna'
                    : 'Salva idoneità'}
              </AppButton>
            ) : null}
          </Dialog.Actions>
        </Dialog>
      </Portal>
    </AppPage>
  );
}

const styles = StyleSheet.create({
  workspace: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: foundations.space.l,
  },
  directory: { width: '29%', minWidth: 220, maxWidth: 300 },
  full: { width: '100%' },
  list: { padding: 0, gap: 0, overflow: 'hidden' },
  listHeading: { padding: foundations.space.l },
  person: {
    minHeight: 62,
    paddingHorizontal: foundations.space.m,
    paddingVertical: foundations.space.s,
    borderTopWidth: 1,
    borderColor: colors.hairline,
    flexDirection: 'row',
    alignItems: 'center',
    gap: foundations.space.s,
  },
  selected: {
    backgroundColor: colors.tint,
    borderLeftWidth: 3,
    borderLeftColor: colors.primary,
  },
  grow: { flexGrow: 1, flexShrink: 1, minWidth: 0, gap: foundations.space.xs },
  detail: { flex: 1, minWidth: 0, gap: foundations.space.s },
  detailContent: { gap: foundations.space.l },
  personIdentity: {
    flexDirection: 'row',
    alignItems: 'center',
    flexGrow: 1,
    flexShrink: 1,
    flexBasis: 220,
    minWidth: 0,
    gap: foundations.space.m,
  },
  personHeader: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'center',
    gap: foundations.space.m,
    borderBottomWidth: 1,
    borderColor: colors.hairline,
    paddingBottom: foundations.space.l,
  },
  heading: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'center',
    gap: foundations.space.s,
  },
  qualification: {
    borderTopWidth: 1,
    borderColor: colors.hairline,
    paddingTop: foundations.space.m,
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'center',
    gap: foundations.space.s,
  },
  success: { color: colors.success },
  dialog: { width: '92%', maxWidth: 460, alignSelf: 'center' },
  dialogContent: { gap: foundations.space.m },
  dialogActions: { flexWrap: 'wrap' },
  checkbox: { paddingHorizontal: 0 },
  checkboxLabel: { textAlign: 'left', marginLeft: foundations.space.s },
});
