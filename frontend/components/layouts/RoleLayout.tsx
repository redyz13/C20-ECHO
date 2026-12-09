import { useEffect, type PropsWithChildren } from 'react';
import { Image, StyleSheet, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Text } from 'react-native-paper';
import { useQuery } from '@tanstack/react-query';
import { Link, router, usePathname } from 'expo-router';
import brandMark from '../../assets/logo_echo.png';
import { colors, foundations } from '../../src/design/theme';
import { mockup } from '../../src/design/mockup';
import { useViewportWidth } from '../../src/design/useViewportWidth';
import { MockupBackdrop } from './MockupSurface';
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
  const width = useViewportWidth();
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
  const desktop = width >= foundations.breakpoints.expanded;
  const sidebar = desktop && !logoutRoute;
  const roleLabel = {
    caller: 'Area Caller',
    guest: 'Safe Access Path',
    helper: 'Area Helper',
    supervisor: 'Area Supervisor',
  }[role];
  const logoutHref = role === 'guest' ? '/guest/logout/' : '/caller/logout/';

  function logoutAction(compact: boolean) {
    const button = (
      <AppButton
        kind="text"
        size="compact"
        icon="logout"
        inverted
        accessibilityLabel="Esci"
        disabled={inConversation}
      >
        {!compact ? 'Esci' : undefined}
      </AppButton>
    );
    return inConversation ? (
      button
    ) : (
      <Link href={logoutHref} asChild>
        {button}
      </Link>
    );
  }

  return (
    <SafeAreaView style={styles.safeArea}>
      <MockupBackdrop compact={!desktop} />
      {!sidebar ? (
        <View style={styles.top}>
          <RoleBrand label={roleLabel} compact />
          {!logoutRoute && !inConversation && session ? (
            <View style={styles.headerActions}>
              {role !== 'guest' ? (
                <NotificationCenter sessionId={session.sessionId} chrome />
              ) : null}
              {logoutAction(true)}
            </View>
          ) : null}
        </View>
      ) : null}
      <View style={[styles.body, sidebar && styles.withSidebar]}>
        {sidebar ? (
          <View style={styles.sidebar}>
            <View>
              <RoleBrand label={roleLabel} />
              <RoleNavigation
                role={role}
                placement="sidebar"
                mockupShell
                locked={inConversation}
              />
            </View>
            <View style={styles.sidebarFooter}>{logoutAction(false)}</View>
          </View>
        ) : null}
        <View style={styles.main} role="main">
          {sidebar && !inConversation && role !== 'guest' && session ? (
            <View style={styles.desktopActions}>
              <NotificationCenter sessionId={session.sessionId} chrome />
            </View>
          ) : null}
          {children}
        </View>
      </View>
      {!desktop && !logoutRoute ? (
        <View style={styles.mobileNavigation}>
          <RoleNavigation
            role={role}
            placement="bottom"
            mockupShell
            locked={inConversation}
          />
        </View>
      ) : null}
    </SafeAreaView>
  );
}

function RoleBrand({
  label,
  compact = false,
}: {
  label: string;
  compact?: boolean;
}) {
  return (
    <View style={compact ? styles.compactBrand : styles.railBrand}>
      <Image
        source={brandMark}
        resizeMode="contain"
        style={compact ? styles.mark : styles.railMark}
        accessible={false}
        aria-hidden
      />
      <Text
        style={compact ? styles.wordmarkCompact : styles.wordmark}
        accessibilityLabel="E.C.H.O."
      >
        E.C.H.O.
      </Text>
      {!compact ? <Text style={styles.expansion}>{label}</Text> : null}
    </View>
  );
}

const styles = StyleSheet.create({
  safeArea: { flex: 1, backgroundColor: mockup.canvas },
  top: {
    backgroundColor: mockup.rail,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    minHeight: 64,
    paddingHorizontal: foundations.space.l,
  },
  compactBrand: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: foundations.space.s,
  },
  railBrand: {
    alignItems: 'center',
    paddingTop: 36,
    paddingBottom: 38,
    gap: foundations.space.s,
  },
  railMark: { width: '64%', height: 148, marginBottom: foundations.space.s },
  mark: { width: 42, height: 42 },
  wordmark: {
    color: colors.surface,
    fontFamily: 'Roboto_600',
    fontSize: 33,
    lineHeight: 40,
  },
  wordmarkCompact: {
    color: colors.surface,
    fontFamily: 'Roboto_600',
    fontSize: 19,
    letterSpacing: 2,
  },
  expansion: {
    color: colors.surface,
    letterSpacing: 1.6,
    fontSize: 14,
    lineHeight: 20,
    textTransform: 'uppercase',
  },
  headerActions: { flexDirection: 'row', alignItems: 'center' },
  desktopActions: {
    position: 'absolute',
    top: 28,
    right: 28,
    zIndex: 2,
    backgroundColor: mockup.panel,
    borderRadius: 28,
  },
  body: { flex: 1, minHeight: 0, width: '100%', alignSelf: 'center' },
  withSidebar: {
    flexDirection: 'row',
    padding: foundations.space.l,
    gap: foundations.space.m,
  },
  sidebar: {
    width: '20%',
    minWidth: 188,
    maxWidth: 264,
    justifyContent: 'space-between',
    backgroundColor: mockup.rail,
    borderRadius: foundations.radius.large,
    paddingHorizontal: foundations.space.m,
  },
  sidebarFooter: {
    borderTopWidth: 1,
    borderColor: mockup.railSelected,
    paddingTop: foundations.space.s,
    paddingBottom: foundations.space.l,
  },
  main: { flex: 1, minWidth: 0, minHeight: 0 },
  mobileNavigation: {
    borderTopWidth: 1,
    borderColor: colors.hairline,
    backgroundColor: mockup.panel,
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
