import { StyleSheet, View } from 'react-native';
import { Text } from 'react-native-paper';
import { colors, foundations } from '../../src/design/theme';
import type { Profile } from '../../src/generated/types.gen';
import { DeleteAccountButton } from './DeleteAccountButton';

function displayDate(date: string) {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(date);
  return match ? `${match[3]}/${match[2]}/${match[1]}` : date;
}

export function ProfileValue({
  label,
  value,
}: {
  label: string;
  value: string;
}) {
  return (
    <View style={styles.row}>
      <Text variant="bodySmall" style={[styles.muted, styles.fieldLabel]}>
        {label}
      </Text>
      <Text variant="bodyMedium" style={styles.value}>
        {value}
      </Text>
    </View>
  );
}

export function ProfileIdentity({
  profile,
  role,
}: {
  profile: Profile;
  role: 'Caller' | 'Helper' | 'Supervisor';
}) {
  const initial =
    Array.from(profile.displayNickname.trim())[0]?.toLocaleUpperCase('it-IT') ??
    'E';
  return (
    <View style={styles.identity}>
      <View style={styles.person}>
        <View
          accessibilityElementsHidden
          importantForAccessibility="no-hide-descendants"
          aria-hidden
          style={styles.avatar}
        >
          <Text variant="headlineSmall" style={styles.initial}>
            {initial}
          </Text>
        </View>
        <View style={styles.name}>
          <Text accessibilityRole="header" variant="headlineSmall">
            {profile.displayNickname}
          </Text>
          <Text variant="bodySmall" style={styles.muted}>
            {role}
          </Text>
        </View>
      </View>
      <View>
        <Text
          accessibilityRole="header"
          variant="titleMedium"
          style={styles.sectionTitle}
        >
          Identità verificata
        </Text>
        <ProfileValue
          label="Nome verificato"
          value={`${profile.givenName} ${profile.familyName}`}
        />
        <ProfileValue
          label="Data di nascita"
          value={displayDate(profile.birthDate)}
        />
        {role === 'Caller' ? (
          <ProfileValue
            label="Età verificata"
            value={
              profile.ageCategory === 'MINOR' ? 'Minorenne' : 'Maggiorenne'
            }
          />
        ) : null}
        <Text variant="bodySmall" style={styles.note}>
          Questi dati provengono dall’identità verificata.
        </Text>
      </View>
    </View>
  );
}

export function ProfileDeletion({ disabled }: { disabled?: boolean }) {
  return (
    <View style={styles.deletion}>
      <Text accessibilityRole="header" variant="titleMedium">
        Chiusura dell’account
      </Text>
      <DeleteAccountButton disabled={disabled} />
    </View>
  );
}

const styles = StyleSheet.create({
  identity: { gap: foundations.space.xl },
  person: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: foundations.space.m,
  },
  avatar: {
    width: 58,
    height: 58,
    alignItems: 'center',
    justifyContent: 'center',
    borderRadius: 29,
    backgroundColor: colors.tint,
  },
  initial: { color: colors.primary },
  name: { flex: 1, minWidth: 0 },
  sectionTitle: { marginBottom: foundations.space.s },
  row: {
    borderTopWidth: 1,
    borderColor: colors.hairline,
    paddingVertical: foundations.space.m,
    gap: foundations.space.s,
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'baseline',
  },
  value: { flexBasis: 170, flexGrow: 1, minWidth: 0 },
  muted: { color: colors.mutedText },
  fieldLabel: { flexBasis: 122 },
  note: { color: colors.mutedText, marginTop: foundations.space.s },
  deletion: {
    borderTopWidth: 1,
    borderColor: colors.hairline,
    paddingTop: foundations.space.l,
    gap: foundations.space.s,
  },
});
