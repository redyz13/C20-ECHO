import { StyleSheet, View, type StyleProp, type ViewStyle } from 'react-native';
import { RadioButton } from 'react-native-paper';
import { colors, foundations } from '../../src/design/theme';

export type Choice<Value extends string> = { value: Value; label: string };

export function ChoiceGroup<Value extends string>({
  value,
  onChange,
  children,
  label,
  style,
}: {
  value: Value | '';
  onChange: (value: Value) => void;
  children: React.ReactNode;
  label: string;
  style?: StyleProp<ViewStyle>;
}) {
  return (
    <RadioButton.Group
      value={value}
      onValueChange={(next) => onChange(next as Value)}
    >
      <View
        accessibilityRole="radiogroup"
        accessibilityLabel={label}
        style={style}
      >
        {children}
      </View>
    </RadioButton.Group>
  );
}

export function ChoiceRow({
  label,
  value,
  disabled,
}: Choice<string> & { disabled?: boolean }) {
  return (
    <RadioButton.Item
      label={label}
      value={value}
      disabled={disabled}
      position="leading"
      labelVariant="bodyMedium"
      mode="android"
      style={styles.row}
      labelStyle={styles.label}
    />
  );
}

const styles = StyleSheet.create({
  row: {
    minHeight: foundations.minimumTarget,
    paddingVertical: 4,
    paddingHorizontal: 0,
    borderBottomWidth: 1,
    borderColor: colors.hairline,
  },
  label: { flex: 1, textAlign: 'left', marginLeft: foundations.space.s },
});
