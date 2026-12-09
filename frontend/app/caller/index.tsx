import { Link } from 'expo-router';
import { useEffect, useState } from 'react';
import { MaterialDesignIcons } from '@react-native-vector-icons/material-design-icons/static';
import { Pressable, StyleSheet, View } from 'react-native';
import { Text } from 'react-native-paper';
import { AppPage } from '../../components/layouts/AppPage';
import { ListeningFootnote } from '../../components/layouts/MockupSurface';
import { ListeningRequestFlow } from '../../components/listening/ListeningRequestFlow';
import { IconBadge } from '../../components/ui/IconBadge';
import { getRestClient } from '../../src/api/client';
import { readSessionCredential } from '../../src/auth/session';
import { getMyProfile } from '../../src/generated/sdk.gen';
import { mockup } from '../../src/design/mockup';
import { foundations } from '../../src/design/theme';
import { useViewportWidth } from '../../src/design/useViewportWidth';

export default function CallerDashboard() {
  const desktop = useViewportWidth() >= foundations.breakpoints.expanded;
  const [nickname, setNickname] = useState<string>();
  useEffect(() => {
    let active = true;
    void readSessionCredential()
      .then(async (credential) => {
        const client = getRestClient(credential);
        if (!client) return;
        const { data } = await getMyProfile({ client, throwOnError: true });
        if (active) setNickname(data.displayNickname);
      })
      .catch(() => undefined);
    return () => {
      active = false;
    };
  }, []);

  return (
    <AppPage contentStyle={desktop ? styles.desktop : styles.compact}>
      <View style={[styles.welcome, !desktop && styles.welcomeCompact]}>
        <Text
          accessibilityRole="header"
          variant={desktop ? 'displaySmall' : 'headlineSmall'}
          style={styles.title}
        >
          {nickname ? `Buongiorno, ${nickname}!` : 'Buongiorno!'}
        </Text>
        <Text
          variant={desktop ? 'bodyLarge' : 'bodyMedium'}
          style={styles.subtitle}
        >
          Il tuo spazio di ascolto.
        </Text>
      </View>
      <Link href="/guide/" asChild>
        <Pressable
          accessibilityRole="link"
          accessibilityLabel="Il tuo spazio sicuro · guida al servizio"
          style={styles.safe}
        >
          <IconBadge icon="shield-check-outline" size={48} />
          <View style={styles.safeText}>
            <Text variant="titleLarge" style={styles.title}>
              Il tuo spazio sicuro
            </Text>
            <Text variant="bodyMedium" style={styles.subtitle}>
              Ascolto riservato, senza giudizio.
            </Text>
          </View>
          <MaterialDesignIcons
            name="chevron-right"
            size={26}
            color={mockup.rail}
            aria-hidden
          />
        </Pressable>
      </Link>
      <ListeningRequestFlow mode="caller" embedded />
      <ListeningFootnote />
    </AppPage>
  );
}

const styles = StyleSheet.create({
  desktop: { paddingTop: 44, paddingHorizontal: 36, gap: 30, maxWidth: 1420 },
  compact: { gap: foundations.space.m, paddingTop: foundations.space.m },
  welcome: {
    paddingLeft: foundations.space.xl,
    minHeight: 100,
    paddingRight: 60,
    justifyContent: 'center',
    gap: foundations.space.xs,
  },
  welcomeCompact: {
    minHeight: 0,
    borderRadius: foundations.radius.card,
    backgroundColor: mockup.selected,
    paddingHorizontal: foundations.space.m,
    paddingVertical: foundations.space.l,
  },
  title: { color: mockup.rail },
  subtitle: { color: mockup.subdued },
  safe: {
    minHeight: 84,
    backgroundColor: mockup.panel,
    borderRadius: foundations.radius.large,
    padding: foundations.space.l,
    flexDirection: 'row',
    alignItems: 'center',
    gap: foundations.space.m,
  },
  safeText: { flex: 1, minWidth: 0, gap: foundations.space.xs },
});
