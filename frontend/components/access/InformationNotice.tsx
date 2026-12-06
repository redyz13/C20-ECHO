import { StyleSheet, View } from 'react-native';
import { Text } from 'react-native-paper';
import { StatusBanner } from '../ui/StatusBanner';
import { colors, foundations } from '../../src/design/theme';

export function InformationNotice({
  accessFlow = false,
}: {
  accessFlow?: boolean;
}) {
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
        Le informazioni sono usate solo per le funzioni previste. L’identità e
        l’età sono verificate dal servizio di accesso.
      </Text>
      <Text variant="bodyMedium" style={styles.copy}>
        I contenuti delle conversazioni non vengono conservati in modo
        permanente.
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
        Prima di continuare ti verrà chiesto di confermare la lettura
        dell’informativa. Per i minori tra 14 e 17 anni è necessaria
        l’autorizzazione di un genitore o tutore, che non riceve accesso
        all’area personale del minore.
      </Text>
      {!accessFlow ? (
        <Text variant="bodyMedium" style={styles.copy}>
          Questa pagina non raccoglie consensi e non avvia una richiesta.
        </Text>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  content: { gap: foundations.space.m },
  heading: { color: colors.text },
  copy: { color: colors.text },
});
