import { Link } from 'expo-router';
import type { PropsWithChildren } from 'react';
import {
  Image,
  Pressable,
  ScrollView,
  StyleSheet,
  View,
  type StyleProp,
  type ViewStyle,
} from 'react-native';
import { useViewportWidth } from '../../src/design/useViewportWidth';
import { Text } from 'react-native-paper';
import { SafeAreaView } from 'react-native-safe-area-context';
import brandMark from '../../assets/logo_echo.png';
import { mockup } from '../../src/design/mockup';
import { MockupBackdrop } from './MockupSurface';
import { colors, foundations } from '../../src/design/theme';
import { AppButton } from '../ui/AppButton';

export function PublicLayout({
  children,
  section,
  testID,
  style,
  navigationLocked = false,
}: PropsWithChildren<{
  section: 'home' | 'access' | 'guide';
  testID?: string;
  style?: StyleProp<ViewStyle>;
  navigationLocked?: boolean;
}>) {
  const width = useViewportWidth();
  const compact = width < foundations.breakpoints.medium;
  return (
    <SafeAreaView style={styles.viewport}>
      <MockupBackdrop compact={compact} />
      <View style={styles.header}>
        <View style={[styles.headerInner, compact && styles.compact]}>
          {navigationLocked ? (
            <View style={styles.brand}>
              <Image
                source={brandMark}
                resizeMode="contain"
                style={styles.brandMark}
                accessible={false}
              />
              <Text variant="titleLarge" style={styles.brandText}>
                E.C.H.O.
              </Text>
            </View>
          ) : (
            <Link href="/" asChild>
              <Pressable
                style={styles.brand}
                accessibilityRole="link"
                accessibilityLabel="E.C.H.O. — pagina iniziale"
              >
                <Image
                  source={brandMark}
                  resizeMode="contain"
                  style={styles.brandMark}
                  accessible={false}
                  testID={section === 'home' ? 'home-brand-mark' : undefined}
                />
                <Text
                  accessibilityRole={section === 'home' ? 'header' : undefined}
                  variant="titleLarge"
                  style={styles.brandText}
                >
                  E.C.H.O.
                </Text>
              </Pressable>
            </Link>
          )}
          {!navigationLocked ? (
            <View
              role="navigation"
              accessibilityLabel="Navigazione pubblica"
              style={styles.links}
            >
              <Link href="/guide/" asChild>
                <Pressable
                  accessibilityRole="link"
                  accessibilityState={{ selected: section === 'guide' }}
                  style={styles.navigationLink}
                >
                  <Text
                    style={[
                      styles.brandText,
                      section === 'guide' && styles.current,
                    ]}
                  >
                    Guida
                  </Text>
                </Pressable>
              </Link>
              {section !== 'access' ? (
                <Link href="/access/" asChild>
                  <AppButton kind="secondary" inverted>
                    Accedi
                  </AppButton>
                </Link>
              ) : null}
            </View>
          ) : null}
        </View>
      </View>
      <ScrollView
        testID={testID}
        keyboardShouldPersistTaps="handled"
        style={styles.scroll}
        contentContainerStyle={styles.scrollContent}
      >
        <View
          role="main"
          style={[
            styles.main,
            compact ? styles.compact : styles.mainWide,
            style,
          ]}
        >
          {children}
        </View>
        {!navigationLocked ? <PublicFooter compact={compact} /> : null}
      </ScrollView>
    </SafeAreaView>
  );
}

function PublicFooter({ compact }: { compact: boolean }) {
  return (
    <View role="contentinfo" style={styles.footer}>
      <View style={[styles.footerContent, compact && styles.compact]}>
        <View style={styles.footerBrand}>
          <Image
            source={brandMark}
            resizeMode="contain"
            style={styles.footerMark}
            accessible={false}
          />
          <View style={styles.footerText}>
            <Text variant="titleMedium">E.C.H.O.</Text>
            <Text style={styles.muted}>
              Progetto universitario di ascolto e orientamento.
            </Text>
          </View>
        </View>
        <View style={styles.footerLinks}>
          <Link href="/guide/" asChild>
            <Pressable accessibilityRole="link" style={styles.footerLink}>
              <Text style={styles.linkText}>Guida al servizio</Text>
            </Pressable>
          </Link>
          <Link href="/access/" asChild>
            <Pressable accessibilityRole="link" style={styles.footerLink}>
              <Text style={styles.linkText}>Informativa di accesso</Text>
            </Pressable>
          </Link>
        </View>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  viewport: { flex: 1, backgroundColor: mockup.canvas },
  header: { backgroundColor: mockup.rail },
  headerInner: {
    width: '100%',
    maxWidth: 1344,
    alignSelf: 'center',
    minHeight: 76,
    paddingHorizontal: foundations.space.xxl,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: foundations.space.s,
    flexWrap: 'wrap',
  },
  compact: { paddingHorizontal: foundations.space.l },
  brand: {
    flexDirection: 'row',
    alignItems: 'center',
    minHeight: 48,
    gap: foundations.space.s,
  },
  brandText: { color: colors.surface },
  brandMark: { width: 36, height: 36 },
  links: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: foundations.space.s,
  },
  navigationLink: {
    padding: foundations.space.m,
    minHeight: 48,
    minWidth: 48,
    justifyContent: 'center',
  },
  current: { textDecorationLine: 'underline' },
  scroll: { flex: 1, minHeight: 0 },
  scrollContent: { flexGrow: 1 },
  main: { flexGrow: 1, width: '100%', maxWidth: 1344, alignSelf: 'center' },
  mainWide: { paddingHorizontal: foundations.space.xxl },
  footer: {
    backgroundColor: colors.surface,
    borderTopWidth: 1,
    borderColor: colors.hairline,
  },
  footerContent: {
    width: '100%',
    maxWidth: 1344,
    alignSelf: 'center',
    paddingHorizontal: foundations.space.xxl,
    paddingVertical: foundations.space.xl,
    flexDirection: 'row',
    flexWrap: 'wrap',
    justifyContent: 'space-between',
    alignItems: 'center',
    gap: foundations.space.m,
  },
  footerBrand: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: foundations.space.m,
    flexShrink: 1,
  },
  footerText: { flexShrink: 1, minWidth: 0 },
  footerMark: { width: 34, height: 34 },
  muted: { color: colors.mutedText },
  footerLinks: {
    flexDirection: 'row',
    alignItems: 'center',
    flexWrap: 'wrap',
    gap: foundations.space.l,
  },
  footerLink: { minHeight: 48, justifyContent: 'center' },
  linkText: { color: colors.primary },
});
