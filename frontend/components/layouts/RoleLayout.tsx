import { useEffect, type PropsWithChildren } from 'react';
import { Image, StyleSheet, View, useWindowDimensions } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Text } from 'react-native-paper';
import { useQuery } from '@tanstack/react-query';
import { Link, router, usePathname } from 'expo-router';
import brandMark from '../../assets/logo_echo.png';
import { colors, foundations } from '../../src/design/theme';
import { getRestClient } from '../../src/api/client';
import { readSessionCredential } from '../../src/auth/session';
import { getAccessSession } from '../../src/generated/sdk.gen';
import { StatusBanner } from '../ui/StatusBanner';
import { LoadingState } from '../ui/LoadingState';
import { AppButton } from '../ui/AppButton';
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
  const pathname = usePathname();
  const logoutRoute = pathname.replace(/\/$/, '') === '/caller/logout';
  const sessionQuery = useQuery({
    queryKey: ['access-session'],
    queryFn: async () => {
      const client = getRestClient(await readSessionCredential());
      if (!client) throw new Error('Access API is not configured');
      const { data } = await getAccessSession({
        client,
        throwOnError: true,
      });
      return data;
    },
    retry: false,
  });
  const session = sessionQuery.data;
  const authorized =
    session !== undefined &&
    (logoutRoute
      ? session.mode === 'ORDINARY'
      : role === 'guest'
        ? session.mode === 'SAP_GUEST' && session.role === 'CALLER'
        : session.mode === 'ORDINARY' && session.role.toLowerCase() === role);

  useEffect(() => {
    if (sessionQuery.isPending) return;
    if (!session) {
      router.replace('/access/');
      return;
    }
    if (logoutRoute) return;
    if (session.mode === 'SAP_GUEST' && session.role === 'CALLER') {
      if (role !== 'guest') router.replace('/guest/');
      return;
    }
    if (session.mode === 'ORDINARY') {
      switch (session.role) {
        case 'CALLER':
          if (role !== 'caller') router.replace('/caller/');
          break;
        case 'HELPER':
          if (role !== 'helper') router.replace('/helper/');
          break;
        case 'SUPERVISOR':
          if (role !== 'supervisor') router.replace('/supervisor/');
          break;
      }
    }
  }, [logoutRoute, role, session, sessionQuery.isPending]);

  if (!authorized) {
    return (
      <SafeAreaView style={styles.safeArea}>
        {sessionQuery.isPending ? (
          <LoadingState label="Verifica della sessione" />
        ) : (
          <View style={styles.denied}>
            <StatusBanner
              title="Accesso non autorizzato"
              message="Questa area richiede una sessione valida e un ruolo verificato."
              tone="error"
            />
            <Link href="/access/" asChild>
              <AppButton>Vai alle informazioni di accesso</AppButton>
            </Link>
          </View>
        )}
      </SafeAreaView>
    );
  }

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
        {(role === 'helper' || role === 'supervisor') && !logoutRoute ? (
          <Link href="/caller/logout/" asChild>
            <AppButton kind="secondary">Esci</AppButton>
          </Link>
        ) : null}
      </View>
      <View style={[styles.body, desktopSidebar && styles.withSidebar]}>
        {desktopSidebar && !logoutRoute ? (
          <View style={styles.sidebar}>
            <RoleNavigation role={role} />
          </View>
        ) : null}
        <View style={styles.main} role="main">
          <RoleAccessGuardSlot>{children}</RoleAccessGuardSlot>
        </View>
      </View>
      {!desktopSidebar && !logoutRoute ? (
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
  denied: {
    flex: 1,
    justifyContent: 'center',
    padding: foundations.space.l,
    gap: foundations.space.m,
  },
});
