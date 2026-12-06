import {
  Image,
  ScrollView,
  StyleSheet,
  useWindowDimensions,
} from 'react-native';
import { Text } from 'react-native-paper';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Link } from 'expo-router';
import brandMark from '../assets/logo_echo.png';
import { AppButton } from '../components/ui/AppButton';
import { AppCard } from '../components/ui/AppCard';
import { colors, foundations } from '../src/design/theme';

export default function Home() {
  const { width } = useWindowDimensions();
  const padding =
    width < foundations.breakpoints.medium
      ? foundations.space.l
      : foundations.space.xl;
  return (
    <SafeAreaView style={styles.screen}>
      <ScrollView
        testID="home-scroll-view"
        contentContainerStyle={[styles.content, { padding }]}
      >
        <Image
          source={brandMark}
          style={styles.mark}
          resizeMode="contain"
          accessible={false}
          testID="home-brand-mark"
        />
        <Text
          accessibilityRole="header"
          variant="headlineSmall"
          style={styles.title}
        >
          E.C.H.O.
        </Text>
        <Text style={styles.expansion}>
          Empathy, Connection, Help and Orientation
        </Text>
        <AppCard style={styles.card}>
          <Text variant="bodyLarge" style={styles.summary}>
            Qui puoi chiedere ascolto.
          </Text>
          <Text variant="bodyMedium" style={styles.copy}>
            Uno spazio di ascolto e orientamento, nel rispetto della tua
            riservatezza.
          </Text>
          <Link href="/access/" asChild>
            <AppButton>Informazioni per accedere</AppButton>
          </Link>
          <Link href="/guide/" asChild>
            <AppButton kind="secondary">Leggi la guida</AppButton>
          </Link>
        </AppCard>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.background },
  content: {
    flexGrow: 1,
    alignItems: 'center',
    justifyContent: 'center',
    gap: foundations.space.l,
  },
  mark: { width: 96, height: 96 },
  title: { color: colors.text, textAlign: 'center' },
  expansion: {
    color: colors.mutedText,
    textAlign: 'center',
    maxWidth: 480,
  },
  card: { width: '100%', maxWidth: 560, gap: foundations.space.m },
  summary: { color: colors.text, textAlign: 'center' },
  copy: { color: colors.mutedText, textAlign: 'center' },
});
