import { useEffect, useState } from 'react';
import { ScrollView, StyleSheet, View } from 'react-native';
import { Divider, Text } from 'react-native-paper';
import { AppButton } from '../../../components/ui/AppButton';
import { StatusBanner } from '../../../components/ui/StatusBanner';
import { getRestClient } from '../../../src/api/client';
import { readSessionCredential } from '../../../src/auth/session';
import {
  acknowledgeSupervisorAlert,
  listSupervisorAlerts,
} from '../../../src/generated/sdk.gen';
import type { SupervisorAlert } from '../../../src/generated/types.gen';
import { foundations } from '../../../src/design/theme';

export default function Reporting() {
  const [alerts, setAlerts] = useState<SupervisorAlert[]>();
  const [error, setError] = useState(false);
  const [busy, setBusy] = useState<string>();

  useEffect(() => {
    let active = true;
    async function refresh() {
      try {
        const client = getRestClient(await readSessionCredential());
        if (!client) throw new Error('API unavailable');
        const { data } = await listSupervisorAlerts({
          client,
          throwOnError: true,
        });
        if (active) {
          setAlerts(data);
          setError(false);
        }
      } catch {
        if (active) setError(true);
      }
    }
    void refresh();
    const timer = setInterval(() => void refresh(), 4000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, []);

  async function takeCharge(id: string) {
    setBusy(id);
    try {
      const client = getRestClient(await readSessionCredential());
      if (!client) throw new Error('API unavailable');
      await acknowledgeSupervisorAlert({
        client,
        path: { alertId: id },
        throwOnError: true,
      });
      setAlerts((current) =>
        current?.map((alert) =>
          alert.alertId === id ? { ...alert, status: 'ACKNOWLEDGED' } : alert,
        ),
      );
    } catch {
      setError(true);
    } finally {
      setBusy(undefined);
    }
  }

  return (
    <ScrollView contentContainerStyle={styles.content}>
      <Text accessibilityRole="header" variant="headlineSmall">
        Segnalazioni
      </Text>
      {error ? (
        <StatusBanner
          title="Segnalazioni non disponibili"
          message="Riprova tra poco."
          tone="error"
        />
      ) : null}
      {!error && alerts?.length === 0 ? (
        <Text>Nessuna segnalazione assegnata.</Text>
      ) : null}
      {alerts?.map((alert) => (
        <View key={alert.alertId} style={styles.alert}>
          <Text variant="titleMedium">Interruzioni non concordate</Text>
          <Text>Helper {alert.helperId}</Text>
          <Text>
            {alert.reportSummary?.nonAgreedInterruptionCount ?? 0} segnalazioni
          </Text>
          {alert.reportSummary?.reportDates?.map((date, index) => (
            <Text key={index}>{new Date(date).toLocaleString('it-IT')}</Text>
          ))}
          {alert.status === 'OPEN' ? (
            <AppButton
              disabled={busy !== undefined}
              onPress={() => void takeCharge(alert.alertId)}
            >
              Prendi in carico
            </AppButton>
          ) : (
            <Text>Presa in carico</Text>
          )}
          <Divider />
        </View>
      ))}
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  content: {
    padding: foundations.space.l,
    gap: foundations.space.l,
    width: '100%',
    maxWidth: 760,
    alignSelf: 'center',
  },
  alert: { gap: foundations.space.s, alignItems: 'flex-start' },
});
