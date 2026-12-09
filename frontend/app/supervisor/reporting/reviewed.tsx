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
import { EmptyState } from '../../../components/ui/EmptyState';
import { ReportingNavigation } from '../../../components/escalation/ReportingNavigation';
import { AppButton } from '../../../components/ui/AppButton';
import { escalationClient } from '../../../components/escalation/HandoverAction';
import {
  listFallbackReports,
  markFallbackReportReviewed,
  reviewFallbackReport,
} from '../../../src/generated/sdk.gen';
import type {
  FallbackReport,
  FallbackReportListItem,
} from '../../../src/generated/types.gen';

export default function ReviewedReports() {
  const { width } = useWindowDimensions();
  const wide = width >= 1060;
  const [reports, setReports] = useState<FallbackReportListItem[]>();
  const [report, setReport] = useState<FallbackReport>();
  const [error, setError] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let active = true;
    async function load() {
      try {
        const { data } = await listFallbackReports({
          client: await escalationClient(),
          throwOnError: true,
        });
        if (active) setReports(data);
      } catch {
        if (active) setError(true);
      }
    }
    void load();
    return () => {
      active = false;
    };
  }, []);

  async function read(id: string, review = false) {
    setBusy(true);
    setError(false);
    try {
      const options = {
        client: await escalationClient(),
        path: { reportId: id },
        throwOnError: true as const,
      };
      const { data } = review
        ? await markFallbackReportReviewed(options)
        : await reviewFallbackReport(options);
      setReport(data);
      if (review) {
        setReports((current) =>
          current?.map((item) =>
            item.reportId === id ? { ...item, reviewed: true } : item,
          ),
        );
      }
    } catch {
      setError(true);
    } finally {
      setBusy(false);
    }
  }

  return (
    <AppPage>
      <PageHeading
        title="Report di fallback"
        description="Consulta gli interventi gestiti in assenza di un Supervisor."
      />
      <ReportingNavigation active="fallback" />
      {error ? (
        <Text accessibilityRole="alert">Impossibile caricare il report.</Text>
      ) : null}
      <View style={wide ? layoutStyles.columns : layoutStyles.stack}>
        <View style={[layoutStyles.stack, wide && layoutStyles.mainColumn]}>
          {reports?.length === 0 ? (
            <AppCard>
              <EmptyState
                title="Nessun report disponibile"
                icon="file-document-outline"
              />
            </AppCard>
          ) : null}
          {reports?.map((item) => (
            <AppCard key={item.reportId}>
              <SectionHeading
                title={item.reviewed ? 'Revisionato' : 'Da revisionare'}
                description={new Date(item.recordedAt).toLocaleString('it-IT')}
                icon="file-document-outline"
              />
              <AppButton
                kind="secondary"
                disabled={busy}
                onPress={() => void read(item.reportId)}
              >
                Apri report
              </AppButton>
            </AppCard>
          ))}
        </View>
        {report ? (
          <View style={wide && layoutStyles.sideColumn}>
            <AppCard tone="brand">
              <Text variant="titleMedium">Azioni svolte</Text>
              <Text>{report.actionsTaken}</Text>
              <Text variant="titleMedium">Motivazioni</Text>
              <Text>{report.decisionReasons}</Text>
              {!report.reviewed ? (
                <AppButton
                  disabled={busy}
                  onPress={() => void read(report.reportId, true)}
                >
                  Segna come revisionato
                </AppButton>
              ) : null}
            </AppCard>
          </View>
        ) : null}
      </View>
    </AppPage>
  );
}
