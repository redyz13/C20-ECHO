import { useEffect, useRef, useState } from 'react';
import { StyleSheet, View } from 'react-native';
import { Dialog, Portal, Text } from 'react-native-paper';
import {
  AppPage,
  PageHeading,
  SectionHeading,
  layoutStyles,
} from '../../../components/layouts/AppPage';
import { AppButton } from '../../../components/ui/AppButton';
import { AppCard } from '../../../components/ui/AppCard';
import { AppField } from '../../../components/ui/AppField';
import { LoadingState } from '../../../components/ui/LoadingState';
import { StatusBanner } from '../../../components/ui/StatusBanner';
import { getRestClient } from '../../../src/api/client';
import { readSessionCredential } from '../../../src/auth/session';
import {
  getMyAvailability,
  updateMyAvailability,
} from '../../../src/generated/sdk.gen';
import type {
  AvailabilitySlot,
  HelperAvailability,
} from '../../../src/generated/types.gen';
import { colors, foundations } from '../../../src/design/theme';
import { themeLabel } from '../../../src/design/themeLabels';

type Day = AvailabilitySlot['dayOfWeek'];
type Editor = { slot: AvailabilitySlot; index?: number };
const days: Record<Day, string> = {
  MONDAY: 'Lunedì',
  TUESDAY: 'Martedì',
  WEDNESDAY: 'Mercoledì',
  THURSDAY: 'Giovedì',
  FRIDAY: 'Venerdì',
  SATURDAY: 'Sabato',
  SUNDAY: 'Domenica',
};

function clockValue(time: string) {
  const match = /^(\d{2}):(\d{2})(?::(\d{2})(\.\d{1,9})?)?$/.exec(time);
  if (!match) return NaN;
  const [, hours, minutes, seconds = '0', fraction = '0'] = match;
  const [h, m, s] = [Number(hours), Number(minutes), Number(seconds)];
  return h < 24 && m < 60 && s < 60
    ? h * 3600 + m * 60 + s + Number(fraction)
    : NaN;
}

function visibleTime(time: string) {
  return time.replace(/:00(?:\.0+)?$/, (suffix) =>
    time.length > 5 ? '' : suffix,
  );
}

function validate(editor: Editor, slots: AvailabilitySlot[]) {
  const slot = editor.slot;
  const starts = clockValue(slot.startTime.trim());
  const ends = clockValue(slot.endTime.trim());
  if (!Number.isFinite(starts) || !Number.isFinite(ends))
    return { error: 'Inserisci orari validi nel formato HH:MM.' };
  if (starts >= ends)
    return { error: 'L’ora di fine deve essere successiva all’inizio.' };
  if (!slot.timeZone.trim()) return { error: 'Indica il fuso orario.' };
  if (editor.index === undefined && slots.length >= 100)
    return { error: 'Hai raggiunto il limite di 100 fasce.' };
  const relevant = slots.filter(
    (item, index) =>
      index !== editor.index &&
      item.dayOfWeek === slot.dayOfWeek &&
      item.timeZone === slot.timeZone.trim(),
  );
  if (
    relevant.some(
      (item) =>
        starts === clockValue(item.startTime) &&
        ends === clockValue(item.endTime),
    )
  ) {
    return { error: 'Questa fascia è già presente.' };
  }
  return {
    overlap: relevant.some(
      (item) =>
        starts < clockValue(item.endTime) && ends > clockValue(item.startTime),
    ),
  };
}

async function availabilityClient() {
  const client = getRestClient(await readSessionCredential());
  if (!client) throw new Error('Availability API unavailable');
  return client;
}

