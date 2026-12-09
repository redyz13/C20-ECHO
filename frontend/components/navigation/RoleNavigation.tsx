import { Link, usePathname, type Href } from 'expo-router';
import { MaterialDesignIcons } from '@react-native-vector-icons/material-design-icons/static';
import { Pressable, StyleSheet, useWindowDimensions, View } from 'react-native';
import { Text } from 'react-native-paper';
import { useState } from 'react';
import { colors, foundations, typography } from '../../src/design/theme';
import { mockup } from '../../src/design/mockup';

export type EchoRole = 'caller' | 'guest' | 'helper' | 'supervisor';
type RoutePath = Extract<Href, string>;
type NavigationItem = {
  label: string;
  href: RoutePath;
  icon:
    | 'view-dashboard'
    | 'account'
    | 'message-text'
    | 'logout'
    | 'calendar-clock'
    | 'account-group'
    | 'clipboard-text';
};

const navigation: Record<EchoRole, NavigationItem[]> = {
  caller: [
    { label: 'Inizio', href: '/caller/', icon: 'view-dashboard' },
    { label: 'Profilo', href: '/caller/profile/', icon: 'account' },
    { label: 'Richiesta', href: '/caller/request/', icon: 'message-text' },
    { label: 'Esci', href: '/caller/logout/', icon: 'logout' },
  ],
  guest: [
    { label: 'Area ospiti', href: '/guest/', icon: 'view-dashboard' },
    { label: 'Richiesta', href: '/guest/request/', icon: 'message-text' },
    { label: 'Esci', href: '/guest/logout/', icon: 'logout' },
  ],
  helper: [
    { label: 'Inizio', href: '/helper/', icon: 'view-dashboard' },
    {
      label: 'Disponibilità',
      href: '/helper/availability/',
      icon: 'calendar-clock',
    },
    { label: 'Profilo', href: '/helper/profile/', icon: 'account' },
  ],
  supervisor: [
    { label: 'Inizio', href: '/supervisor/', icon: 'view-dashboard' },
    {
      label: 'Helper',
      href: '/supervisor/helper-management/',
      icon: 'account-group',
    },
    { label: 'Report', href: '/supervisor/reporting/', icon: 'clipboard-text' },
    { label: 'Profilo', href: '/supervisor/profile/', icon: 'account' },
  ],
};

export function RoleNavigation({
  role,
  placement,
  mockupShell = false,
  locked = false,
}: {
  role: EchoRole;
  placement?: 'sidebar' | 'header' | 'bottom';
  mockupShell?: boolean;
  locked?: boolean;
}) {
  const pathname = usePathname();
  const { width } = useWindowDimensions();
  const [focusedHref, setFocusedHref] = useState<RoutePath | null>(null);
  const items = mockupShell
    ? navigation[role].filter(
        (item) =>
          item.label !== 'Esci' &&
          (role !== 'caller' || item.label !== 'Richiesta'),
      )
    : navigation[role];
  const sidebar =
    placement === 'sidebar' ||
    (!placement &&
      (role === 'helper' || role === 'supervisor') &&
      width >= foundations.breakpoints.expanded);
  const header = placement === 'header';
  const currentPath = pathname.replace(/\/$/, '');

  return (
    <View
      style={[
        styles.navigation,
        sidebar
          ? styles.sidebar
          : header
            ? styles.headerNavigation
            : styles.bottomNavigation,
      ]}
      role="navigation"
      accessibilityLabel={`Navigazione ${role}`}
    >
      {items.map((item) => {
        const itemPath = item.href.replace(/\/$/, '');
        const selected =
          currentPath === itemPath ||
          (itemPath !== `/${role}` && currentPath.startsWith(`${itemPath}/`)) ||
          (mockupShell &&
            itemPath === `/${role}` &&
            /^\/(caller|helper|guest)\/(request|session)(?:\/|$)/.test(
              currentPath,
            ));
        const dark = mockupShell && sidebar;
        const label =
          mockupShell && item.label === 'Inizio' ? 'Dashboard' : item.label;
        const control = (
          <Pressable
            accessibilityRole="link"
            accessibilityLabel={label}
            accessibilityState={{ selected, disabled: locked }}
            disabled={locked}
            onFocus={() => setFocusedHref(item.href)}
            onBlur={() => setFocusedHref(null)}
            style={StyleSheet.flatten([
              styles.link,
              !sidebar && !header && styles.bottomLink,
              sidebar && styles.sidebarLink,
              header && styles.headerLink,
              selected && (dark ? styles.selectedDark : styles.selected),
              focusedHref === item.href &&
                (dark ? styles.focusedDark : styles.focused),
            ])}
          >
            <MaterialDesignIcons
              name={item.icon}
              size={sidebar || header ? 20 : 21}
              color={
                dark ? colors.surface : selected ? mockup.rail : mockup.subdued
              }
              accessible={false}
              aria-hidden
            />
            <Text
              style={[
                styles.label,
                (header || sidebar) && styles.desktopLabel,
                selected && styles.selectedLabel,
                dark && styles.lightLabel,
              ]}
            >
              {label}
            </Text>
          </Pressable>
        );
        return locked ? (
          <View key={item.href} style={!sidebar && styles.bottomLink}>
            {control}
          </View>
        ) : (
          <Link key={item.href} href={item.href} asChild>
            {control}
          </Link>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  navigation: {
    width: '100%',
    alignItems: 'center',
    gap: foundations.space.xs,
    paddingVertical: foundations.space.xs,
  },
  bottomNavigation: {
    flexDirection: 'row',
    justifyContent: 'space-around',
    paddingHorizontal: foundations.space.xs,
  },
  headerNavigation: {
    flexDirection: 'row',
    width: 'auto',
    gap: foundations.space.xs,
  },
  sidebar: {
    alignItems: 'stretch',
    flexDirection: 'column',
    paddingHorizontal: foundations.space.s,
    paddingVertical: foundations.space.m,
  },
  link: {
    minWidth: 0,
    minHeight: foundations.minimumTarget,
    flexDirection: 'column',
    alignItems: 'center',
    justifyContent: 'center',
    gap: foundations.space.xs,
    paddingHorizontal: foundations.space.xs,
    borderRadius: foundations.radius.input,
    borderWidth: 2,
    borderColor: 'transparent',
  },
  bottomLink: { flex: 1 },
  sidebarLink: {
    flexDirection: 'row',
    justifyContent: 'flex-start',
    gap: foundations.space.s,
    paddingHorizontal: foundations.space.m,
  },
  headerLink: {
    flexShrink: 0,
    minWidth: 72,
    flexDirection: 'row',
    paddingHorizontal: foundations.space.m,
    gap: foundations.space.s,
  },
  selected: { backgroundColor: mockup.lavender },
  selectedDark: { backgroundColor: mockup.railSelected },
  focusedDark: { borderColor: colors.surface },
  lightLabel: { color: colors.surface },
  focused: { borderColor: colors.primary },
  label: { ...typography.caption, color: colors.mutedText },
  desktopLabel: typography.label,
  selectedLabel: { color: colors.primary },
});
