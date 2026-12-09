import { useEffect, useState } from 'react';
import { View } from 'react-native';
import { Text, TextInput } from 'react-native-paper';
import { AppPage, PageHeading, layoutStyles } from '../layouts/AppPage';
import { AppCard } from '../ui/AppCard';
import { AppButton } from '../ui/AppButton';
import { ProfileDeletion, ProfileIdentity } from './ProfileDetails';
import { LoadingState } from '../ui/LoadingState';
import { readSessionCredential } from '../../src/auth/session';
import { StatusBanner } from '../ui/StatusBanner';
import { getRestClient } from '../../src/api/client';
import { getMyProfile, updateMyProfile } from '../../src/generated/sdk.gen';
import type { Profile } from '../../src/generated/types.gen';

export function EditableProfilePage({
  role,
}: {
  role: 'Helper' | 'Supervisor';
}) {
  const [profile, setProfile] = useState<Profile>();
  const [nickname, setNickname] = useState('');
  const [locale, setLocale] = useState('');
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let active = true;
    void readSessionCredential()
      .then((credential) => {
        const client = getRestClient(credential);
        if (!client) throw new Error('Profile API unavailable');
        return getMyProfile({ client, throwOnError: true });
      })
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
    if (!profile || busy) return;
    setBusy(true);
    setError(undefined);
    try {
      const client = getRestClient(await readSessionCredential());
      if (!client) throw new Error('Profile API unavailable');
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

  return (
    <AppPage narrow>
      <PageHeading title={`Profilo ${role}`} />
      {error ? (
        <StatusBanner
          title={profile ? 'Modifiche non salvate' : 'Profilo non disponibile'}
          message={error}
          tone="error"
        />
      ) : null}
      {profile ? (
        <AppCard>
          <ProfileIdentity profile={profile} role={role} />
          <View style={layoutStyles.divider} />
          <Text accessibilityRole="header" variant="titleMedium">
            Preferenze
          </Text>
          <TextInput
            mode="outlined"
            label="Nome visualizzato"
            value={nickname}
            onChangeText={setNickname}
            maxLength={40}
            accessibilityLabel="Nome visualizzato"
            editable={!busy}
          />
          <TextInput
            mode="outlined"
            label="Lingua"
            value={locale}
            onChangeText={setLocale}
            maxLength={20}
            accessibilityLabel="Lingua preferita"
            editable={!busy}
          />
          <AppButton
            disabled={
              !nickname.trim() ||
              locale.length < 2 ||
              (nickname === profile.displayNickname &&
                locale === profile.locale)
            }
            loading={busy}
            onPress={() => void save()}
          >
            Salva modifiche
          </AppButton>
          <ProfileDeletion disabled={busy} />
        </AppCard>
      ) : !error ? (
        <LoadingState label="Caricamento profilo" />
      ) : null}
    </AppPage>
  );
}
