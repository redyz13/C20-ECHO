import { useEffect, useState } from 'react';
import { View } from 'react-native';
import { Text } from 'react-native-paper';
import {
  AppPage,
  PageHeading,
  SectionHeading,
  layoutStyles,
} from '../../../components/layouts/AppPage';
import { AppCard } from '../../../components/ui/AppCard';
import { EmptyState } from '../../../components/ui/EmptyState';
import { ReportingNavigation } from '../../../components/escalation/ReportingNavigation';
import { AppButton } from '../../../components/ui/AppButton';
import { StatusBanner } from '../../../components/ui/StatusBanner';
import { getRestClient } from '../../../src/api/client';
import { readSessionCredential } from '../../../src/auth/session';
import {
  acknowledgeSupervisorAlert,
  listSupervisorAlerts,
} from '../../../src/generated/sdk.gen';
import type { SupervisorAlert } from '../../../src/generated/types.gen';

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
    <AppPage>
      <PageHeading
        title="Segnalazioni"
        description="Esamina gli avvisi di supervisione e prendi in carico quelli aperti."
      />
      <ReportingNavigation active="alerts" />
      {error ? (
        <StatusBanner
          title="Segnalazioni non disponibili"
          message="Riprova tra poco."
          tone="error"
        />
      ) : null}
      {!error && alerts?.length === 0 ? (
        <AppCard>
          <EmptyState title="Nessuna segnalazione assegnata" />
        </AppCard>
      ) : null}
      {alerts?.map((alert) => (
        <AppCard key={alert.alertId}>
          <SectionHeading
            title="Interruzioni non concordate"
            icon="clipboard-alert-outline"
          />
          <Text>
            {alert.reportSummary?.nonAgreedInterruptionCount ?? 0} segnalazioni
          </Text>
          {alert.reportSummary?.reportDates?.map((date, index) => (
            <Text key={index}>{new Date(date).toLocaleString('it-IT')}</Text>
          ))}
          <View style={layoutStyles.actions}>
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
          </View>
        </AppCard>
      ))}
    </AppPage>
  );
}
