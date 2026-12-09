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
import { NotificationCenter } from '../navigation/NotificationCenter';

type RoleLayoutProps = PropsWithChildren<{ role: EchoRole }>;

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
    refetchOnMount: 'always',
  });
  const waitingForSession =
    sessionQuery.isPending || !sessionQuery.isFetchedAfterMount;
  const session = waitingForSession ? undefined : sessionQuery.data;
  const authorized =
    session !== undefined &&
    (logoutRoute
      ? session.mode === 'ORDINARY'
      : role === 'guest'
        ? session.mode === 'SAP_GUEST' && session.role === 'CALLER'
        : session.mode === 'ORDINARY' && session.role.toLowerCase() === role);

  useEffect(() => {
    if (waitingForSession) return;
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
  }, [logoutRoute, role, session, waitingForSession]);

  if (!authorized) {
    return (
      <SafeAreaView style={styles.safeArea}>
        {waitingForSession ? (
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

  const inConversation = /\/session\/?$/.test(pathname);
  const operational = role === 'helper' || role === 'supervisor';
  const desktop = width >= foundations.breakpoints.expanded;
  const showNavigation = !logoutRoute && !inConversation;
  const sidebar = showNavigation && operational && desktop;
  const headerNavigation = showNavigation && !operational && desktop;
  const roleLabel = {
    caller: 'Area personale',
    guest: 'Safe Access Path',
    helper: 'Area Helper',
    supervisor: 'Area Supervisor',
  }[role];

  return (
    <SafeAreaView style={styles.safeArea}>
      <View style={styles.top}>
        <View style={[styles.header, sidebar && styles.operatorHeader]}>
          <View style={styles.identity}>
            <Image
              source={brandMark}
              resizeMode="contain"
              style={styles.mark}
              accessible={false}
            />
            <View>
              <Text variant="titleMedium" style={styles.brand}>
                E.C.H.O.
              </Text>
              <Text variant="labelSmall" style={styles.expansion}>
                {roleLabel}
              </Text>
            </View>
          </View>
          {headerNavigation ? (
            <RoleNavigation role={role} placement="header" />
          ) : null}
          {showNavigation && role !== 'guest' && session ? (
            <NotificationCenter sessionId={session.sessionId} />
          ) : null}
          {showNavigation && operational && !sidebar ? (
            <Link href="/caller/logout/" asChild>
              <AppButton kind="text">Esci</AppButton>
            </Link>
          ) : null}
        </View>
      </View>
      <View style={[styles.body, sidebar && styles.withSidebar]}>
        {sidebar ? (
          <View style={styles.sidebar}>
            <RoleNavigation role={role} placement="sidebar" />
            <View style={styles.sidebarFooter}>
              <Link href="/caller/logout/" asChild>
                <AppButton kind="text" icon="logout">
                  Esci
                </AppButton>
              </Link>
            </View>
          </View>
        ) : null}
        <View style={styles.main} role="main">
          {children}
        </View>
      </View>
      {showNavigation && !desktop ? (
        <View style={styles.mobileNavigation}>
          <RoleNavigation role={role} placement="bottom" />
        </View>
      ) : null}
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safeArea: { flex: 1, backgroundColor: colors.softSurface },
  top: {
    backgroundColor: colors.surface,
    borderBottomWidth: 1,
    borderColor: colors.hairline,
  },
  header: {
    alignSelf: 'center',
    width: '100%',
    maxWidth: foundations.contentWidth,
    minHeight: 64,
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    gap: foundations.space.s,
    paddingHorizontal: foundations.space.l,
  },
  operatorHeader: {
    maxWidth: '100%',
    paddingHorizontal: foundations.space.xl,
  },
  identity: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: foundations.space.s,
    flexShrink: 1,
  },
  mark: { width: 34, height: 34 },
  brand: { color: colors.text },
  expansion: { color: colors.mutedText },
  body: { flex: 1, minHeight: 0, width: '100%', alignSelf: 'center' },
  withSidebar: { flexDirection: 'row' },
  sidebar: {
    width: foundations.railWidth,
    justifyContent: 'space-between',
    borderRightWidth: 1,
    borderColor: colors.hairline,
    backgroundColor: colors.surface,
  },
  sidebarFooter: {
    alignItems: 'flex-start',
    borderTopWidth: 1,
    borderColor: colors.hairline,
    padding: foundations.space.m,
  },
  main: { flex: 1, minWidth: 0, minHeight: 0 },
  mobileNavigation: {
    borderTopWidth: 1,
    borderColor: colors.hairline,
    backgroundColor: colors.surface,
  },
  denied: {
    flex: 1,
    width: '100%',
    maxWidth: foundations.readingWidth,
    alignSelf: 'center',
    justifyContent: 'center',
    padding: foundations.space.l,
    gap: foundations.space.m,
  },
});
