import type { PropsWithChildren, ReactNode } from 'react';
import { ScrollView, StyleSheet, View } from 'react-native';
import { colors, foundations } from '../../src/design/theme';

type SessionLayoutProps = PropsWithChildren<{ actionRegion?: ReactNode }>;

export function SessionLayout({ children, actionRegion }: SessionLayoutProps) {
  return (
    <View style={styles.session}>
      <ScrollView
        style={styles.conversation}
        contentContainerStyle={styles.conversationContent}
        keyboardShouldPersistTaps="handled"
      >
        {children}
      </ScrollView>
      {actionRegion ? (
        <View
          style={styles.actionRegion}
          accessibilityLabel="Azioni della sessione"
        >
          {actionRegion}
        </View>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  session: { flex: 1, minHeight: 0, backgroundColor: colors.background },
  conversation: { flex: 1 },
  conversationContent: {
    flexGrow: 1,
    padding: foundations.space.l,
    paddingBottom: foundations.space.xl,
  },
  actionRegion: {
    padding: foundations.space.m,
    borderTopWidth: 1,
    borderTopColor: colors.border,
    backgroundColor: colors.surface,
  },
});
