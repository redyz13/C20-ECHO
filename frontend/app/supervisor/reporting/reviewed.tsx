import { useEffect, useState } from 'react';
import { ScrollView, StyleSheet, View } from 'react-native';
import { Text } from 'react-native-paper';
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
import { foundations } from '../../../src/design/theme';

export default function ReviewedReports() {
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
    <ScrollView contentContainerStyle={styles.content}>
      <Text accessibilityRole="header" variant="headlineSmall">
        Report di fallback
      </Text>
      {error ? (
        <Text accessibilityRole="alert">Impossibile caricare il report.</Text>
      ) : null}
      {reports?.length === 0 ? <Text>Nessun report disponibile.</Text> : null}
      {reports?.map((item) => (
        <View key={item.reportId} style={styles.row}>
          <Text>{new Date(item.recordedAt).toLocaleString('it-IT')}</Text>
          <Text>{item.reviewed ? 'Revisionato' : 'Da revisionare'}</Text>
          <AppButton
            kind="secondary"
            disabled={busy}
            onPress={() => void read(item.reportId)}
          >
            Apri report
          </AppButton>
        </View>
      ))}
      {report ? (
        <>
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
        </>
      ) : null}
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  content: {
    width: '100%',
    maxWidth: 760,
    alignSelf: 'center',
    padding: foundations.space.l,
    gap: foundations.space.m,
  },
  row: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'center',
    gap: foundations.space.m,
  },
});
