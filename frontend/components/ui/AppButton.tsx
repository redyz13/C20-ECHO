import type { PropsWithChildren } from 'react';
import { Button } from 'react-native-paper';
import { colors, foundations } from '../../src/design/theme';

type AppButtonProps = PropsWithChildren<{
  accessibilityLabel?: string;
  kind?: 'primary' | 'secondary' | 'critical';
  disabled?: boolean;
  onPress?: () => void;
}>;

export function AppButton({
  children,
  accessibilityLabel,
  kind = 'primary',
  disabled = false,
  onPress,
}: AppButtonProps) {
  const critical = kind === 'critical';
  return (
    <Button
      mode={kind === 'primary' || critical ? 'contained' : 'outlined'}
      buttonColor={critical ? colors.danger : undefined}
      textColor={critical ? colors.surface : undefined}
      disabled={disabled}
      onPress={onPress}
      style={{ minHeight: foundations.minimumTarget, justifyContent: 'center' }}
      contentStyle={{ minHeight: foundations.minimumTarget }}
      accessibilityRole="button"
      accessibilityLabel={accessibilityLabel}
    >
      {children}
    </Button>
  );
}
