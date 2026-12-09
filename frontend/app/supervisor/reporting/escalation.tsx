import { useEffect, useState } from 'react';
import { ScrollView, StyleSheet, View } from 'react-native';
import { Divider, Text } from 'react-native-paper';
import { AppButton } from '../../../components/ui/AppButton';
import {
  HandoverAction,
  escalationClient,
} from '../../../components/escalation/HandoverAction';
import {
  closeConfirmedHandover,
  confirmEscalationAssignment,
  listMyEscalationAssignments,
  resolveEscalationInternally,
} from '../../../src/generated/sdk.gen';
import type { EscalationSummary } from '../../../src/generated/types.gen';
import { foundations } from '../../../src/design/theme';

const titles: Record<EscalationSummary['status'], string> = {
  PENDING_CONFIRMATION: 'Da prendere in carico',
  ACTIVE: 'In corso',
  HANDOVER_PENDING: 'Trasferimento in attesa',
  HANDOVER_CONFIRMED: 'Trasferimento confermato',
  RESOLVED: 'Conclusa',
  FALLBACK: 'Gestita in fallback',
};

export default function SupervisorEscalation() {
  const [cases, setCases] = useState<EscalationSummary[]>();
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let active = true;
    async function refresh() {
      try {
        const { data } = await listMyEscalationAssignments({
          client: await escalationClient(),
          throwOnError: true,
        });
        if (active) setCases(data);
      } catch {
        if (active)
          setError('Non è stato possibile aggiornare le assegnazioni.');
      }
    }
    void refresh();
    const timer = setInterval(() => void refresh(), 1200);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, []);

  async function act(escalation: EscalationSummary) {
    setBusy(true);
    setError(undefined);
    try {
      const client = await escalationClient();
      const path = { escalationId: escalation.escalationId };
      let data: EscalationSummary;
      if (escalation.status === 'PENDING_CONFIRMATION') {
        ({ data } = await confirmEscalationAssignment({
          client,
          path,
          throwOnError: true,
        }));
      } else if (escalation.status === 'HANDOVER_CONFIRMED') {
        ({ data } = await closeConfirmedHandover({
          client,
          path,
          throwOnError: true,
        }));
      } else {
        ({ data } = await resolveEscalationInternally({
          client,
          path,
          body: { outcome: 'INTERNALLY_RESOLVED' },
          throwOnError: true,
        }));
      }
      setCases((current) =>
        current?.map((item) =>
          item.escalationId === data.escalationId ? data : item,
        ),
      );
    } catch {
      setError(
        'L’operazione non è più disponibile. Controlla lo stato e riprova.',
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <ScrollView contentContainerStyle={styles.content}>
      <Text accessibilityRole="header" variant="headlineSmall">
        Safe Escalation
      </Text>
      {error ? <Text accessibilityRole="alert">{error}</Text> : null}
      {cases?.length === 0 ? <Text>Nessuna escalation assegnata.</Text> : null}
      {cases?.map((escalation) => (
        <View key={escalation.escalationId} style={styles.case}>
          <Text variant="titleMedium">{titles[escalation.status]}</Text>
          <Text>{new Date(escalation.updatedAt).toLocaleString('it-IT')}</Text>
          {escalation.status === 'PENDING_CONFIRMATION' ? (
            <AppButton disabled={busy} onPress={() => void act(escalation)}>
              Conferma presa in carico
            </AppButton>
          ) : null}
          {['ACTIVE', 'HANDOVER_PENDING', 'HANDOVER_CONFIRMED'].includes(
            escalation.status,
          ) ? (
            <HandoverAction escalation={escalation} />
          ) : null}
          {escalation.status === 'ACTIVE' ? (
            <AppButton
              kind="secondary"
              disabled={busy}
              onPress={() => void act(escalation)}
            >
              Risolvi senza trasferimento
            </AppButton>
          ) : null}
          {escalation.status === 'HANDOVER_CONFIRMED' ? (
            <AppButton disabled={busy} onPress={() => void act(escalation)}>
              Chiudi escalation
            </AppButton>
          ) : null}
          <Divider />
        </View>
      ))}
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
  case: { gap: foundations.space.s, alignItems: 'flex-start' },
});
