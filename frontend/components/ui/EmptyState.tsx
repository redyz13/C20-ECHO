import { StyleSheet, View } from 'react-native';
import { Text } from 'react-native-paper';
import { colors, foundations } from '../../src/design/theme';

type EmptyStateProps = { title: string; message: string };

export function EmptyState({ title, message }: EmptyStateProps) {
  return (
    <View style={styles.state} accessibilityRole="summary">
      <Text variant="titleMedium" style={styles.title}>
        {title}
      </Text>
      <Text variant="bodyMedium" style={styles.message}>
        {message}
      </Text>
    </View>
  );
}

const styles = StyleSheet.create({
  state: {
    alignItems: 'center',
    gap: foundations.space.s,
    padding: foundations.space.l,
  },
  title: { color: colors.text, textAlign: 'center' },
  message: { color: colors.mutedText, textAlign: 'center' },
});
