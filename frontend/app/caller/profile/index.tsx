import { MaterialDesignIcons } from '@react-native-vector-icons/material-design-icons/static';
import { Link } from 'expo-router';
import { useEffect, useState } from 'react';
import { StyleSheet, View } from 'react-native';
import { Text } from 'react-native-paper';
import {
  ProfileDeletion,
  ProfileValue,
} from '../../../components/profile/ProfileDetails';
import { AppPage } from '../../../components/layouts/AppPage';
import { MockupPanel } from '../../../components/layouts/MockupSurface';
import { AppButton } from '../../../components/ui/AppButton';
import { LoadingState } from '../../../components/ui/LoadingState';
import { StatusBanner } from '../../../components/ui/StatusBanner';
import { getRestClient } from '../../../src/api/client';
import { readSessionCredential } from '../../../src/auth/session';
import { mockup } from '../../../src/design/mockup';
import { colors, foundations } from '../../../src/design/theme';
import { useViewportWidth } from '../../../src/design/useViewportWidth';
import { getMyProfile } from '../../../src/generated/sdk.gen';
import type { Profile } from '../../../src/generated/types.gen';

export default function CallerProfile() {
  const desktop = useViewportWidth() >= foundations.breakpoints.expanded;
  const [expanded, setExpanded] = useState<'preferences' | 'privacy'>();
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

  const birthDate = profile?.birthDate.replace(
    /^(\d{4})-(\d{2})-(\d{2})$/,
    '$3/$2/$1',
  );
  return (
    <AppPage contentStyle={desktop ? styles.desktop : styles.compact}>
      <View style={[styles.heading, !desktop && styles.headingCompact]}>
        <View style={[styles.avatar, desktop && styles.avatarWide]} aria-hidden>
          <MaterialDesignIcons
            name="account"
            size={desktop ? 68 : 46}
            color={mockup.rail}
          />
        </View>
        <Text
          accessibilityRole="header"
          variant={desktop ? 'displaySmall' : 'headlineSmall'}
          style={styles.headingText}
        >
          Profilo
        </Text>
      </View>
      {error ? (
        <StatusBanner
          title="Profilo non disponibile"
          message={error}
          tone="error"
        />
      ) : profile ? (
        <View style={desktop ? styles.columns : styles.column}>
          <View style={[styles.column, desktop && styles.columnWide]}>
            <MockupPanel
              light
              title="Identità verificata"
              icon="card-account-details-outline"
            >
              <ProfileValue label="Nome" value={profile.givenName} />
              <ProfileValue label="Cognome" value={profile.familyName} />
              <ProfileValue
                label="Data di nascita"
                value={birthDate ?? profile.birthDate}
              />
              <ProfileValue
                label="Età verificata"
                value={
                  profile.ageCategory === 'MINOR' ? 'Minorenne' : 'Maggiorenne'
                }
              />
              <Text variant="bodySmall" style={styles.note}>
                Questi dati provengono dall’identità verificata.
              </Text>
            </MockupPanel>
            {desktop ? <PrivacyPanel /> : null}
          </View>
          <View style={[styles.column, desktop && styles.columnWide]}>
            {!desktop ? (
              <AppButton
                kind="secondary"
                icon={
                  expanded === 'preferences' ? 'chevron-up' : 'chevron-down'
                }
                accessibilityState={{ expanded: expanded === 'preferences' }}
                onPress={() =>
                  setExpanded(
                    expanded === 'preferences' ? undefined : 'preferences',
                  )
                }
              >
                Preferenze
              </AppButton>
            ) : null}
            {desktop || expanded === 'preferences' ? (
              <MockupPanel
                light
                title={desktop ? 'Preferenze' : undefined}
                icon="tune-variant"
              >
                <ProfileValue
                  label="Nome visualizzato"
                  value={profile.displayNickname}
                />
                <ProfileValue
                  label="Lingua"
                  value={profile.locale.replace(/^it(?:-IT)?$/i, 'Italiano')}
                />
                <Link href="/caller/profile/edit" asChild>
                  <AppButton kind="secondary" icon="pencil-outline">
                    Modifica
                  </AppButton>
                </Link>
              </MockupPanel>
            ) : null}
            {!desktop ? (
              <>
                <AppButton
                  kind="secondary"
                  icon={expanded === 'privacy' ? 'chevron-up' : 'chevron-down'}
                  accessibilityState={{ expanded: expanded === 'privacy' }}
                  onPress={() =>
                    setExpanded(expanded === 'privacy' ? undefined : 'privacy')
                  }
                >
                  Privacy e sicurezza
                </AppButton>
                {expanded === 'privacy' ? <PrivacyPanel /> : null}
              </>
            ) : null}
            <MockupPanel>
              <ProfileDeletion />
            </MockupPanel>
          </View>
        </View>
      ) : (
        <LoadingState label="Caricamento profilo" />
      )}
    </AppPage>
  );
}

function PrivacyPanel() {
  return (
    <MockupPanel light title="Privacy e sicurezza" icon="shield-check-outline">
      <View style={styles.privacyRow}>
        <MaterialDesignIcons
          name="check-circle-outline"
          color={colors.surface}
          size={22}
          aria-hidden
        />
        <Text style={styles.privacyCopy}>
          Nelle sessioni di ascolto usi uno pseudonimo.
        </Text>
      </View>
      <View style={styles.privacyRow}>
        <MaterialDesignIcons
          name="check-circle-outline"
          color={colors.surface}
          size={22}
          aria-hidden
        />
        <Text style={styles.privacyCopy}>
          Le conversazioni non vengono conservate in modo permanente.
        </Text>
      </View>
      <Link href="/guide/" asChild>
        <AppButton kind="text">Guida e privacy</AppButton>
      </Link>
    </MockupPanel>
  );
}

const styles = StyleSheet.create({
  desktop: { paddingTop: 54, paddingHorizontal: 36, maxWidth: 1420, gap: 30 },
  compact: { paddingTop: foundations.space.l, gap: foundations.space.l },
  heading: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: foundations.space.l,
    paddingRight: 56,
  },
  headingCompact: {
    backgroundColor: mockup.selected,
    paddingHorizontal: foundations.space.l,
    borderRadius: foundations.radius.card,
  },
  headingText: { color: mockup.rail, flexShrink: 1, fontWeight: '700' },
  avatar: {
    width: 76,
    height: 76,
    borderRadius: 38,
    backgroundColor: mockup.selected,
    alignItems: 'center',
    justifyContent: 'center',
  },
  avatarWide: { width: 106, height: 106, borderRadius: 53 },
  columns: {
    flexDirection: 'row',
    gap: foundations.space.l,
    alignItems: 'flex-start',
  },
  column: { minWidth: 0, gap: foundations.space.l },
  columnWide: { flex: 1 },
  note: { color: mockup.subdued },
  privacyRow: {
    flexDirection: 'row',
    alignItems: 'center',
    padding: foundations.space.s,
    gap: foundations.space.s,
    backgroundColor: mockup.outgoing,
    borderRadius: foundations.radius.input,
  },
  privacyCopy: { flex: 1, minWidth: 0, color: colors.surface },
});
