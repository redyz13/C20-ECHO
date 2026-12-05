import {
  Image,
  ScrollView,
  StyleSheet,
  useWindowDimensions,
} from 'react-native';
import { Text } from 'react-native-paper';
import { SafeAreaView } from 'react-native-safe-area-context';
import brandMark from '../assets/logo_echo.png';
import { colors, foundations } from '../src/design/theme';

export default function Home() {
  const { width } = useWindowDimensions();
  const padding =
    width < foundations.breakpoints.medium
      ? foundations.space.l
      : foundations.space.xl;
  return (
    <SafeAreaView style={styles.screen}>
      <ScrollView contentContainerStyle={[styles.content, { padding }]}>
        <Image
          source={brandMark}
          style={styles.mark}
          resizeMode="contain"
          accessible={false}
        />
        <Text
          accessibilityRole="header"
          variant="headlineSmall"
          style={styles.title}
        >
          E.C.H.O.
        </Text>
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
});
