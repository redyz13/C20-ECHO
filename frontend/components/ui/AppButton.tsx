import { MaterialDesignIcons } from '@react-native-vector-icons/material-design-icons/static';
import {
  forwardRef,
  useState,
  type ComponentProps,
  type ComponentRef,
  type PropsWithChildren,
} from 'react';
import { Pressable, StyleSheet, View } from 'react-native';
import { ActivityIndicator, Text } from 'react-native-paper';
import { colors, foundations } from '../../src/design/theme';
import { mockup } from '../../src/design/mockup';
import type { EchoIcon } from './IconBadge';

type ButtonProps = ComponentProps<typeof Pressable>;
type AppButtonProps = PropsWithChildren<
  Pick<
    ButtonProps,
    | 'accessibilityLabel'
    | 'accessibilityHint'
    | 'accessibilityState'
    | 'disabled'
    | 'onPress'
    | 'onFocus'
    | 'onBlur'
    | 'testID'
    | 'style'
  > & {
    kind?: 'primary' | 'secondary' | 'critical' | 'text' | 'destructive';
    icon?: EchoIcon;
    loading?: boolean;
    inverted?: boolean;
    size?: 'regular' | 'compact';
  }
>;

export const AppButton = forwardRef<
  ComponentRef<typeof Pressable>,
  AppButtonProps
>(function AppButton(
  {
    children,
    kind = 'primary',
    size = 'regular',
    style,
    icon,
    loading = false,
    inverted = false,
    disabled,
    onFocus,
    onBlur,
    ...props
  },
  ref,
) {
  const [focused, setFocused] = useState(false);
  const [hovered, setHovered] = useState(false);
  const unavailable = disabled || loading;
  const critical = kind === 'critical';
  const filled = kind === 'primary' || critical;
  const danger = critical || kind === 'destructive';
  const displayedIcon = icon ?? (critical ? 'alert-circle' : undefined);
  const ink = inverted
    ? colors.surface
    : unavailable
      ? colors.mutedText
      : filled
        ? colors.surface
        : danger
          ? colors.danger
          : colors.primary;

  return (
    <Pressable
      {...props}
      ref={ref}
      accessibilityRole="button"
      accessibilityLabel={
        props.accessibilityLabel ??
        (typeof children === 'string' ? children : undefined)
      }
      accessibilityState={{
        ...props.accessibilityState,
        disabled: unavailable,
        busy: loading,
      }}
      disabled={unavailable}
      onFocus={(event) => {
        setFocused(true);
        onFocus?.(event);
      }}
      onBlur={(event) => {
        setFocused(false);
        onBlur?.(event);
      }}
      onHoverIn={() => setHovered(true)}
      onHoverOut={() => setHovered(false)}
      style={StyleSheet.flatten([
        styles.target,
        typeof style === 'function' ? undefined : style,
      ])}
    >
      {({ pressed }) => (
        <View
          style={[
            styles.face,
            size === 'compact' && styles.compact,
            kind === 'primary' && styles.primary,
            critical && styles.critical,
            kind === 'secondary' &&
              (inverted ? styles.secondaryInverted : styles.secondary),
            !unavailable &&
              !filled &&
              (hovered || pressed) &&
              (inverted ? styles.tintInverted : styles.tint),
            !unavailable && filled && (hovered || pressed) && styles.emphasis,
            !unavailable && pressed && styles.pressed,
            unavailable &&
              (inverted ? styles.disabledInverted : styles.disabled),
            focused && !unavailable && styles.focused,
            focused && inverted && styles.focusedInverted,
          ]}
        >
          {loading ? (
            <ActivityIndicator size={16} color={ink} />
          ) : displayedIcon ? (
            <MaterialDesignIcons
              name={displayedIcon}
              size={17}
              color={ink}
              accessible={false}
              aria-hidden
            />
          ) : null}
          {children ? (
            <Text variant="labelLarge" style={[styles.label, { color: ink }]}>
              {children}
            </Text>
          ) : null}
        </View>
      )}
    </Pressable>
  );
});

const styles = StyleSheet.create({
  target: {
    alignSelf: 'flex-start',
    maxWidth: '100%',
    minWidth: foundations.minimumTarget,
    minHeight: foundations.minimumTarget,
    justifyContent: 'center',
  },
  face: {
    minHeight: 40,
    minWidth: 40,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 6,
    paddingVertical: 8,
    paddingHorizontal: 13,
    borderRadius: foundations.radius.input,
    borderWidth: 1,
    borderColor: 'transparent',
  },
  compact: { minHeight: 34, paddingVertical: 5, paddingHorizontal: 10 },
  primary: { backgroundColor: mockup.rail },
  tintInverted: { backgroundColor: mockup.railSelected },
  secondaryInverted: { borderColor: colors.surface },
  disabledInverted: { opacity: 0.55 },
  focusedInverted: { outlineColor: colors.surface },
  critical: { backgroundColor: colors.danger },
  secondary: {
    borderColor: colors.controlBorder,
    backgroundColor: colors.surface,
  },
  tint: { backgroundColor: colors.tint },
  emphasis: { borderColor: colors.text },
  pressed: { opacity: 0.8 },
  disabled: {
    backgroundColor: colors.background,
    borderColor: colors.hairline,
  },
  focused: {
    outlineColor: colors.primary,
    outlineStyle: 'solid',
    outlineWidth: 2,
    outlineOffset: 2,
  },
  label: { flexShrink: 1, textAlign: 'center' },
});
