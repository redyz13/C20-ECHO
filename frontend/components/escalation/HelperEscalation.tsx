import { MaterialDesignIcons } from '@react-native-vector-icons/material-design-icons/static';
import { useState } from 'react';
import { StyleSheet, View } from 'react-native';
import { Text, TextInput } from 'react-native-paper';
import { MockupPanel } from '../layouts/MockupSurface';
import { AppButton } from '../ui/AppButton';
import { StatusBanner } from '../ui/StatusBanner';
import { HandoverAction, escalationClient } from './HandoverAction';
import { submitFallbackReport } from '../../src/generated/sdk.gen';
import type { EscalationSummary } from '../../src/generated/types.gen';
import { mockup } from '../../src/design/mockup';
import { foundations } from '../../src/design/theme';

const interventionStatus: Record<EscalationSummary['status'], string> = {
  PENDING_CONFIRMATION: 'In attesa del Supervisor',
  ACTIVE: 'Il Supervisor ha preso in carico l’intervento',
  HANDOVER_PENDING: 'Trasferimento simulato in attesa di conferma',
  HANDOVER_CONFIRMED: 'Trasferimento simulato confermato',
  RESOLVED: 'Intervento concluso',
  FALLBACK: 'Nessun Supervisor disponibile',
};

export function HelperEscalation({
  escalation,
}: {
  escalation: EscalationSummary;
}) {
  const [showReport, setShowReport] = useState(false);
  const [actions, setActions] = useState('');
  const [reasons, setReasons] = useState('');
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);
  const [recorded, setRecorded] = useState(false);

  async function saveReport() {
    if (!actions.trim() || !reasons.trim()) {
      setError('Compila sia le azioni sia le motivazioni.');
      return;
    }
    setBusy(true);
    setError(undefined);
    try {
      await submitFallbackReport({
        client: await escalationClient(),
        body: {
          escalationId: escalation.escalationId,
          actionsTaken: actions,
          decisionReasons: reasons,
        },
        throwOnError: true,
      });
      setRecorded(true);
      setActions('');
      setReasons('');
    } catch {
      setError('Report non registrato. Riprova.');
    } finally {
      setBusy(false);
    }
  }

  if (!escalation.fallback) {
    return (
      <MockupPanel title="Safe Escalation" icon="shield-alert-outline">
        <View style={styles.step}>
          <MaterialDesignIcons
            name="check-circle-outline"
            size={22}
            color={mockup.rail}
            aria-hidden
          />
          <Text style={styles.stepCopy}>Richiesta inviata</Text>
        </View>
        <View accessibilityLiveRegion="polite" style={styles.step}>
          <MaterialDesignIcons
            name={
              escalation.status === 'PENDING_CONFIRMATION'
                ? 'clock-outline'
                : 'check-circle-outline'
            }
            size={22}
            color={mockup.rail}
            aria-hidden
          />
          <Text style={styles.stepCopy}>
            {interventionStatus[escalation.status]}
          </Text>
        </View>
        <Text style={styles.note}>
          {escalation.status === 'RESOLVED'
            ? 'Puoi proseguire o terminare la sessione.'
            : 'Puoi continuare ad ascoltare.'}
        </Text>
      </MockupPanel>
    );
  }

  const canReport =
    !escalation.handoverStatus || escalation.handoverStatus === 'CONFIRMED';
  return (
    <MockupPanel title="Safe Escalation" icon="shield-alert-outline">
      <StatusBanner
        title="Nessun Supervisor disponibile"
        message="Continua l’ascolto o avvia un trasferimento simulato. Compila il report al termine dell’intervento."
        tone="warning"
      />
      <HandoverAction escalation={escalation} />
      {canReport && !recorded ? (
        <AppButton kind="secondary" onPress={() => setShowReport(!showReport)}>
          {showReport ? 'Nascondi report' : 'Compila report'}
        </AppButton>
      ) : null}
      {showReport && canReport && !recorded ? (
        <View style={styles.report}>
          <Text
            accessibilityRole="header"
            variant="titleMedium"
            style={styles.stepCopy}
          >
            Report dell’intervento
          </Text>
          <Text>
            Descrivi l’intervento senza riportare la conversazione o dati
            identificativi.
          </Text>
          <TextInput
            label="Azioni svolte"
            accessibilityLabel="Azioni svolte"
            value={actions}
            onChangeText={setActions}
            multiline
            maxLength={2000}
            mode="outlined"
          />
          <TextInput
            label="Motivazioni"
            accessibilityLabel="Motivazioni"
            value={reasons}
            onChangeText={setReasons}
            multiline
            maxLength={2000}
            mode="outlined"
          />
          {error ? <Text accessibilityRole="alert">{error}</Text> : null}
          <AppButton disabled={busy} onPress={() => void saveReport()}>
            Registra il report
          </AppButton>
        </View>
      ) : null}
      {recorded ? (
        <Text accessibilityLiveRegion="polite">Report registrato.</Text>
      ) : null}
    </MockupPanel>
  );
}

const styles = StyleSheet.create({
  step: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: foundations.space.s,
    borderRadius: foundations.radius.input,
    padding: foundations.space.s,
    backgroundColor: mockup.lavender,
  },
  stepCopy: { flex: 1, minWidth: 0, color: mockup.ink },
  note: { color: mockup.subdued },
  report: { gap: foundations.space.m, paddingTop: foundations.space.m },
});
