import type { PropsWithChildren, ReactNode } from 'react';
import {
  ScrollView,
  StyleSheet,
  View,
  type StyleProp,
  type ViewStyle,
} from 'react-native';
import { useViewportWidth } from '../../src/design/useViewportWidth';
import { Text } from 'react-native-paper';
import { colors, foundations } from '../../src/design/theme';
import { IconBadge, type EchoIcon } from '../ui/IconBadge';

export function AppPage({
  children,
  narrow = false,
  contentStyle,
}: PropsWithChildren<{
  narrow?: boolean;
  contentStyle?: StyleProp<ViewStyle>;
}>) {
  const width = useViewportWidth();
  const compact = width < foundations.breakpoints.medium;
  return (
    <ScrollView
      style={styles.scroll}
      contentContainerStyle={[
        styles.page,
        narrow && styles.reading,
        compact ? styles.compact : styles.expanded,
        contentStyle,
      ]}
      keyboardShouldPersistTaps="handled"
    >
      {children}
    </ScrollView>
  );
}

export function PageHeading({
  title,
  description,
  actions,
}: {
  title: string;
  description?: string;
  actions?: ReactNode;
}) {
  const width = useViewportWidth();
  return (
    <View style={styles.pageHeading}>
      <View style={styles.headingText}>
        <Text
          accessibilityRole="header"
          variant={
            width < foundations.breakpoints.medium
              ? 'headlineMedium'
              : 'headlineLarge'
          }
        >
          {title}
        </Text>
        {description ? (
          <Text style={styles.secondary} variant="bodyLarge">
            {description}
          </Text>
        ) : null}
      </View>
      {actions ? <View style={styles.headingActions}>{actions}</View> : null}
    </View>
  );
}

export function SectionHeading({
  title,
  description,
  icon,
}: {
  title: string;
  description?: string;
  icon?: EchoIcon;
}) {
  return (
    <View style={styles.sectionHeading}>
      {icon ? <IconBadge icon={icon} size={36} /> : null}
      <View style={styles.headingText}>
        <Text accessibilityRole="header" variant="titleLarge">
          {title}
        </Text>
        {description ? (
          <Text style={styles.secondary}>{description}</Text>
        ) : null}
      </View>
    </View>
  );
}

export const layoutStyles = StyleSheet.create({
  actions: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'center',
    gap: foundations.space.s,
  },
  stack: { gap: foundations.space.l, minWidth: 0 },
  columns: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: foundations.space.xl,
  },
  mainColumn: { flex: 2, minWidth: 0 },
  sideColumn: { flex: 1, minWidth: 0 },
  full: { width: '100%' },
  muted: { color: colors.mutedText },
  divider: { height: 1, backgroundColor: colors.hairline },
});

const styles = StyleSheet.create({
  scroll: { flex: 1, minHeight: 0 },
  page: {
    width: '100%',
    maxWidth: foundations.contentWidth,
    alignSelf: 'center',
    gap: foundations.space.xl,
  },
  reading: { maxWidth: foundations.readingWidth },
  compact: {
    padding: foundations.space.l,
    paddingTop: foundations.space.xl,
    paddingBottom: foundations.space.xxl,
  },
  expanded: { padding: foundations.space.xxl, paddingBottom: 52 },
  pageHeading: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'flex-end',
    gap: foundations.space.l,
  },
  headingText: { flex: 1, minWidth: 0, gap: foundations.space.xs },
  headingActions: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: foundations.space.s,
    flexWrap: 'wrap',
  },
  sectionHeading: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: foundations.space.m,
  },
  secondary: { color: colors.mutedText, maxWidth: 680 },
});
