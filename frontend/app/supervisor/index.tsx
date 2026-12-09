import { Link, useFocusEffect } from 'expo-router';
import { useCallback, useState } from 'react';
import { useWindowDimensions, View } from 'react-native';
import { Text } from 'react-native-paper';
import { ActionCard } from '../../components/layouts/ActionCard';
import {
  AppPage,
  PageHeading,
  SectionHeading,
  layoutStyles,
} from '../../components/layouts/AppPage';
import { AppButton } from '../../components/ui/AppButton';
import { AppCard } from '../../components/ui/AppCard';
import { getRestClient } from '../../src/api/client';
import { readSessionCredential } from '../../src/auth/session';
import { listMyEscalationAssignments } from '../../src/generated/sdk.gen';

export default function SupervisorDashboard() {
  const { width } = useWindowDimensions();
  const wide = width >= 1060;
  const [queue, setQueue] = useState<{ waiting: number; inProgress: number }>();

  useFocusEffect(
    useCallback(() => {
      let active = true;
      async function loadQueue() {
        const client = getRestClient(await readSessionCredential());
        if (!client) return;
        try {
          const { data } = await listMyEscalationAssignments({
            client,
            throwOnError: true,
          });
          if (active) {
            setQueue({
              waiting: data.filter(
                (item) => item.status === 'PENDING_CONFIRMATION',
              ).length,
              inProgress: data.filter(
                (item) =>
                  item.status === 'ACTIVE' ||
                  item.status === 'HANDOVER_PENDING' ||
                  item.status === 'HANDOVER_CONFIRMED',
              ).length,
            });
          }
        } catch {
          if (active) setQueue(undefined);
        }
      }
      void loadQueue();
      const timer = setInterval(() => void loadQueue(), 4500);
      return () => {
        active = false;
        clearInterval(timer);
      };
    }, []),
  );

  return (
    <AppPage>
      <PageHeading
        title="Area Supervisor"
        description="Interventi, segnalazioni e gestione degli Helper."
      />
      <View style={wide ? layoutStyles.columns : layoutStyles.stack}>
        <View style={[layoutStyles.stack, wide && layoutStyles.mainColumn]}>
          <AppCard tone="brand">
            <SectionHeading
              title="Safe Escalation"
              icon="shield-alert-outline"
              description="Prendi in carico le richieste di intervento a te assegnate."
            />
            {queue ? (
              <View style={layoutStyles.actions}>
                <Text variant="titleSmall">
                  Da prendere in carico · {queue.waiting}
                </Text>
                <Text variant="titleSmall">In corso · {queue.inProgress}</Text>
              </View>
            ) : null}
            <View style={layoutStyles.actions}>
              <Link href="/supervisor/reporting/escalation" asChild>
                <AppButton>Apri Safe Escalation</AppButton>
              </Link>
            </View>
          </AppCard>
          <ActionCard
            title="Segnalazioni"
            description="Esamina le segnalazioni assegnate alla supervisione."
            icon="clipboard-text-outline"
            href="/supervisor/reporting/"
            action="Apri segnalazioni"
          />
        </View>
        <View style={[layoutStyles.stack, wide && layoutStyles.sideColumn]}>
          <ActionCard
            title="Gestione Helper"
            description="Cerca gli Helper idonei e verifica recapiti e qualifiche."
            icon="account-group"
            href="/supervisor/helper-management/"
            action="Gestisci Helper"
          />
          <ActionCard
            title="Report di fallback"
            description="Consulta gli esiti e registra la revisione."
            icon="file-document-outline"
            href="/supervisor/reporting/reviewed"
            action="Apri report di fallback"
          />
        </View>
      </View>
    </AppPage>
  );
}