export default function AvailabilityPage() {
  const [schedule, setSchedule] = useState<HelperAvailability>();
  const [openDay, setOpenDay] = useState<Day>();
  const [editor, setEditor] = useState<Editor>();
  const [removing, setRemoving] = useState<Day>();
  const [error, setError] = useState<string>();
  const [message, setMessage] = useState<string>();
  const [busy, setBusy] = useState(false);
  const [retry, setRetry] = useState(0);
  const saving = useRef(false);

  useEffect(() => {
    let active = true;
    void availabilityClient()
      .then((client) => getMyAvailability({ client, throwOnError: true }))
      .then(({ data }) => {
        if (active) setSchedule(data);
      })
      .catch(() => {
        if (active)
          setError('Non è stato possibile caricare la disponibilità.');
      });
    return () => {
      active = false;
    };
  }, [retry]);

  async function save(slots: AvailabilitySlot[], success: string) {
    if (saving.current) return;
    saving.current = true;
    setBusy(true);
    setError(undefined);
    setMessage(undefined);
    try {
      const { data } = await updateMyAvailability({
        client: await availabilityClient(),
        body: { slots },
        throwOnError: true,
      });
      setSchedule(data);
      setEditor(undefined);
      setRemoving(undefined);
      setMessage(success);
    } catch {
      setError('Verifica gli orari e il fuso indicato, poi riprova.');
      setRemoving(undefined);
    } finally {
      saving.current = false;
      setBusy(false);
    }
  }

  const slots = schedule?.slots ?? [];
  const validation = editor ? validate(editor, slots) : undefined;

  function edit(slot: AvailabilitySlot, index: number) {
    setError(undefined);
    setMessage(undefined);
    setEditor({ index, slot: { ...slot } });
  }

  function add(dayOfWeek: Day) {
    setError(undefined);
    setMessage(undefined);
    setEditor({
      slot: {
        dayOfWeek,
        startTime: '09:00',
        endTime: '17:00',
        timeZone:
          slots.find((slot) => slot.dayOfWeek === dayOfWeek)?.timeZone ??
          'Europe/Rome',
      },
    });
  }

  function applyEditor() {
    if (!editor || validation?.error) return;
    const slot = {
      ...editor.slot,
      startTime: editor.slot.startTime.trim(),
      endTime: editor.slot.endTime.trim(),
      timeZone: editor.slot.timeZone.trim(),
    };
    void save(
      editor.index === undefined
        ? [...slots, slot]
        : slots.map((item, index) => (index === editor.index ? slot : item)),
      'Fascia salvata.',
    );
  }

  return (
    <AppPage>
      <PageHeading title="Disponibilità Helper" />
      {error && !editor ? (
        <StatusBanner
          title="Disponibilità non aggiornata"
          message={error}
          tone="error"
        />
      ) : null}
      {!schedule ? (
        error ? (
          <AppButton
            kind="secondary"
            onPress={() => {
              setError(undefined);
              setRetry((value) => value + 1);
            }}
          >
            Riprova
          </AppButton>
        ) : (
          <LoadingState label="Caricamento disponibilità" />
        )
      ) : (
        <AppCard contentStyle={styles.schedule}>
          <View style={styles.intro}>
            <SectionHeading
              title="Settimana"
              description="Le fasce si ripetono ogni settimana nel fuso indicato."
              icon="calendar-clock"
            />
            <Text
              variant="bodySmall"
              style={layoutStyles.muted}
              accessibilityLiveRegion="polite"
            >
              {message ??
                `${Object.keys(days).filter((day) => slots.some((slot) => slot.dayOfWeek === day)).length} giorni disponibili`}
            </Text>
          </View>
          {Object.entries(days).map(([key, name]) => {
            const day = key as Day;
            const daily = slots
              .map((slot, index) => ({ slot, index }))
              .filter(({ slot }) => slot.dayOfWeek === day)
              .sort(
                (a, b) =>
                  clockValue(a.slot.startTime) - clockValue(b.slot.startTime),
              );
            const editingDay = editor?.slot.dayOfWeek === day;
            const expanded = openDay === day;
            return (
              <View key={day} style={styles.day}>
                <View style={styles.dayHeader}>
                  <Text accessibilityRole="header" variant="titleMedium">
                    {name}
                  </Text>
                  {!daily.length ? (
                    <Text style={layoutStyles.muted}>Non disponibile</Text>
                  ) : null}
                  <AppButton
                    kind="text"
                    size="compact"
                    icon={expanded ? 'chevron-up' : 'chevron-down'}
                    accessibilityLabel={`Gestisci ${name}`}
                    accessibilityState={{ expanded }}
                    disabled={busy}
                    onPress={() => {
                      setOpenDay(expanded ? undefined : day);
                      setEditor(undefined);
                      setError(undefined);
                    }}
                  >
                    {expanded ? 'Chiudi' : 'Gestisci'}
                  </AppButton>
                </View>
                {daily.map(({ slot, index }) => (
                  <View key={index} style={styles.slot}>
                    <View style={styles.slotTime}>
                      <Text variant="titleSmall">
                        {visibleTime(slot.startTime)}–
                        {visibleTime(slot.endTime)}
                      </Text>
                      <Text variant="bodySmall" style={layoutStyles.muted}>
                        {slot.timeZone}
                      </Text>
                    </View>
                    {expanded && !editingDay ? (
                      <View style={layoutStyles.actions}>
                        <AppButton
                          kind="text"
                          size="compact"
                          disabled={busy}
                          accessibilityLabel={`Modifica ${name} ${visibleTime(slot.startTime)}`}
                          onPress={() => edit(slot, index)}
                        >
                          Modifica
                        </AppButton>
                        <AppButton
                          kind="destructive"
                          size="compact"
                          disabled={busy}
                          accessibilityLabel={`Rimuovi ${name} ${visibleTime(slot.startTime)}`}
                          onPress={() =>
                            void save(
                              slots.filter((_, position) => position !== index),
                              'Fascia rimossa.',
                            )
                          }
                        >
                          Rimuovi fascia
                        </AppButton>
                      </View>
                    ) : null}
                  </View>
                ))}
                {expanded && !editingDay ? (
                  <View style={[layoutStyles.actions, styles.dayActions]}>
                    <AppButton
                      kind="secondary"
                      size="compact"
                      icon="plus"
                      accessibilityLabel={`Aggiungi fascia · ${name}`}
                      disabled={busy}
                      onPress={() => add(day)}
                    >
                      Aggiungi fascia
                    </AppButton>
                    {daily.length ? (
                      <AppButton
                        kind="destructive"
                        size="compact"
                        accessibilityLabel={`Disattiva ${name}`}
                        disabled={busy}
                        onPress={() => setRemoving(day)}
                      >
                        Disattiva giorno
                      </AppButton>
                    ) : null}
                  </View>
                ) : null}
                {editingDay && editor ? (
                  <View style={styles.editor}>
                    <Text variant="titleMedium">
                      {editor.index === undefined
                        ? 'Nuova fascia'
                        : 'Modifica fascia'}
                    </Text>
                    <View style={styles.fields}>
                      {(
                        [
                          ['startTime', 'Ora di inizio'],
                          ['endTime', 'Ora di fine'],
                          ['timeZone', 'Fuso orario'],
                        ] as const
                      ).map(([field, label]) => (
                        <View
                          key={field}
                          style={[
                            styles.field,
                            field === 'timeZone' && styles.timeZone,
                          ]}
                        >
                          <AppField
                            label={label}
                            value={editor.slot[field]}
                            editable={!busy}
                            onChangeText={(value) =>
                              setEditor({
                                ...editor,
                                slot: { ...editor.slot, [field]: value },
                              })
                            }
                          />
                        </View>
                      ))}
                    </View>
                    {validation?.error ? (
                      <Text role="alert" style={styles.error}>
                        {validation.error}
                      </Text>
                    ) : null}
                    {validation?.overlap ? (
                      <Text style={layoutStyles.muted}>
                        La fascia si sovrappone a un’altra per questo giorno e
                        fuso.
                      </Text>
                    ) : null}
                    {error ? (
                      <Text role="alert" style={styles.error}>
                        {error}
                      </Text>
                    ) : null}
                    <View style={layoutStyles.actions}>
                      <AppButton
                        loading={busy}
                        disabled={Boolean(validation?.error)}
                        onPress={applyEditor}
                      >
                        Salva fascia
                      </AppButton>
                      <AppButton
                        kind="text"
                        disabled={busy}
                        onPress={() => {
                          setEditor(undefined);
                          setError(undefined);
                        }}
                      >
                        Annulla
                      </AppButton>
                    </View>
                  </View>
                ) : null}
              </View>
            );
          })}
          <View style={styles.qualification}>
            <Text accessibilityRole="header" variant="titleMedium">
              Idoneità e temi
            </Text>
            <Text style={layoutStyles.muted}>
              {schedule.themes.map(themeLabel).join(', ') ||
                'Nessun tema qualificato'}
            </Text>
            <Text>
              Ascolto dei minorenni{' '}
              {schedule.acceptsMinorCallers ? 'abilitato' : 'non abilitato'}
            </Text>
          </View>
        </AppCard>
      )}
      <Portal>
        <Dialog
          visible={Boolean(removing)}
          onDismiss={() => {
            if (!busy) setRemoving(undefined);
          }}
          dismissable={!busy}
        >
          <Dialog.Title>
            Disattivare {removing ? days[removing].toLowerCase() : 'il giorno'}?
          </Dialog.Title>
          <Dialog.Content>
            <Text>Verranno rimosse tutte le fasce di quel giorno.</Text>
          </Dialog.Content>
          <Dialog.Actions>
            <AppButton
              kind="text"
              disabled={busy}
              onPress={() => setRemoving(undefined)}
            >
              Annulla
            </AppButton>
            <AppButton
              kind="critical"
              loading={busy}
              onPress={() =>
                void save(
                  slots.filter((slot) => slot.dayOfWeek !== removing),
                  'Giorno disattivato.',
                )
              }
            >
              Disattiva giorno
            </AppButton>
          </Dialog.Actions>
        </Dialog>
      </Portal>
    </AppPage>
  );
}

