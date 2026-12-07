import { useEffect, useState } from 'react';
import { ScrollView, StyleSheet } from 'react-native';
import { Text, TextInput } from 'react-native-paper';
import { AppButton } from '../../../components/ui/AppButton';
import { StatusBanner } from '../../../components/ui/StatusBanner';
import { getRestClient } from '../../../src/api/client';
import {
  getMyAvailability,
  updateMyAvailability,
} from '../../../src/generated/sdk.gen';
import type {
  AvailabilitySlot,
  HelperAvailability,
} from '../../../src/generated/types.gen';
import { colors, foundations } from '../../../src/design/theme';

export default function HelperAvailabilityScreen() {
  const [schedule, setSchedule] = useState<HelperAvailability>();
  const [day, setDay] = useState<AvailabilitySlot['dayOfWeek']>('MONDAY');
  const [startTime, setStartTime] = useState('09:00');
  const [endTime, setEndTime] = useState('17:00');
  const [timeZone, setTimeZone] = useState('Europe/Rome');
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let active = true;
    const client = getRestClient();
    if (!client) {
      void Promise.resolve().then(() => {
        if (active) setError('Il servizio disponibilità non è configurato.');
      });
      return () => {
        active = false;
      };
    }
    void getMyAvailability({ client, throwOnError: true })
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
  }, []);

  async function saveSlots(slots: AvailabilitySlot[]) {
    const client = getRestClient();
    if (!client) return;
    setBusy(true);
    setError(undefined);
    try {
      const { data } = await updateMyAvailability({
        client,
        body: { slots },
        throwOnError: true,
      });
      setSchedule(data);
    } catch {
      setError(
        'Intervallo non valido o disponibilità non salvata. Controlla gli orari e riprova.',
      );
    } finally {
      setBusy(false);
    }
  }

  function addSlot() {
    if (!schedule) return;
    void saveSlots([
      ...schedule.slots,
      { dayOfWeek: day, startTime, endTime, timeZone },
    ]);
  }

  return (
    <ScrollView contentContainerStyle={styles.content}>
      <Text
        accessibilityRole="header"
        variant="headlineSmall"
        style={styles.title}
      >
        Disponibilità Helper
      </Text>
      {error ? (
        <StatusBanner
          title="Disponibilità non aggiornata"
          message={error}
          tone="error"
        />
      ) : null}
      {schedule ? (
        <>
          <Text variant="titleMedium">Intervalli attivi</Text>
          {schedule.slots.map((slot, index) => (
            <Text key={`${slot.dayOfWeek}-${slot.startTime}-${index}`}>
              {slot.dayOfWeek}: {slot.startTime}–{slot.endTime} ({slot.timeZone}
              )
            </Text>
          ))}
          <Text variant="bodyMedium">
            Temi qualificati:{' '}
            {schedule.themes.length ? schedule.themes.join(', ') : 'nessuno'}
          </Text>
          <Text variant="bodyMedium">
            Idoneità per minorenni: {schedule.acceptsMinorCallers ? 'sì' : 'no'}
          </Text>
          <Text variant="bodySmall" style={styles.note}>
            Temi e idoneità sono verificati o assegnati; non possono essere
            modificati tramite la disponibilità.
          </Text>
          <TextInput
            label="Giorno (MONDAY–SUNDAY)"
            value={day}
            onChangeText={(value) =>
              setDay(value.toUpperCase() as AvailabilitySlot['dayOfWeek'])
            }
            accessibilityLabel="Giorno della settimana"
          />
          <TextInput
            label="Ora di inizio"
            value={startTime}
            onChangeText={setStartTime}
            accessibilityLabel="Ora di inizio"
          />
          <TextInput
            label="Ora di fine"
            value={endTime}
            onChangeText={setEndTime}
            accessibilityLabel="Ora di fine"
          />
          <TextInput
            label="Fuso orario"
            value={timeZone}
            onChangeText={setTimeZone}
            accessibilityLabel="Fuso orario"
          />
          <AppButton disabled={busy} onPress={addSlot}>
            Aggiungi intervallo
          </AppButton>
          <AppButton
            kind="secondary"
            disabled={busy || !schedule.slots.length}
            onPress={() => void saveSlots([])}
          >
            Rimuovi tutti gli intervalli
          </AppButton>
        </>
      ) : null}
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  content: { gap: foundations.space.m, padding: foundations.space.l },
  title: { color: colors.text },
  note: { color: colors.text },
});
