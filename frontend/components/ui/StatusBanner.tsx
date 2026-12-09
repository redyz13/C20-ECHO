import { StyleSheet, View } from 'react-native';
import { MaterialDesignIcons } from '@react-native-vector-icons/material-design-icons/static';
import { Text } from 'react-native-paper';
import { colors, foundations } from '../../src/design/theme';

type StatusBannerProps = {
  title: string;
  message: string;
  tone?: 'information' | 'success' | 'warning' | 'error';
};

const toneColors = {
  information: colors.primary,
  success: colors.success,
  warning: colors.warning,
  error: colors.danger,
} as const;

const toneBackgrounds = {
  information: colors.softSurface,
  success: colors.successSurface,
  warning: colors.warmSurface,
  error: colors.dangerSurface,
};

const toneIcons = {
  information: 'information',
  success: 'check-circle',
  warning: 'alert',
  error: 'alert-circle',
} as const;

export function StatusBanner({
  title,
  message,
  tone = 'information',
}: StatusBannerProps) {
  const color = toneColors[tone];
  return (
    <View
      accessibilityRole={tone === 'error' ? 'alert' : 'summary'}
      accessibilityLiveRegion={tone === 'error' ? 'assertive' : 'polite'}
      style={[
        styles.banner,
        { borderLeftColor: color, backgroundColor: toneBackgrounds[tone] },
      ]}
    >
      <MaterialDesignIcons
        name={toneIcons[tone]}
        size={24}
        color={color}
        accessible={false}
        aria-hidden
      />
      <View style={styles.copy}>
        <Text variant="titleSmall" style={{ color }}>
          {title}
        </Text>
        <Text variant="bodyMedium" style={styles.message}>
          {message}
        </Text>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  banner: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: foundations.space.s,
    padding: foundations.space.m,
    backgroundColor: colors.surface,
    borderLeftWidth: 4,
    borderRadius: foundations.radius.input,
  },
  copy: { flex: 1, gap: foundations.space.xs },
  message: { color: colors.text },
});
