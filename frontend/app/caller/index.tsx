import { Link, useFocusEffect } from 'expo-router';
import { useCallback, useState } from 'react';
import { StyleSheet, useWindowDimensions, View } from 'react-native';
import { ActionCard } from '../../components/layouts/ActionCard';
import {
  AppPage,
  PageHeading,
  SectionHeading,
  layoutStyles,
} from '../../components/layouts/AppPage';
import { AppButton } from '../../components/ui/AppButton';
import { AppCard } from '../../components/ui/AppCard';
import { getRestClient } from '../../src/api/client';
import { readSessionCredential } from '../../src/auth/session';
import { getCurrentListeningRequest } from '../../src/generated/sdk.gen';
import type { ListeningRequestStatus } from '../../src/generated/types.gen';
import { foundations } from '../../src/design/theme';

export default function CallerDashboard() {
  const { width } = useWindowDimensions();
  const wide = width >= foundations.breakpoints.expanded;
  const [request, setRequest] = useState<ListeningRequestStatus>();

  useFocusEffect(
    useCallback(() => {
      let active = true;
      async function load() {
        const client = getRestClient(await readSessionCredential());
        if (!client) return;
        try {
          const { data } = await getCurrentListeningRequest({
            client,
            throwOnError: true,
          });
          if (active) setRequest(data);
        } catch {
          if (active) setRequest(undefined);
        }
      }
      void load();
      return () => {
        active = false;
      };
    }, []),
  );

  const destination = request?.sessionId
    ? {
        pathname: '/caller/session/' as const,
        params: { sessionId: request.sessionId },
      }
    : ('/caller/request/' as const);
  const feedback = request?.status === 'AWAITING_FEEDBACK';

  const heading = feedback
    ? 'Lascia un feedback'
    : request?.sessionId
      ? 'Ascolto in corso'
      : request
        ? 'Richiesta di ascolto'
        : 'Parliamone';

  return (
    <AppPage>
      <PageHeading title="Area personale" />
      <View style={wide ? layoutStyles.columns : layoutStyles.stack}>
        <View style={wide && layoutStyles.mainColumn}>
          <AppCard
            tone="brand"
            contentStyle={[styles.hero, wide && styles.wideHero]}
          >
            <SectionHeading
              title={heading}
              icon="message-text"
              description={
                feedback
                  ? 'La sessione è terminata. Completa la valutazione anonima per chiudere la richiesta.'
                  : request?.sessionId
                    ? 'Torna alla conversazione con il tuo Helper.'
                    : request
                      ? 'Stiamo cercando una persona disponibile ad ascoltarti.'
                      : 'Scegli una chat o una chiamata audio con un Helper. Userai uno pseudonimo.'
              }
            />
            <View style={layoutStyles.actions}>
              <Link href={destination} asChild>
                <AppButton icon="arrow-right">
                  {feedback
                    ? 'Completa il feedback'
                    : request?.sessionId
                      ? 'Riprendi la sessione'
                      : request
                        ? 'Segui la richiesta'
                        : 'Richiedi ascolto'}
                </AppButton>
              </Link>
            </View>
          </AppCard>
        </View>
        <View style={[layoutStyles.stack, wide && layoutStyles.sideColumn]}>
          <ActionCard
            title="Profilo e dati"
            description="Dati verificati e preferenze."
            icon="account"
            href="/caller/profile/"
            action="Profilo personale"
          />
          <ActionCard
            title="Guida al servizio"
            description="Come funziona l’ascolto e quali informazioni vengono usate."
            icon="book-open-outline"
            href="/guide/"
            action="Leggi la guida"
          />
        </View>
      </View>
    </AppPage>
  );
}

const styles = StyleSheet.create({
  hero: { paddingVertical: foundations.space.xxl, gap: foundations.space.l },
  wideHero: {
    justifyContent: 'center',
    paddingHorizontal: foundations.space.xxl,
  },
});
