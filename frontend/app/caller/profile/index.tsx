import { Link } from 'expo-router';
import { useEffect, useState } from 'react';
import { View } from 'react-native';
import { Text } from 'react-native-paper';
import {
  ProfileDeletion,
  ProfileIdentity,
  ProfileValue,
} from '../../../components/profile/ProfileDetails';
import {
  AppPage,
  PageHeading,
  layoutStyles,
} from '../../../components/layouts/AppPage';
import { AppCard } from '../../../components/ui/AppCard';
import { AppButton } from '../../../components/ui/AppButton';
import { LoadingState } from '../../../components/ui/LoadingState';
import { readSessionCredential } from '../../../src/auth/session';
import { StatusBanner } from '../../../components/ui/StatusBanner';
import { getRestClient } from '../../../src/api/client';
import { getMyProfile } from '../../../src/generated/sdk.gen';
import type { Profile } from '../../../src/generated/types.gen';

export default function CallerProfile() {
  const [profile, setProfile] = useState<Profile>();
  const [error, setError] = useState<string>();

  useEffect(() => {
    let active = true;
    void readSessionCredential()
      .then((credential) => {
        const client = getRestClient(credential);
        if (!client) throw new Error('Profile API unavailable');
        return getMyProfile({ client, throwOnError: true });
      })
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

  return (
    <AppPage narrow>
      <PageHeading title="Profilo personale" />
      {error ? (
        <StatusBanner
          title="Profilo non disponibile"
          message={error}
          tone="error"
        />
      ) : profile ? (
        <AppCard>
          <ProfileIdentity profile={profile} role="Caller" />
          <View style={layoutStyles.divider} />
          <View style={layoutStyles.stack}>
            <View style={layoutStyles.actions}>
              <Text accessibilityRole="header" variant="titleMedium">
                Preferenze
              </Text>
              <Link href="/caller/profile/edit" asChild>
                <AppButton
                  kind="secondary"
                  size="compact"
                  icon="pencil-outline"
                >
                  Modifica
                </AppButton>
              </Link>
            </View>
            <View>
              <ProfileValue
                label="Nome visualizzato"
                value={profile.displayNickname}
              />
              <ProfileValue
                label="Lingua"
                value={profile.locale.replace(/^it(?:-IT)?$/i, 'Italiano')}
              />
            </View>
          </View>
          <ProfileDeletion />
        </AppCard>
      ) : (
        <LoadingState label="Caricamento profilo" />
      )}
    </AppPage>
  );
}
