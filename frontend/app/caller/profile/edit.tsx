import { router } from 'expo-router';
import { useEffect, useState } from 'react';
import { ScrollView, StyleSheet } from 'react-native';
import { Text, TextInput } from 'react-native-paper';
import { AppButton } from '../../../components/ui/AppButton';
import { StatusBanner } from '../../../components/ui/StatusBanner';
import { getRestClient } from '../../../src/api/client';
import { getMyProfile, updateMyProfile } from '../../../src/generated/sdk.gen';
import type { Profile, ProfileUpdate } from '../../../src/generated/types.gen';
import { colors, foundations } from '../../../src/design/theme';

export default function EditCallerProfile() {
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
        if (active)
          setError('Non è stato possibile caricare il profilo da modificare.');
      });
    return () => {
      active = false;
    };
  }, []);

  async function save() {
    const client = getRestClient();
    if (!client || !profile) return;
    const body: ProfileUpdate = {};
    if (nickname !== profile.displayNickname) body.displayNickname = nickname;
    if (locale !== profile.locale) body.locale = locale;
    if (!Object.keys(body).length) {
      router.back();
      return;
    }
    setBusy(true);
    setError(undefined);
    try {
      await updateMyProfile({ client, body, throwOnError: true });
      router.replace('/caller/profile/');
    } catch {
      setError(
        'Modifica non valida o non salvata. Controlla i campi e riprova.',
      );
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
        Modifica profilo
      </Text>
      {error ? (
        <StatusBanner
          title="Modifica non completata"
          message={error}
          tone="error"
        />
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
      <Text variant="bodySmall" style={styles.note}>
        I dati certificati SPID/CIE sono di sola lettura.
      </Text>
      <AppButton
        disabled={!profile || busy || !nickname.trim() || locale.length < 2}
        onPress={() => void save()}
      >
        Salva modifiche
      </AppButton>
      <AppButton kind="secondary" disabled={busy} onPress={() => router.back()}>
        Annulla
      </AppButton>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  content: { gap: foundations.space.m, padding: foundations.space.l },
  title: { color: colors.text },
  note: { color: colors.text },
});
