import { Link } from 'expo-router';
import { useWindowDimensions, View } from 'react-native';
import { Text } from 'react-native-paper';
import {
  AppPage,
  PageHeading,
  SectionHeading,
  layoutStyles,
} from '../../components/layouts/AppPage';
import { AppButton } from '../../components/ui/AppButton';
import { AppCard } from '../../components/ui/AppCard';
import { foundations } from '../../src/design/theme';

export default function GuestArea() {
  const { width } = useWindowDimensions();
  const wide = width >= foundations.breakpoints.expanded;
  return (
    <AppPage>
      <PageHeading title="Area ospiti" description="Safe Access Path" />
      <View style={wide ? layoutStyles.columns : layoutStyles.stack}>
        <View style={wide && layoutStyles.mainColumn}>
          <AppCard tone="brand">
            <SectionHeading
              title="Uno spazio per parlare"
              icon="message-text"
              description="Puoi chiedere ascolto in chat o a voce. Durante la sessione userai uno pseudonimo."
            />
            <View style={layoutStyles.actions}>
              <Link href="/guest/request/" asChild>
                <AppButton icon="arrow-right">Richiedi ascolto</AppButton>
              </Link>
            </View>
          </AppCard>
        </View>
        <View style={wide && layoutStyles.sideColumn}>
          <AppCard>
            <SectionHeading
              title="Accesso associato a questo browser"
              icon="shield-account"
            />
            <Text style={layoutStyles.muted}>
              I limiti dell’accesso ospite si applicano a questo browser o a
              questa installazione dell’app.
            </Text>
            <View style={layoutStyles.actions}>
              <Link href="/guide/" asChild>
                <AppButton kind="text">Leggi la guida</AppButton>
              </Link>
            </View>
          </AppCard>
        </View>
      </View>
    </AppPage>
  );
}
