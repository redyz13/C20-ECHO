import { Link } from 'expo-router';
import { StyleSheet, View } from 'react-native';
import { Text } from 'react-native-paper';
import { AppButton } from '../../components/ui/AppButton';
import { StatusBanner } from '../../components/ui/StatusBanner';
import { colors, foundations } from '../../src/design/theme';

export default function GuestArea() {
  return (
    <View style={styles.content}>
      <Text
        accessibilityRole="header"
        variant="headlineSmall"
        style={styles.copy}
      >
        Area ospiti
      </Text>
      <Text variant="bodyLarge" style={styles.copy}>
        Stai usando una sessione ospite pseudonima. Non è stato creato un
        account registrato.
      </Text>
      <Link href="/guest/request/" asChild>
        <AppButton>Richiedi ascolto</AppButton>
      </Link>
      <StatusBanner
        title="Credenziale dell’installazione"
        message="La restrizione è associata alla credenziale conservata in questo browser o in questa installazione dell’app. Cancellare i dati, reinstallare l’app o usare un profilo browser diverso può creare una nuova identità di installazione; non è una verifica del dispositivo fisico."
      />
    </View>
  );
}

const styles = StyleSheet.create({
  content: {
    flex: 1,
    gap: foundations.space.m,
    padding: foundations.space.l,
  },
  copy: { color: colors.text },
});
