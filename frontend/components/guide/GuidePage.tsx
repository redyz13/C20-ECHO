import { StyleSheet, View } from 'react-native';
import { Text } from 'react-native-paper';
import { Link } from 'expo-router';
import { GuideSection } from './GuideSection';
import { PublicLayout } from '../layouts/PublicLayout';
import { PageHeading, layoutStyles } from '../layouts/AppPage';
import { AppButton } from '../ui/AppButton';
import { colors, foundations } from '../../src/design/theme';

const sections = [
  {
    title: 'A cosa serve',
    copy: 'E.C.H.O. offre ascolto e orientamento. Il servizio non sostituisce un aiuto professionale e non è un servizio di emergenza.',
  },
  {
    title: 'Come orientarsi',
    copy: 'Da Accedi, indica la tua età e leggi l’informativa. Dopo l’accesso trovi le attività disponibili nella tua area. Tra i 14 e i 17 anni puoi chiedere un accesso ospite se coinvolgere un genitore o tutore è difficile.',
  },
  {
    title: 'Richiesta e annullamento',
    copy: 'Apri Richiedi ascolto, scegli di cosa vorresti parlare e come preferisci farlo. Puoi annullare la richiesta mentre attendi un Helper.',
  },
  {
    title: 'Sessione e feedback',
    copy: 'Quando un Helper accetta, puoi aprire la chat o la chiamata audio. Per parlare a voce, consenti al browser di usare il microfono. Dopo una sessione, il Caller con account può lasciare un feedback.',
  },
  {
    title: 'Profilo e disponibilità',
    copy: 'Da Profilo puoi consultare i dati disponibili per il tuo ruolo. Gli Helper possono indicare gli orari in cui sono disponibili a ricevere proposte.',
  },
  {
    title: 'Gestione e segnalazioni',
    copy: 'Dall’area Supervisor si gestiscono gli Helper, gli interventi di Safe Escalation e le segnalazioni. L’accesso a queste funzioni è riservato ai ruoli autorizzati.',
  },
  {
    title: 'Privacy e limiti',
    copy: 'In sessione usi uno pseudonimo. I contenuti delle conversazioni non vengono conservati in modo permanente. Consulta l’informativa prima di accedere: questa guida non sostituisce un’informativa o una richiesta di consenso.',
  },
];

export function GuidePage() {
  return (
    <PublicLayout section="guide" style={styles.content}>
      <PageHeading
        title="Guida all’uso di E.C.H.O."
        description="Dall’accesso al primo ascolto, con le informazioni su privacy e sicurezza."
      />
      <View style={layoutStyles.actions}>
        <Link href="/" asChild>
          <AppButton kind="secondary">Pagina iniziale</AppButton>
        </Link>
      </View>
      <View style={styles.grid}>
        {sections.map((section) => (
          <View key={section.title} style={styles.section}>
            <GuideSection title={section.title}>
              <Text style={styles.copy}>{section.copy}</Text>
            </GuideSection>
          </View>
        ))}
        <View style={styles.section}>
          <GuideSection title="Uscire">
            <Text style={styles.copy}>Puoi uscire quando vuoi.</Text>
            <Text style={styles.copy}>
              Termina l’eventuale sessione in corso e scegli Esci dalla tua
              area.
            </Text>
          </GuideSection>
        </View>
      </View>
    </PublicLayout>
  );
}

const styles = StyleSheet.create({
  content: { paddingVertical: foundations.space.xxl, gap: foundations.space.l },
  grid: { flexDirection: 'row', flexWrap: 'wrap', gap: foundations.space.l },
  section: { flexGrow: 1, flexBasis: 390, maxWidth: '100%', minWidth: 0 },
  copy: { color: colors.mutedText },
});
