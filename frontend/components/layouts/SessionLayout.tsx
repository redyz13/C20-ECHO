import type { PropsWithChildren, ReactNode } from 'react';
import { KeyboardAvoidingView, Platform, StyleSheet, View } from 'react-native';
import { colors, foundations } from '../../src/design/theme';

type SessionLayoutProps = PropsWithChildren<{
  header: ReactNode;
  actionRegion?: ReactNode;
}>;

export function SessionLayout({
  children,
  header,
  actionRegion,
}: SessionLayoutProps) {
  return (
    <KeyboardAvoidingView
      behavior={Platform.OS === 'ios' ? 'padding' : undefined}
      style={styles.viewport}
    >
      <View style={styles.session}>
        <View style={styles.header}>{header}</View>
        <View style={styles.body}>{children}</View>
        {actionRegion ? (
          <View
            style={styles.actions}
            accessibilityLabel="Azioni della sessione"
          >
            {actionRegion}
          </View>
        ) : null}
      </View>
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  viewport: { flex: 1, minHeight: 0, backgroundColor: colors.softSurface },
  session: {
    flex: 1,
    minHeight: 0,
    width: '100%',
    maxWidth: foundations.contentWidth,
    alignSelf: 'center',
    backgroundColor: colors.surface,
    borderLeftWidth: 1,
    borderRightWidth: 1,
    borderColor: colors.hairline,
  },
  header: {
    padding: foundations.space.l,
    borderBottomWidth: 1,
    borderColor: colors.hairline,
  },
  body: { flex: 1, minHeight: 0 },
  actions: {
    alignItems: 'flex-end',
    paddingVertical: foundations.space.s,
    paddingHorizontal: foundations.space.l,
    borderTopWidth: 1,
    borderColor: colors.hairline,
    backgroundColor: colors.surface,
  },
});
