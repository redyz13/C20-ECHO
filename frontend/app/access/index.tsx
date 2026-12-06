import { ScrollView, StyleSheet } from 'react-native';
import { Text } from 'react-native-paper';
import { Link } from 'expo-router';
import { InformationNotice } from '../../components/access/InformationNotice';
import { AppButton } from '../../components/ui/AppButton';
import { colors, foundations } from '../../src/design/theme';

export default function AccessInformation() {
  return (
    <ScrollView contentContainerStyle={styles.content}>
      <Text
        accessibilityRole="header"
        variant="headlineSmall"
        style={styles.title}
      >
        Prima di accedere
      </Text>
      <InformationNotice />
      <Link href="/" asChild>
        <AppButton kind="secondary">Pagina iniziale</AppButton>
      </Link>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  content: {
    width: '100%',
    maxWidth: 760,
    alignSelf: 'center',
    padding: foundations.space.l,
    gap: foundations.space.l,
  },
  title: { color: colors.text },
});
