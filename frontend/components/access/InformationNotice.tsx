import { StyleSheet, View } from 'react-native';
import { Text } from 'react-native-paper';
import { StatusBanner } from '../ui/StatusBanner';
import { colors, foundations } from '../../src/design/theme';

export function InformationNotice() {
  return (
    <View style={styles.content}>
      <StatusBanner
        title="Informazioni sul servizio"
        message="E.C.H.O. propone uno spazio di ascolto e orientamento. Non è un servizio professionale né un servizio di emergenza."
      />
      <Text
        accessibilityRole="header"
        variant="titleMedium"
        style={styles.heading}
      >
        Privacy e uso dei dati
      </Text>
      <Text variant="bodyMedium" style={styles.copy}>
        Leggi come usiamo i tuoi dati.
      </Text>
      <Text variant="bodyMedium" style={styles.copy}>
        Le informazioni sono usate solo per le funzioni previste. I contenuti
        delle conversazioni non vengono conservati in modo permanente. Le
        funzioni operative e le relative informative non sono ancora disponibili
        in questa versione.
      </Text>
      <Text
        accessibilityRole="header"
        variant="titleMedium"
        style={styles.heading}
      >
        Limiti del servizio
      </Text>
      <Text variant="bodyMedium" style={styles.copy}>
        Il servizio non offre emergenza.
      </Text>
      <Text variant="bodyMedium" style={styles.copy}>
        In questa versione le aree operative non sono ancora disponibili. Questa
        pagina non raccoglie consensi e non avvia una richiesta.
      </Text>
    </View>
  );
}

const styles = StyleSheet.create({
  content: { gap: foundations.space.m },
  heading: { color: colors.text },
  copy: { color: colors.text },
});
