import { ScrollView, StyleSheet, View } from 'react-native';
import { Text } from 'react-native-paper';
import { Link } from 'expo-router';
import { GuideSection } from './GuideSection';
import { AppButton } from '../ui/AppButton';
import { colors, foundations } from '../../src/design/theme';

export function GuidePage() {
  return (
    <ScrollView contentContainerStyle={styles.content}>
      <Text
        accessibilityRole="header"
        variant="headlineSmall"
        style={styles.title}
      >
        Guida all’uso di E.C.H.O.
      </Text>
      <Text variant="bodyMedium" style={styles.intro}>
        Questa guida descrive le aree previste e i limiti attuali. Le funzioni
        operative saranno disponibili solo dopo la loro integrazione.
      </Text>
      <Link href="/" asChild>
        <AppButton kind="secondary">Pagina iniziale</AppButton>
      </Link>
      <GuideSection title="A cosa serve">
        <Text style={styles.copy}>
          E.C.H.O. è un progetto per offrire ascolto e orientamento. Non
          sostituisce un aiuto professionale e non è un servizio di emergenza.
        </Text>
      </GuideSection>
      <GuideSection title="Come orientarsi">
        <Text style={styles.copy}>
          Dalla pagina iniziale puoi consultare le informazioni di accesso e
          questa guida. Le aree Caller, ospite, Helper e Supervisor hanno
          percorsi distinti. In questa versione gli accessi e le funzioni
          operative non sono attivi.
        </Text>
      </GuideSection>
      <GuideSection title="Richiesta e annullamento">
        <Text style={styles.copy}>
          L’area Caller e l’area ospite prevedono una richiesta di ascolto e la
          possibilità di annullarla. Questi passaggi non sono ancora disponibili
          in questa versione.
        </Text>
      </GuideSection>
      <GuideSection title="Sessione e feedback">
        <Text style={styles.copy}>
          Le sessioni di ascolto e l’eventuale feedback saranno accessibili solo
          quando le relative funzioni saranno attive e autorizzate. I contenuti
          delle conversazioni non vengono conservati in modo permanente.
        </Text>
      </GuideSection>
      <GuideSection title="Profilo e disponibilità">
        <Text style={styles.copy}>
          Le aree Caller e Helper prevedono funzioni dedicate a profilo e
          disponibilità. Non sono ancora operative e non raccolgono dati in
          questa versione.
        </Text>
      </GuideSection>
      <GuideSection title="Gestione e segnalazioni">
        <Text style={styles.copy}>
          Le funzioni di supervisione, gestione Helper, revisione e segnalazione
          sono riservate ai ruoli autorizzati. Non sono attive in questa
          versione; non mostrare né inviare dati tramite link o parametri.
        </Text>
      </GuideSection>
      <GuideSection title="Privacy e limiti">
        <Text style={styles.copy}>
          Usa solo le informazioni necessarie alle funzioni disponibili. Le
          conversazioni non vengono conservate in modo permanente. Consulta le
          informative operative quando saranno pubblicate; questa guida non
          sostituisce un’informativa o una richiesta di consenso.
        </Text>
      </GuideSection>
      <GuideSection title="Uscire">
        <View>
          <Text style={styles.copy}>Puoi uscire quando vuoi.</Text>
          <Text style={styles.copy}>
            Le funzioni di uscita dalle aree protette saranno disponibili
            insieme all’autenticazione. In questo momento non è necessario
            effettuare l’accesso.
          </Text>
        </View>
      </GuideSection>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  content: {
    width: '100%',
    maxWidth: 880,
    alignSelf: 'center',
    gap: foundations.space.l,
    padding: foundations.space.l,
    paddingBottom: foundations.space.xxl,
  },
  title: { color: colors.text },
  intro: { color: colors.mutedText },
  copy: { color: colors.text },
});
