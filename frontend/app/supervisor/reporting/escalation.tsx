import { useEffect, useState } from 'react';
import { useWindowDimensions, View } from 'react-native';
import { Text } from 'react-native-paper';
import {
  AppPage,
  PageHeading,
  SectionHeading,
  layoutStyles,
} from '../../../components/layouts/AppPage';
import { AppCard } from '../../../components/ui/AppCard';
import { StatusBanner } from '../../../components/ui/StatusBanner';
import { EmptyState } from '../../../components/ui/EmptyState';
import { ReportingNavigation } from '../../../components/escalation/ReportingNavigation';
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

const titles: Record<EscalationSummary['status'], string> = {
  PENDING_CONFIRMATION: 'Da prendere in carico',
  ACTIVE: 'In corso',
  HANDOVER_PENDING: 'Trasferimento in attesa',
  HANDOVER_CONFIRMED: 'Trasferimento confermato',
  RESOLVED: 'Conclusa',
  FALLBACK: 'Gestita in fallback',
};

export default function SupervisorEscalation() {
  const { width } = useWindowDimensions();
  const wide = width >= 1060;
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
    <AppPage>
      <PageHeading
        title="Safe Escalation"
        description="Richieste di intervento assegnate alla tua area."
      />
      <ReportingNavigation active="escalation" />
      {error ? (
        <StatusBanner title="Safe Escalation" message={error} tone="error" />
      ) : null}
      <View style={wide ? layoutStyles.columns : layoutStyles.stack}>
        <View style={[layoutStyles.stack, wide && layoutStyles.mainColumn]}>
          {cases?.length === 0 ? (
            <AppCard>
              <EmptyState
                title="Nessuna escalation assegnata"
                icon="shield-check-outline"
              />
            </AppCard>
          ) : null}
          {cases?.map((escalation) => (
            <AppCard key={escalation.escalationId}>
              <SectionHeading
                title={titles[escalation.status]}
                description={new Date(escalation.updatedAt).toLocaleString(
                  'it-IT',
                )}
                icon={
                  escalation.status === 'RESOLVED'
                    ? 'shield-check-outline'
                    : 'shield-alert-outline'
                }
              />
              <View style={layoutStyles.stack}>
                {escalation.status === 'PENDING_CONFIRMATION' ? (
                  <AppButton
                    disabled={busy}
                    onPress={() => void act(escalation)}
                  >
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
                  <AppButton
                    disabled={busy}
                    onPress={() => void act(escalation)}
                  >
                    Chiudi escalation
                  </AppButton>
                ) : null}
              </View>
            </AppCard>
          ))}
        </View>
        <View style={wide && layoutStyles.sideColumn}>
          <AppCard tone="brand">
            <SectionHeading
              title="Durante l’intervento"
              icon="shield-check-outline"
            />
            <Text>
              La conversazione con il Caller resta aperta mentre coordini
              l’intervento con l’Helper.
            </Text>
            <Text style={layoutStyles.muted}>
              Il trasferimento è simulato. Condividi solo le informazioni
              necessarie per l’intervento.
            </Text>
          </AppCard>
        </View>
      </View>
    </AppPage>
  );
}
