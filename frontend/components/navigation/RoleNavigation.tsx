import { Link, usePathname, type Href } from 'expo-router';
import { MaterialDesignIcons } from '@react-native-vector-icons/material-design-icons';
import { Pressable, StyleSheet, useWindowDimensions, View } from 'react-native';
import { Text } from 'react-native-paper';
import { useState } from 'react';
import { colors, foundations, typography } from '../../src/design/theme';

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

export function RoleNavigation({ role }: { role: EchoRole }) {
  const pathname = usePathname();
  const { width } = useWindowDimensions();
  const [focusedHref, setFocusedHref] = useState<RoutePath | null>(null);
  const items = navigation[role];
  const sidebar =
    (role === 'helper' || role === 'supervisor') &&
    width >= foundations.breakpoints.expanded;

  return (
    <View
      style={[
        styles.navigation,
        sidebar ? styles.sidebar : styles.bottomNavigation,
      ]}
      role="navigation"
      accessibilityLabel={`Navigazione ${role}`}
    >
      {items.map((item) => {
        const selected =
          pathname.replace(/\/$/, '') === item.href.replace(/\/$/, '');
        return (
          <Link key={item.href} href={item.href} asChild>
            <Pressable
              accessibilityRole="link"
              accessibilityLabel={item.label}
              accessibilityState={{ selected }}
              onFocus={() => setFocusedHref(item.href)}
              onBlur={() => setFocusedHref(null)}
              style={StyleSheet.flatten([
                styles.link,
                sidebar && styles.sidebarLink,
                selected && styles.selected,
                focusedHref === item.href && styles.focused,
              ])}
            >
              <MaterialDesignIcons
                name={item.icon}
                size={22}
                color={selected ? colors.primary : colors.mutedText}
                accessible={false}
              />
              <Text style={[styles.label, selected && styles.selectedLabel]}>
                {item.label}
              </Text>
            </Pressable>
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
  sidebar: {
    alignItems: 'stretch',
    flexDirection: 'column',
    paddingHorizontal: foundations.space.s,
    paddingVertical: foundations.space.m,
  },
  link: {
    flex: 1,
    minWidth: 0,
    minHeight: foundations.minimumTarget,
    flexDirection: 'column',
    alignItems: 'center',
    justifyContent: 'center',
    gap: foundations.space.xs,
    paddingHorizontal: foundations.space.xs,
    borderRadius: foundations.radius.input,
  },
  sidebarLink: {
    flex: 0,
    flexDirection: 'row',
    justifyContent: 'flex-start',
    gap: foundations.space.s,
    paddingHorizontal: foundations.space.m,
  },
  selected: { backgroundColor: colors.background },
  focused: { borderWidth: 2, borderColor: colors.primary },
  label: { ...typography.caption, color: colors.mutedText },
  selectedLabel: { color: colors.primary },
});
