import { Link, router } from 'expo-router';
import { useEffect, useState } from 'react';
import { Alert, ScrollView, StyleSheet } from 'react-native';
import { Text } from 'react-native-paper';
import { AppButton } from '../../../components/ui/AppButton';
import { StatusBanner } from '../../../components/ui/StatusBanner';
import { getApiErrorCode, getRestClient } from '../../../src/api/client';
import { deleteMyProfile, getMyProfile } from '../../../src/generated/sdk.gen';
import type { Profile } from '../../../src/generated/types.gen';
import { colors, foundations } from '../../../src/design/theme';

export default function CallerProfile() {
  const [profile, setProfile] = useState<Profile>();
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
        if (active) setProfile(data);
      })
      .catch(() => {
        if (active)
          setError('Non è stato possibile caricare il profilo. Riprova.');
      });
    return () => {
      active = false;
    };
  }, []);

  async function removeProfile() {
    const client = getRestClient();
    if (!client) return;
    setBusy(true);
    setError(undefined);
    try {
      await deleteMyProfile({ client, throwOnError: true });
      router.replace('/access/');
    } catch (failure) {
      const code = getApiErrorCode(failure);
      setError(
        code === 'ACCESS_DENIED'
          ? 'Non è stato possibile autorizzare la cancellazione.'
          : 'La richiesta di cancellazione non è riuscita. Riprova.',
      );
    } finally {
      setBusy(false);
    }
  }

  function confirmRemoval() {
    Alert.alert(
      'Eliminare il profilo?',
      'La richiesta revocherà le sessioni attive e avvierà la cancellazione dei dati applicabili.',
      [
        { text: 'Annulla', style: 'cancel' },
        {
          text: 'Elimina profilo',
          style: 'destructive',
          onPress: () => void removeProfile(),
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
        Profilo personale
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
          <Text variant="bodyLarge">
            Nome verificato: {profile.givenName} {profile.familyName}
          </Text>
          <Text variant="bodyLarge">Data di nascita: {profile.birthDate}</Text>
          <Text variant="bodyLarge">
            Età verificata:{' '}
            {profile.ageCategory === 'MINOR' ? 'minorenne' : 'maggiorenne'}
          </Text>
          <Text variant="bodyLarge">
            Nome visualizzato: {profile.displayNickname}
          </Text>
          <Text variant="bodyLarge">Lingua: {profile.locale}</Text>
          <Text variant="bodySmall" style={styles.note}>
            Nome e data di nascita provengono dall’identità verificata e non
            sono modificabili.
          </Text>
        </>
      ) : null}
      <Link href="/caller/profile/edit" asChild>
        <AppButton disabled={!profile}>
          Modifica nome visualizzato e lingua
        </AppButton>
      </Link>
      <AppButton kind="secondary" disabled={busy} onPress={confirmRemoval}>
        Elimina account
      </AppButton>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  content: { gap: foundations.space.m, padding: foundations.space.l },
  title: { color: colors.text },
  note: { color: colors.text },
});
