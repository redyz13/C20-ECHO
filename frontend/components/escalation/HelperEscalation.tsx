import { useState } from 'react';
import { StyleSheet, View } from 'react-native';
import { Text, TextInput } from 'react-native-paper';
import { AppButton } from '../ui/AppButton';
import { StatusBanner } from '../ui/StatusBanner';
import { HandoverAction, escalationClient } from './HandoverAction';
import { submitFallbackReport } from '../../src/generated/sdk.gen';
import type { EscalationSummary } from '../../src/generated/types.gen';
import { foundations } from '../../src/design/theme';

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
      <StatusBanner
        title="Safe Escalation"
        message={
          escalation.status === 'PENDING_CONFIRMATION'
            ? 'In attesa del Supervisor. Puoi continuare ad ascoltare.'
            : escalation.status === 'RESOLVED'
              ? 'Intervento concluso. Puoi proseguire o terminare la sessione.'
              : 'Il Supervisor ha preso in carico l’intervento. Continua l’ascolto.'
        }
      />
    );
  }

  const canReport =
    !escalation.handoverStatus || escalation.handoverStatus === 'CONFIRMED';
  return (
    <View style={styles.group}>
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
        <>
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
        </>
      ) : null}
      {recorded ? (
        <Text accessibilityLiveRegion="polite">Report registrato.</Text>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({ group: { gap: foundations.space.m } });
