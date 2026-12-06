import { StyleSheet, View } from 'react-native';
import { ActivityIndicator, Text } from 'react-native-paper';
import { colors, foundations } from '../../src/design/theme';

export function LoadingState({
  label = 'Caricamento in corso',
}: {
  label?: string;
}) {
  return (
    <View style={styles.state} accessibilityLiveRegion="polite">
      <ActivityIndicator color={colors.primary} />
      <Text accessibilityRole="progressbar" style={styles.label}>
        {label}
      </Text>
    </View>
  );
}

const styles = StyleSheet.create({
  state: {
    minHeight: foundations.minimumTarget,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: foundations.space.s,
  },
  label: { color: colors.text },
});
