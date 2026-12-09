import type { PropsWithChildren, ReactNode } from 'react';
import { KeyboardAvoidingView, Platform, StyleSheet, View } from 'react-native';
import { foundations } from '../../src/design/theme';

type SessionLayoutProps = PropsWithChildren<{
  header: ReactNode;
  actionRegion?: ReactNode;
  footer?: ReactNode;
}>;

export function SessionLayout({
  children,
  header,
  actionRegion,
  footer,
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
        {footer ? <View style={styles.footer}>{footer}</View> : null}
      </View>
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  viewport: { flex: 1, minHeight: 0, paddingHorizontal: foundations.space.l },
  session: {
    flex: 1,
    minHeight: 0,
    width: '100%',
    maxWidth: foundations.contentWidth,
    alignSelf: 'center',
  },
  header: {
    alignItems: 'center',
    paddingVertical: foundations.space.m,
  },
  body: { flex: 1, minHeight: 0 },
  footer: { paddingVertical: foundations.space.s },
  actions: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    justifyContent: 'center',
    alignItems: 'center',
    gap: foundations.space.s,
    paddingVertical: foundations.space.m,
  },
});
