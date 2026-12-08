import { router } from 'expo-router';
import { useEffect, useState } from 'react';
import { Alert, ScrollView, StyleSheet } from 'react-native';
import { Text, TextInput } from 'react-native-paper';
import { AppButton } from '../../../components/ui/AppButton';
import { StatusBanner } from '../../../components/ui/StatusBanner';
import { getRestClient } from '../../../src/api/client';
import {
  deleteMyProfile,
  getMyProfile,
  updateMyProfile,
} from '../../../src/generated/sdk.gen';
import type { Profile } from '../../../src/generated/types.gen';
import { colors, foundations } from '../../../src/design/theme';

export default function SupervisorProfile() {
  const [profile, setProfile] = useState<Profile>();
  const [nickname, setNickname] = useState('');
  const [locale, setLocale] = useState('');
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let active = true;
    const client = getRestClient();
    if (!client) {
      void Promise.resolve().then(() => {
        if (active) setError('Il servizio profilo non è configurato.');
      });
      return () => {
        active = false;
      };
    }
    void getMyProfile({ client, throwOnError: true })
      .then(({ data }) => {
        if (active) {
          setProfile(data);
          setNickname(data.displayNickname);
          setLocale(data.locale);
        }
      })
      .catch(() => {
        if (active) setError('Non è stato possibile caricare il profilo.');
      });
    return () => {
      active = false;
    };
  }, []);

  async function save() {
    const client = getRestClient();
    if (!client || !profile) return;
    setBusy(true);
    setError(undefined);
    try {
      const { data } = await updateMyProfile({
        client,
        body: { displayNickname: nickname, locale },
        throwOnError: true,
      });
      setProfile(data);
    } catch {
      setError('Modifica non valida o non salvata. Riprova.');
    } finally {
      setBusy(false);
    }
  }

  function confirmRemoval() {
    Alert.alert(
      'Eliminare il profilo?',
      'Le sessioni attive saranno revocate e i dati applicabili eliminati.',
      [
        { text: 'Annulla', style: 'cancel' },
        {
          text: 'Elimina profilo',
          style: 'destructive',
          onPress: () => {
            const client = getRestClient();
            if (!client) return;
            void deleteMyProfile({ client, throwOnError: true })
              .then(() => router.replace('/access/'))
              .catch(() =>
                setError(
                  'La richiesta di cancellazione non è riuscita. Riprova.',
                ),
              );
          },
        },
      ],
    );
  }

  return (
    <ScrollView contentContainerStyle={styles.content}>
      <Text
        accessibilityRole="header"
        variant="headlineSmall"
        style={styles.title}
      >
        Profilo Supervisor
      </Text>
      {error ? (
        <StatusBanner
          title="Profilo non disponibile"
          message={error}
          tone="error"
        />
      ) : null}
      {profile ? (
        <>
          <Text>
            Nome verificato: {profile.givenName} {profile.familyName}
          </Text>
          <Text>Data di nascita: {profile.birthDate}</Text>
          <Text>Nome visualizzato: {profile.displayNickname}</Text>
          <Text>Lingua: {profile.locale}</Text>
        </>
      ) : null}
      <TextInput
        label="Nome visualizzato"
        value={nickname}
        onChangeText={setNickname}
        maxLength={40}
        accessibilityLabel="Nome visualizzato"
      />
      <TextInput
        label="Lingua"
        value={locale}
        onChangeText={setLocale}
        maxLength={20}
        accessibilityLabel="Lingua preferita"
      />
      <Text variant="bodySmall">
        I dati certificati SPID/CIE non sono modificabili.
      </Text>
      <AppButton
        disabled={!profile || busy || !nickname.trim() || locale.length < 2}
        onPress={() => void save()}
      >
        Salva modifiche
      </AppButton>
      <AppButton kind="secondary" disabled={busy} onPress={confirmRemoval}>
        Elimina account
      </AppButton>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  content: { gap: foundations.space.m, padding: foundations.space.l },
  title: { color: colors.text },
});
