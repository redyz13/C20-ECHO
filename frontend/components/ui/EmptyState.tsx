import { StyleSheet, View } from 'react-native';
import { Text } from 'react-native-paper';
import { colors, foundations } from '../../src/design/theme';
import { IconBadge, type EchoIcon } from './IconBadge';

type EmptyStateProps = { title: string; message?: string; icon?: EchoIcon };

export function EmptyState({
  title,
  message,
  icon = 'inbox',
}: EmptyStateProps) {
  return (
    <View style={styles.state} accessibilityRole="summary">
      <IconBadge icon={icon} tone="neutral" size={40} />
      <View style={styles.copy}>
        <Text variant="titleMedium">{title}</Text>
        {message ? <Text style={styles.message}>{message}</Text> : null}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  state: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: foundations.space.m,
    padding: foundations.space.l,
    borderRadius: foundations.radius.card,
    backgroundColor: colors.softSurface,
  },
  copy: { gap: foundations.space.xs, flex: 1, minWidth: 0 },
  message: { color: colors.mutedText },
});
