import type { PropsWithChildren } from 'react';
import { StyleSheet, View, type StyleProp, type ViewStyle } from 'react-native';
import { Card } from 'react-native-paper';
import { colors, foundations } from '../../src/design/theme';

type AppCardProps = PropsWithChildren<{
  style?: StyleProp<ViewStyle>;
  contentStyle?: StyleProp<ViewStyle>;
  tone?: 'surface' | 'brand' | 'warm';
}>;

export function AppCard({
  children,
  style,
  contentStyle,
  tone = 'surface',
}: AppCardProps) {
  return (
    <Card
      mode={tone === 'surface' ? 'outlined' : 'contained'}
      style={[
        styles.card,
        tone === 'brand' && styles.brand,
        tone === 'warm' && styles.warm,
        style,
      ]}
    >
      <View style={[styles.content, contentStyle]}>{children}</View>
    </Card>
  );
}

const styles = StyleSheet.create({
  card: {
    minWidth: 0,
    backgroundColor: colors.surface,
    borderColor: colors.hairline,
    borderRadius: foundations.radius.large,
  },
  brand: { backgroundColor: colors.tint },
  warm: { backgroundColor: colors.warmSurface, borderColor: colors.hairline },
  content: {
    padding: 20,
    gap: foundations.space.m,
    minWidth: 0,
  },
});