const styles = StyleSheet.create({
  schedule: { gap: 0 },
  intro: { gap: foundations.space.s, paddingBottom: foundations.space.l },
  day: {
    paddingVertical: foundations.space.s,
    borderTopWidth: 1,
    borderColor: colors.hairline,
  },
  dayHeader: {
    minHeight: 48,
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: foundations.space.s,
    alignItems: 'center',
    justifyContent: 'space-between',
  },
  slot: {
    paddingLeft: foundations.space.m,
    borderLeftWidth: 2,
    borderColor: colors.border,
    paddingVertical: foundations.space.xs,
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'center',
    justifyContent: 'space-between',
  },
  slotTime: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'center',
    gap: foundations.space.s,
  },
  editor: {
    padding: foundations.space.l,
    backgroundColor: colors.softSurface,
    borderRadius: foundations.radius.input,
    gap: foundations.space.m,
  },
  fields: { flexDirection: 'row', flexWrap: 'wrap', gap: foundations.space.s },
  field: { flexBasis: 105, flexGrow: 1, minWidth: 0 },
  timeZone: { flexBasis: '100%' },
  dayActions: {
    paddingLeft: foundations.space.s,
    marginTop: foundations.space.xs,
  },
  error: { color: colors.danger },
  qualification: {
    borderTopWidth: 1,
    borderColor: colors.hairline,
    paddingTop: foundations.space.l,
    gap: foundations.space.xs,
  },
});
