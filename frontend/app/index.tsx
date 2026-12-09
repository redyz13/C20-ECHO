import { Link } from 'expo-router';
import { StyleSheet, View } from 'react-native';
import { useViewportWidth } from '../src/design/useViewportWidth';
import { Text } from 'react-native-paper';
import { PublicLayout } from '../components/layouts/PublicLayout';
import { AppButton } from '../components/ui/AppButton';
import { IconBadge, type EchoIcon } from '../components/ui/IconBadge';
import { mockup } from '../src/design/mockup';
import { colors, foundations, typography } from '../src/design/theme';

const features: { icon: EchoIcon; title: string; description: string }[] = [
  {
    icon: 'door-open',
    title: 'Scegli come accedere',
    description:
      'Tra i 14 e i 17 anni puoi chiedere un accesso ospite se coinvolgere un genitore è difficile.',
  },
  {
    icon: 'text-box-outline',
    title: 'Invia una richiesta',
    description:
      'Scegli di cosa parlare. Puoi aspettare una risposta o annullare la richiesta.',
  },
  {
    icon: 'shield-account',
    title: 'Parla con un Helper',
    description:
      'In sessione usi uno pseudonimo. I contenuti della conversazione non vengono conservati in modo permanente.',
  },
];

export default function Home() {
  const width = useViewportWidth();
  const wide = width >= foundations.breakpoints.expanded;

  return (
    <PublicLayout section="home" testID="home-scroll-view" style={styles.page}>
      <View style={[styles.hero, wide && styles.wideHero]}>
        <View style={[styles.heroCopy, wide && styles.wideCopy]}>
          <Text variant="labelLarge" style={styles.category}>
            Ascolto e orientamento
          </Text>
          <Text
            accessibilityRole="header"
            variant={wide ? 'displayLarge' : 'displayMedium'}
            style={styles.heroTitle}
          >
            Qui puoi chiedere ascolto.
          </Text>
          <Text style={styles.intro}>
            Quando hai bisogno di parlare, E.C.H.O. ti mette in contatto con una
            persona disponibile ad ascoltarti.
          </Text>
          <View style={styles.actions}>
            <Link href="/access/" asChild>
              <AppButton icon="arrow-right">Richiedi ascolto</AppButton>
            </Link>
            <Link href="/guide/" asChild>
              <AppButton kind="text">Leggi la guida</AppButton>
            </Link>
          </View>
        </View>
        <View style={[styles.channels, wide && styles.wideChannels]}>
          <Text
            accessibilityRole="header"
            variant="headlineSmall"
            style={styles.channelTitle}
          >
            In chat o a voce
          </Text>
          <View style={styles.channel}>
            <IconBadge icon="message-text-outline" />
            <View style={styles.featureText}>
              <Text variant="titleMedium" style={styles.channelTitle}>
                Chat
              </Text>
              <Text style={styles.channelCopy}>
                Parla per messaggi, al tuo ritmo.
              </Text>
            </View>
          </View>
          <View style={styles.channel}>
            <IconBadge icon="microphone-outline" />
            <View style={styles.featureText}>
              <Text variant="titleMedium" style={styles.channelTitle}>
                Chiamata audio
              </Text>
              <Text style={styles.channelCopy}>
                Ascolta e parla con un Helper.
              </Text>
            </View>
          </View>
        </View>
      </View>
      <View
        style={styles.features}
        accessibilityLabel="Come funziona il servizio"
      >
        <Text accessibilityRole="header" variant="headlineSmall">
          Come funziona
        </Text>
        <View style={[styles.featureGrid, wide && styles.wideFeatures]}>
          {features.map((feature) => (
            <View
              key={feature.title}
              style={[styles.feature, wide && styles.wideFeature]}
            >
              <IconBadge icon={feature.icon} />
              <View style={styles.featureText}>
                <Text accessibilityRole="header" variant="titleMedium">
                  {feature.title}
                </Text>
                <Text style={styles.featureCopy}>{feature.description}</Text>
              </View>
            </View>
          ))}
        </View>
      </View>
      <View style={styles.limits}>
        <IconBadge size={36} tone="warning" icon="information" />
        <View style={styles.featureText}>
          <Text variant="titleSmall">Limiti del servizio</Text>
          <Text style={styles.featureCopy}>
            Per le emergenze e per l’assistenza professionale, rivolgiti ai
            servizi competenti.
          </Text>
        </View>
      </View>
    </PublicLayout>
  );
}

const styles = StyleSheet.create({
  page: {
    paddingTop: foundations.space.xl,
    paddingBottom: foundations.space.xxl,
    gap: foundations.space.xxl,
  },
  hero: {
    borderRadius: foundations.radius.large,
    overflow: 'hidden',
    backgroundColor: mockup.lavender,
  },
  wideHero: { flexDirection: 'row' },
  heroCopy: {
    padding: foundations.space.xl,
    gap: foundations.space.l,
    minWidth: 0,
  },
  wideCopy: { flex: 1.03, padding: 40, justifyContent: 'center' },
  category: { color: colors.primary },
  heroTitle: { maxWidth: 540 },
  intro: { ...typography.supporting, maxWidth: 470, color: colors.mutedText },
  actions: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: foundations.space.xs,
  },
  channels: {
    backgroundColor: mockup.rail,
    padding: foundations.space.xl,
    gap: foundations.space.m,
    minWidth: 0,
  },
  wideChannels: {
    flex: 0.78,
    padding: 36,
    justifyContent: 'center',
    gap: foundations.space.l,
  },
  channelTitle: { color: colors.surface },
  channelCopy: { color: colors.tint },
  channel: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: foundations.space.m,
    paddingVertical: foundations.space.m,
    borderTopWidth: 1,
    borderColor: colors.secondary,
  },
  features: { gap: foundations.space.m },
  featureGrid: { gap: foundations.space.m },
  wideFeatures: { flexDirection: 'row', alignItems: 'stretch' },
  feature: {
    flexDirection: 'row',
    gap: foundations.space.m,
    alignItems: 'flex-start',
    minWidth: 0,
    borderTopWidth: 1,
    borderColor: colors.border,
    paddingVertical: foundations.space.l,
    paddingRight: foundations.space.m,
  },
  wideFeature: { flex: 1 },
  featureText: { flex: 1, minWidth: 0, gap: foundations.space.xs },
  featureCopy: { color: colors.mutedText },
  limits: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: foundations.space.m,
    backgroundColor: colors.warmSurface,
    borderWidth: 1,
    borderColor: colors.hairline,
    borderRadius: foundations.radius.large,
    padding: foundations.space.l,
  },
});
