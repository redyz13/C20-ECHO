import { StyleSheet, View } from 'react-native';
import { Text, TextInput } from 'react-native-paper';
import { colors, foundations } from '../../src/design/theme';

export type AppFieldProps = {
  label: string;
  value?: string;
  onChangeText: (value: string) => void;
  error?: string;
  multiline?: boolean;
  editable?: boolean;
  maxLength?: number;
};

export function AppField({
  label,
  value,
  onChangeText,
  error,
  multiline = false,
  editable = true,
  maxLength,
}: AppFieldProps) {
  return (
    <View style={styles.container}>
      <TextInput
        mode="outlined"
        label={label}
        value={value}
        onChangeText={onChangeText}
        error={Boolean(error)}
        multiline={multiline}
        editable={editable}
        maxLength={maxLength}
        accessibilityLabel={label}
        accessibilityHint={error}
        style={multiline ? styles.multiline : undefined}
      />
      {error ? (
        <Text accessibilityRole="alert" style={styles.error}>
          {error}
        </Text>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  container: { gap: foundations.space.xs, minWidth: 0 },
  multiline: { minHeight: 112 },
  error: { color: colors.danger },
});
