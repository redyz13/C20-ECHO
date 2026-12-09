import { MaterialDesignIcons } from '@react-native-vector-icons/material-design-icons/static';
import type { PropsWithChildren } from 'react';
import {
  Image,
  StyleSheet,
  View,
  type StyleProp,
  type ViewStyle,
} from 'react-native';
import { Text } from 'react-native-paper';
import desktopWaves from '../../assets/mockup-waves.png';
import mobileWaves from '../../assets/mockup-waves-mobile.png';
import { mockup } from '../../src/design/mockup';
import { colors, foundations } from '../../src/design/theme';
import type { EchoIcon } from '../ui/IconBadge';

export function MockupBackdrop({ compact }: { compact: boolean }) {
  return (
    <View
      pointerEvents="none"
      style={styles.backdrop}
      accessibilityElementsHidden
      importantForAccessibility="no-hide-descendants"
      aria-hidden
    >
      <Image
        source={compact ? mobileWaves : desktopWaves}
        style={compact ? styles.mobileWaves : styles.desktopWaves}
        resizeMode={compact ? 'stretch' : 'cover'}
        accessible={false}
      />
    </View>
  );
}

export function MockupPanel({
  title,
  icon,
  light = false,
  children,
  style,
  contentStyle,
}: PropsWithChildren<{
  title?: string;
  icon?: EchoIcon;
  light?: boolean;
  style?: StyleProp<ViewStyle>;
  contentStyle?: StyleProp<ViewStyle>;
}>) {
  return (
    <View style={[styles.panel, style]}>
      {title ? (
        <View style={[styles.panelHeading, light && styles.panelHeadingLight]}>
          {icon ? (
            <MaterialDesignIcons
              name={icon}
              size={22}
              color={light ? mockup.rail : mockup.accent}
              aria-hidden
            />
          ) : null}
          <Text
            accessibilityRole="header"
            variant="titleMedium"
            style={[styles.panelTitle, light && styles.panelTitleLight]}
          >
            {title}
          </Text>
        </View>
      ) : null}
      <View style={[styles.panelBody, contentStyle]}>{children}</View>
    </View>
  );
}

export function ListeningFootnote() {
  return (
    <Text variant="bodySmall" style={styles.footnote}>
      L’ascolto tra pari non sostituisce un aiuto professionale. Per le
      emergenze rivolgiti ai servizi competenti.
    </Text>
  );
}

const styles = StyleSheet.create({
  backdrop: { ...StyleSheet.absoluteFill, overflow: 'hidden' },
  desktopWaves: { height: '100%', width: '100%' },
  mobileWaves: { width: '100%', height: 116, position: 'absolute', bottom: 0 },
  panel: {
    backgroundColor: mockup.panel,
    borderRadius: foundations.radius.large,
    overflow: 'hidden',
  },
  panelHeading: {
    minHeight: 50,
    backgroundColor: mockup.rail,
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: foundations.space.l,
    paddingVertical: foundations.space.xs,
    gap: foundations.space.s,
  },
  panelHeadingLight: { backgroundColor: mockup.wash },
  panelTitle: { flex: 1, minWidth: 0, color: colors.surface },
  panelTitleLight: { color: mockup.rail },
  panelBody: {
    padding: foundations.space.l,
    gap: foundations.space.m,
    minWidth: 0,
  },
  footnote: { color: mockup.subdued, flexShrink: 1 },
});
