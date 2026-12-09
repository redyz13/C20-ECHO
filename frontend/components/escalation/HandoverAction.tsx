import { useState } from 'react';
import { View, StyleSheet } from 'react-native';
import { Checkbox, Text } from 'react-native-paper';
import { AppButton } from '../ui/AppButton';
import { StatusBanner } from '../ui/StatusBanner';
import { getRestClient } from '../../src/api/client';
import { readSessionCredential } from '../../src/auth/session';
import { requestEmergencyHandover } from '../../src/generated/sdk.gen';
import type {
  EscalationSummary,
  HandoverRequest,
} from '../../src/generated/types.gen';
import { foundations } from '../../src/design/theme';

export async function escalationClient() {
  const client = getRestClient(await readSessionCredential());
  if (!client) throw new Error('API unavailable');
  return client;
}

type Information = HandoverRequest['requestedInformation'][number];
const fields: { value: Information; label: string }[] = [
  { value: 'AGE_CATEGORY', label: 'Fascia d’età' },
  { value: 'DISPLAY_NICKNAME', label: 'Pseudonimo della sessione' },
  { value: 'SIMULATED_LOCATION', label: 'Area geografica simulata' },
];

export function HandoverAction({
  escalation,
}: {
  escalation: EscalationSummary;
}) {
  const [selected, setSelected] = useState<Information[]>(['AGE_CATEGORY']);
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(false);
  const status = escalation.handoverStatus;

  async function send() {
    setBusy(true);
    setError(false);
    try {
      await requestEmergencyHandover({
        client: await escalationClient(),
        path: { escalationId: escalation.escalationId },
        body: { requestedInformation: selected },
        throwOnError: true,
      });
      setOpen(false);
    } catch {
      setError(true);
    } finally {
      setBusy(false);
    }
  }

  return (
    <View style={styles.group}>
      {status === 'PENDING' ? (
        <Text accessibilityLiveRegion="polite">
          In attesa di conferma dai servizi simulati.
        </Text>
      ) : null}
      {status === 'ERROR' ? (
        <StatusBanner
          title="Trasferimento non riuscito"
          message="La sessione resta attiva. Puoi riprovare."
          tone="error"
        />
      ) : null}
      {status === 'CONFIRMED' ? (
        <Text accessibilityLiveRegion="polite">
          Presa in carico confermata dai servizi simulati.
        </Text>
      ) : null}
      {error ? (
        <Text accessibilityRole="alert">
          Non è stato possibile avviare il trasferimento. Riprova.
        </Text>
      ) : null}
      {status !== 'CONFIRMED' && escalation.status !== 'RESOLVED' ? (
        <AppButton kind="secondary" onPress={() => setOpen(!open)}>
          {open
            ? 'Annulla trasferimento'
            : status
              ? 'Ripeti il trasferimento simulato'
              : 'Trasferisci ai servizi simulati'}
        </AppButton>
      ) : null}
      {open && status !== 'CONFIRMED' ? (
        <>
          <Text>
            Seleziona solo le informazioni necessarie per l’intervento.
          </Text>
          {fields.map((field) => (
            <Checkbox.Item
              key={field.value}
              label={field.label}
              status={selected.includes(field.value) ? 'checked' : 'unchecked'}
              onPress={() =>
                setSelected((current) =>
                  current.includes(field.value)
                    ? current.filter((value) => value !== field.value)
                    : [...current, field.value],
                )
              }
            />
          ))}
          <AppButton
            disabled={busy || selected.length === 0}
            onPress={() => void send()}
          >
            Conferma trasferimento simulato
          </AppButton>
        </>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  group: { gap: foundations.space.s, alignItems: 'flex-start' },
});
