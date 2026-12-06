import { Portal, Dialog, Button, Text } from 'react-native-paper';
import { colors } from '../../src/design/theme';

export type ConfirmationDialogProps = {
  visible: boolean;
  title: string;
  message: string;
  confirmLabel?: string;
  onConfirm: () => void;
  onDismiss: () => void;
};

export function ConfirmationDialog({
  visible,
  title,
  message,
  confirmLabel = 'Conferma',
  onConfirm,
  onDismiss,
}: ConfirmationDialogProps) {
  return (
    <Portal>
      <Dialog visible={visible} onDismiss={onDismiss}>
        <Dialog.Title>{title}</Dialog.Title>
        <Dialog.Content>
          <Text>{message}</Text>
        </Dialog.Content>
        <Dialog.Actions>
          <Button
            textColor={colors.primary}
            onPress={onDismiss}
            accessibilityRole="button"
          >
            Annulla
          </Button>
          <Button
            textColor={colors.primary}
            onPress={onConfirm}
            accessibilityRole="button"
          >
            {confirmLabel}
          </Button>
        </Dialog.Actions>
      </Dialog>
    </Portal>
  );
}
