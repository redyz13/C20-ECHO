import { Link } from 'expo-router';
import { useCallback, useEffect, useState } from 'react';
import { ScrollView, StyleSheet, View } from 'react-native';
import { Text, TextInput } from 'react-native-paper';
import { AppButton } from '../../../components/ui/AppButton';
import { StatusBanner } from '../../../components/ui/StatusBanner';
import { getRestClient } from '../../../src/api/client';
import {
  listEligibleHelpers,
  updateHelperQualifications,
  verifyHelperQualification,
} from '../../../src/generated/sdk.gen';
import type { HelperProfile } from '../../../src/generated/types.gen';
import { colors, foundations } from '../../../src/design/theme';

export default function HelperManagement() {
  const [helpers, setHelpers] = useState<HelperProfile[]>([]);
  const [code, setCode] = useState('');
  const [error, setError] = useState<string>();
  const [message, setMessage] = useState<string>();
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    const client = getRestClient();
    if (!client) {
      setError('Il servizio di gestione Helper non è configurato.');
      return;
    }
    try {
      const { data } = await listEligibleHelpers({
        client,
        throwOnError: true,
      });
      setHelpers(data.items);
      setError(undefined);
    } catch {
      setError(
        'Elenco non disponibile: verifica l’autorizzazione Supervisor e riprova.',
      );
    }
  }, []);

  useEffect(() => {
    void Promise.resolve().then(load);
  }, [load]);

  async function verify(helperId: string) {
    const client = getRestClient();
    if (!client || !code.trim()) {
      setError('Inserisci il codice della qualifica da verificare.');
      return;
    }
    setBusy(true);
    setError(undefined);
    setMessage(undefined);
    try {
      const { data } = await verifyHelperQualification({
        client,
        path: { helperId },
        body: { qualificationCode: code.trim() },
        throwOnError: true,
      });
      setMessage(
        data.status === 'VERIFIED'
          ? 'Qualifica verificata e registrata.'
          : 'Verifica negativa o non disponibile; la qualifica precedente è rimasta invariata.',
      );
      await load();
    } catch {
      setError(
        'Verifica non completata: codice ente mancante, accesso non autorizzato o servizio non disponibile. Nessuna qualifica è stata modificata.',
      );
    } finally {
      setBusy(false);
    }
  }

  async function manualUpdate(helper: HelperProfile, active: boolean) {
    const client = getRestClient();
    if (!client || !code.trim()) {
      setError('Inserisci il codice della qualifica da assegnare.');
      return;
    }
    setBusy(true);
    setError(undefined);
    try {
      await updateHelperQualifications({
        client,
        path: { helperId: helper.helperId },
        body: {
          items: [
            ...helper.qualifications.items
              .filter((item) => item.code !== code.trim())
              .map((item) => ({
                code: item.code,
                active: item.active,
                acceptsMinorCallers: item.acceptsMinorCallers,
              })),
            {
              code: code.trim(),
              active,
              acceptsMinorCallers:
                helper.qualifications.items.find(
                  (item) => item.code === code.trim(),
                )?.acceptsMinorCallers ?? false,
            },
          ],
        },
        throwOnError: true,
      });
      setMessage('Aggiornamento manuale inviato e notifiche registrate.');
      await load();
    } catch {
      setError('Aggiornamento non autorizzato o non valido.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <ScrollView contentContainerStyle={styles.content}>
      <Text
        accessibilityRole="header"
        variant="headlineSmall"
        style={styles.title}
      >
        Gestione Helper
      </Text>
      {error ? (
        <StatusBanner
          title="Operazione non completata"
          message={error}
          tone="error"
        />
      ) : null}
      {message ? (
        <StatusBanner title="Esito" message={message} tone="information" />
      ) : null}
      <TextInput
        label="Codice qualifica"
        value={code}
        onChangeText={setCode}
        maxLength={40}
        accessibilityLabel="Codice qualifica"
      />
      {helpers.map((helper) => (
        <View key={helper.helperId} style={styles.card}>
          <Text variant="titleMedium">{helper.displayNickname}</Text>
          <Text>
            {helper.givenName} {helper.familyName}
          </Text>
          <Text>Temi: {helper.themes.join(', ') || 'nessuno'}</Text>
          <Text>
            Qualifiche:{' '}
            {helper.qualifications.items
              .map((item) => `${item.code}${item.active ? '' : ' (inattiva)'}`)
              .join(', ') || 'nessuna'}
          </Text>
          <AppButton
            disabled={busy}
            onPress={() => void verify(helper.helperId)}
          >
            Verifica con il partner
          </AppButton>
          <AppButton
            kind="secondary"
            disabled={busy}
            onPress={() => void manualUpdate(helper, true)}
          >
            Assegna qualifica
          </AppButton>
          <AppButton
            kind="secondary"
            disabled={
              busy ||
              !helper.qualifications.items.some(
                (item) => item.code === code.trim() && item.active,
              )
            }
            onPress={() => void manualUpdate(helper, false)}
          >
            Rimuovi qualifica
          </AppButton>
          <Link
            href={{
              pathname: '/supervisor/helper-management/show-phone',
              params: { helperId: helper.helperId },
            }}
            asChild
          >
            <AppButton kind="secondary" disabled={busy}>
              Richiedi telefono autorizzato
            </AppButton>
          </Link>
        </View>
      ))}
      {!error && helpers.length === 0 ? (
        <Text>Nessun Helper disponibile nell’affiliazione autorizzata.</Text>
      ) : null}
      <AppButton kind="secondary" disabled={busy} onPress={() => void load()}>
        Aggiorna elenco
      </AppButton>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  content: { gap: foundations.space.m, padding: foundations.space.l },
  title: { color: colors.text },
  card: {
    gap: foundations.space.s,
    padding: foundations.space.m,
    backgroundColor: colors.surface,
    borderRadius: foundations.radius.card,
  },
});
