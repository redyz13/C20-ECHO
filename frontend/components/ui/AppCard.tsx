import type { PropsWithChildren } from 'react';
import { StyleSheet, View, type ViewStyle } from 'react-native';
import { Card } from 'react-native-paper';
import { colors, foundations } from '../../src/design/theme';

export function AppCard({
  children,
  style,
}: PropsWithChildren<{ style?: ViewStyle }>) {
  return (
    <Card mode="elevated" style={[styles.card, style]}>
      <View style={styles.content}>{children}</View>
    </Card>
  );
}

const styles = StyleSheet.create({
  card: {
    backgroundColor: colors.surface,
    borderRadius: foundations.radius.card,
    elevation: foundations.cardElevation,
  },
  content: { padding: foundations.space.l, gap: foundations.space.s },
});
