import { MaterialDesignIcons } from '@react-native-vector-icons/material-design-icons/static';
import type { ComponentProps } from 'react';
import { StyleSheet, View } from 'react-native';
import { colors, foundations } from '../../src/design/theme';

export type EchoIcon = ComponentProps<typeof MaterialDesignIcons>['name'];

const tones = {
  brand: { background: colors.tint, foreground: colors.primary },
  neutral: { background: colors.softSurface, foreground: colors.mutedText },
  warning: { background: colors.warmSurface, foreground: colors.warning },
  critical: { background: colors.dangerSurface, foreground: colors.danger },
  success: { background: colors.successSurface, foreground: colors.success },
};

export function IconBadge({
  icon,
  tone = 'brand',
  size = 44,
}: {
  icon: EchoIcon;
  tone?: keyof typeof tones;
  size?: number;
}) {
  const palette = tones[tone];
  return (
    <View
      accessible={false}
      style={[
        styles.badge,
        { width: size, height: size, backgroundColor: palette.background },
      ]}
    >
      <MaterialDesignIcons
        accessible={false}
        aria-hidden
        name={icon}
        size={size <= 36 ? 18 : 23}
        color={palette.foreground}
      />
    </View>
  );
}

const styles = StyleSheet.create({
  badge: {
    alignItems: 'center',
    justifyContent: 'center',
    borderRadius: foundations.radius.card,
    flexShrink: 0,
  },
});
