import { MD3LightTheme, type MD3Theme } from 'react-native-paper';

export const colors = {
  primary: '#663399',
  secondary: '#7851A9',
  accent: '#702670',
  background: '#F6F4F8',
  surface: '#FFFFFF',
  tint: '#F0E7F7',
  softSurface: '#FBF8FD',
  hairline: '#E8DFED',
  warmSurface: '#FFF8F2',
  dangerSurface: '#FFF0F3',
  successSurface: '#EDF7F2',
  text: '#32174D',
  mutedText: '#6D5B80',
  border: '#D8BFD8',
  controlBorder: '#9B7AA2',
  success: '#147D58',
  warning: '#8A6100',
  danger: '#D21F40',
} as const;

export const foundations = {
  space: { xs: 4, s: 8, m: 12, l: 16, xl: 24, xxl: 32 },
  radius: { input: 8, card: 12, large: 16 },
  minimumTarget: 48,
  breakpoints: { medium: 600, expanded: 840 },
  motion: { brief: 150, standard: 200 },
  cardElevation: 1,
  contentWidth: 1200,
  readingWidth: 770,
  railWidth: 224,
} as const;

type TextStyle = MD3Theme['fonts']['bodyMedium'];

function roboto(
  fontSize: number,
  lineHeight: number,
  weight: 400 | 500 | 600,
): TextStyle {
  return {
    fontSize,
    lineHeight,
    fontFamily: `Roboto_${weight}`,
    fontWeight: 'normal',
    letterSpacing: 0,
  };
}

export const typography = {
  caption: roboto(12, 16, 400),
  label: roboto(14, 20, 500),
  body: roboto(16, 24, 400),
  sectionTitle: roboto(20, 28, 600),
  screenTitle: roboto(26, 34, 600),
  pageTitle: roboto(36, 44, 600),
  heroTitle: { ...roboto(62, 65, 600), letterSpacing: -2.6 },
  compactHeroTitle: { ...roboto(39, 43, 600), letterSpacing: -1.5 },
  supporting: roboto(18, 28, 400),
} as const;

export const theme: MD3Theme = {
  ...MD3LightTheme,
  roundness: foundations.radius.input,
  colors: {
    ...MD3LightTheme.colors,
    primary: colors.primary,
    onPrimary: colors.surface,
    primaryContainer: colors.tint,
    onPrimaryContainer: colors.text,
    secondary: colors.secondary,
    onSecondary: colors.surface,
    secondaryContainer: colors.background,
    onSecondaryContainer: colors.text,
    tertiary: colors.accent,
    onTertiary: colors.surface,
    tertiaryContainer: colors.background,
    onTertiaryContainer: colors.text,
    background: colors.background,
    onBackground: colors.text,
    surface: colors.surface,
    onSurface: colors.text,
    surfaceVariant: colors.softSurface,
    onSurfaceVariant: colors.mutedText,
    outline: colors.controlBorder,
    outlineVariant: colors.border,
    error: colors.danger,
    onError: colors.surface,
    errorContainer: colors.dangerSurface,
    onErrorContainer: colors.danger,
    inverseSurface: colors.text,
    inverseOnSurface: colors.surface,
    inversePrimary: colors.surface,
    elevation: {
      ...MD3LightTheme.colors.elevation,
      level1: colors.surface,
      level2: colors.surface,
      level3: colors.surface,
      level4: colors.surface,
      level5: colors.surface,
    },
  },
  fonts: {
    default: {
      fontFamily: 'Roboto_400',
      fontWeight: 'normal',
      letterSpacing: 0,
    },
    displayLarge: typography.heroTitle,
    displayMedium: typography.compactHeroTitle,
    displaySmall: typography.pageTitle,
    headlineLarge: typography.pageTitle,
    headlineMedium: roboto(30, 38, 600),
    headlineSmall: typography.screenTitle,
    titleLarge: typography.sectionTitle,
    titleMedium: typography.sectionTitle,
    titleSmall: typography.label,
    labelLarge: typography.label,
    labelMedium: typography.label,
    labelSmall: typography.caption,
    bodyLarge: typography.body,
    bodyMedium: typography.body,
    bodySmall: typography.caption,
  },
};
