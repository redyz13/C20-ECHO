import type { PropsWithChildren } from 'react';
import { Image, StyleSheet, View, useWindowDimensions } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Text } from 'react-native-paper';
import brandMark from '../../assets/logo_echo.png';
import { colors, foundations } from '../../src/design/theme';
import { StatusBanner } from '../ui/StatusBanner';
import { RoleNavigation, type EchoRole } from '../navigation/RoleNavigation';

type RoleLayoutProps = PropsWithChildren<{ role: EchoRole }>;

function RoleAccessGuardSlot({ children }: PropsWithChildren) {
  return (
    <View style={styles.accessArea}>
      <StatusBanner
        title="Area non operativa"
        message="Questi percorsi non verificano l’identità e non mostrano dati o azioni operative."
      />
      {children}
    </View>
  );
}

export function RoleLayout({ role, children }: RoleLayoutProps) {
  const { width } = useWindowDimensions();
  const desktopSidebar =
    (role === 'helper' || role === 'supervisor') &&
    width >= foundations.breakpoints.expanded;

  return (
    <SafeAreaView style={styles.safeArea}>
      <View style={styles.header}>
        <Image source={brandMark} style={styles.mark} accessible={false} />
        <View style={styles.brandCopy}>
          <Text variant="titleLarge" style={styles.brand}>
            E.C.H.O.
          </Text>
          <Text variant="labelSmall" style={styles.expansion}>
            Empathy, Connection, Help and Orientation
          </Text>
        </View>
      </View>
      <View style={[styles.body, desktopSidebar && styles.withSidebar]}>
        {desktopSidebar ? (
          <View style={styles.sidebar}>
            <RoleNavigation role={role} />
          </View>
        ) : null}
        <View style={styles.main} role="main">
          <RoleAccessGuardSlot>{children}</RoleAccessGuardSlot>
        </View>
      </View>
      {!desktopSidebar ? (
        <View style={styles.mobileNavigation}>
          <RoleNavigation role={role} />
        </View>
      ) : null}
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safeArea: { flex: 1, backgroundColor: colors.background },
  header: {
    minHeight: foundations.minimumTarget + foundations.space.m,
    flexDirection: 'row',
    alignItems: 'center',
    gap: foundations.space.s,
    paddingHorizontal: foundations.space.l,
    borderBottomWidth: 1,
    borderBottomColor: colors.border,
    backgroundColor: colors.surface,
  },
  mark: { width: 32, height: 32 },
  brandCopy: { flex: 1, minWidth: 0 },
  brand: { color: colors.text },
  expansion: { color: colors.mutedText, flexWrap: 'wrap' },
  body: { flex: 1, minHeight: 0 },
  withSidebar: { flexDirection: 'row' },
  sidebar: {
    width: 232,
    borderRightWidth: 1,
    borderRightColor: colors.border,
    backgroundColor: colors.surface,
  },
  main: { flex: 1, minWidth: 0 },
  accessArea: { flex: 1, minWidth: 0 },
  mobileNavigation: {
    borderTopWidth: 1,
    borderTopColor: colors.border,
    backgroundColor: colors.surface,
  },
});
