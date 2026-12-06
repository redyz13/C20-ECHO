import { StyleSheet, View } from 'react-native';
import { Text } from 'react-native-paper';
import { AppField, type AppFieldProps } from '../ui/AppField';
import {
  ConfirmationDialog,
  type ConfirmationDialogProps,
} from '../ui/ConfirmationDialog';
import { ErrorState } from '../ui/ErrorState';
import { EmptyState } from '../ui/EmptyState';
import { LoadingState } from '../ui/LoadingState';
import { colors, foundations } from '../../src/design/theme';

export function RouteShell({
  title,
  message = 'Questa funzione non è ancora disponibile. Non sono presenti dati o azioni operative.',
  state = 'unavailable',
  field,
  confirmation,
}: {
  title: string;
  message?: string;
  state?: 'unavailable' | 'loading' | 'error';
  field?: AppFieldProps;
  confirmation?: ConfirmationDialogProps;
}) {
  return (
    <View style={styles.content}>
      <Text
        accessibilityRole="header"
        variant="headlineSmall"
        style={styles.title}
      >
        {title}
      </Text>
      {state === 'loading' ? (
        <LoadingState />
      ) : state === 'error' ? (
        <ErrorState message={message} />
      ) : (
        <EmptyState title="Funzione non disponibile" message={message} />
      )}
      {field ? <AppField {...field} /> : null}
      {confirmation ? <ConfirmationDialog {...confirmation} /> : null}
    </View>
  );
}

const styles = StyleSheet.create({
  content: {
    flex: 1,
    minWidth: 0,
    gap: foundations.space.l,
    padding: foundations.space.l,
  },
  title: { color: colors.text },
});
