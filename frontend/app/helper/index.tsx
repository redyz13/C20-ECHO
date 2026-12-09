import { Link, router } from 'expo-router';
import { MaterialDesignIcons } from '@react-native-vector-icons/material-design-icons/static';
import { useEffect, useState } from 'react';
import { StyleSheet, View } from 'react-native';
import { Text } from 'react-native-paper';
import { AppPage, layoutStyles } from '../../components/layouts/AppPage';
import {
  ListeningFootnote,
  MockupPanel,
} from '../../components/layouts/MockupSurface';
import { AppButton } from '../../components/ui/AppButton';
import { EmptyState } from '../../components/ui/EmptyState';
import { StatusBanner } from '../../components/ui/StatusBanner';
import { getRestClient } from '../../src/api/client';
import { readSessionCredential } from '../../src/auth/session';
import { mockup } from '../../src/design/mockup';
import { foundations } from '../../src/design/theme';
import { themeLabel } from '../../src/design/themeLabels';
import { useViewportWidth } from '../../src/design/useViewportWidth';
import {
  acceptMatchingProposal,
  getMyProfile,
  listMyProposals,
  rejectMatchingProposal,
} from '../../src/generated/sdk.gen';
import type { MatchingProposal } from '../../src/generated/types.gen';

export default function HelperDashboard() {
  const wide = useViewportWidth() >= foundations.breakpoints.expanded;
  const [nickname, setNickname] = useState<string>();
  const [proposals, setProposals] = useState<MatchingProposal[]>([]);
  const [proposalError, setProposalError] = useState<string>();
  const [busyProposal, setBusyProposal] = useState<string>();

  async function refreshProposals() {
    try {
      const client = getRestClient(await readSessionCredential());
      if (!client) throw new Error('API_NOT_CONFIGURED');
      const result = await listMyProposals({ client, throwOnError: true });
      setProposals(result.data);
      setProposalError(undefined);
    } catch {
      setProposalError('Le proposte non sono disponibili al momento.');
    }
  }

  async function decideProposal(proposal: MatchingProposal, accept: boolean) {
    setBusyProposal(proposal.proposalId);
    setProposalError(undefined);
    try {
      const client = getRestClient(await readSessionCredential());
      if (!client) throw new Error('API_NOT_CONFIGURED');
      if (accept) {
        const result = await acceptMatchingProposal({
          client,
          path: { proposalId: proposal.proposalId },
          throwOnError: true,
        });
        router.push(
          `/helper/session?sessionId=${encodeURIComponent(result.data.sessionId)}`,
        );
      } else {
        await rejectMatchingProposal({
          client,
          path: { proposalId: proposal.proposalId },
          throwOnError: true,
        });
        setProposals((current) =>
          current.filter((item) => item.proposalId !== proposal.proposalId),
        );
      }
    } catch {
      setProposalError(
        'La proposta non è più disponibile. Aggiorna l’elenco e riprova.',
      );
      await refreshProposals();
    } finally {
      setBusyProposal(undefined);
    }
  }

  useEffect(() => {
    let active = true;
    async function load() {
      try {
        const client = getRestClient(await readSessionCredential());
        if (!client) throw new Error('API_NOT_CONFIGURED');
        const result = await listMyProposals({ client, throwOnError: true });
        if (active) {
          setProposals(result.data);
          setProposalError(undefined);
        }
      } catch {
        if (active)
          setProposalError('Le proposte non sono disponibili al momento.');
      }
    }
    void readSessionCredential()
      .then(async (credential) => {
        const client = getRestClient(credential);
        if (!client) return;
        const { data } = await getMyProfile({ client, throwOnError: true });
        if (active) setNickname(data.displayNickname);
      })
      .catch(() => undefined);
    void load();
    const timer = setInterval(() => void load(), 5000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, []);

  const current = proposals.find((proposal) => proposal.sessionId);
  const pending = proposals.filter((proposal) => proposal.status === 'PENDING');

  return (
    <AppPage contentStyle={wide ? styles.desktop : styles.compact}>
      <View style={[styles.welcome, !wide && styles.welcomeCompact]}>
        <Text
          accessibilityRole="header"
          variant={wide ? 'displaySmall' : 'headlineSmall'}
          style={styles.title}
        >
          {nickname ? `Buongiorno, ${nickname}!` : 'Buongiorno!'}
        </Text>
        <Text variant="bodyMedium" style={styles.note}>
          La tua dashboard Helper.
        </Text>
      </View>
      <View style={styles.tiles}>
        <View style={[styles.tile, styles.proposals]}>
          <MaterialDesignIcons
            name="message-badge-outline"
            size={25}
            color={mockup.rail}
            aria-hidden
          />
          <Text variant="headlineSmall" style={styles.title}>
            {proposalError ? '–' : pending.length}
          </Text>
          <Text variant="bodyMedium" style={styles.note}>
            Proposte in attesa
          </Text>
        </View>
        <View style={styles.tile}>
          <MaterialDesignIcons
            name="calendar-clock"
            size={25}
            color={mockup.rail}
            aria-hidden
          />
          <Text variant="titleMedium" style={styles.title}>
            Disponibilità
          </Text>
          <Link href="/helper/availability/" asChild>
            <AppButton kind="text" size="compact">
              Gestisci orari
            </AppButton>
          </Link>
        </View>
      </View>
      {current?.sessionId ? (
        <MockupPanel title="Sessione di ascolto" icon="message-text-outline">
          <Link
            href={{
              pathname: '/helper/session/',
              params: { sessionId: current.sessionId },
            }}
            asChild
          >
            <AppButton>Riprendi la sessione</AppButton>
          </Link>
        </MockupPanel>
      ) : null}
      {proposalError ? (
        <StatusBanner
          title="Proposte non aggiornate"
          message={proposalError}
          tone="warning"
        />
      ) : null}
      {pending.length === 0 && !proposalError ? (
        <MockupPanel title="Proposte di ascolto" icon="message-text-outline">
          <EmptyState
            title="Nessuna proposta in attesa"
            message="Le proposte arrivano durante gli orari di disponibilità."
            icon="inbox"
          />
        </MockupPanel>
      ) : null}
      {pending.map((proposal) => (
        <MockupPanel
          key={proposal.proposalId}
          title="Nuova richiesta di ascolto"
          icon="message-text-outline"
        >
          <View style={styles.proposalDetails}>
            <Text variant="titleMedium" style={styles.title}>
              {proposal.desiredChannel === 'CHAT' ? 'Chat' : 'Chiamata audio'}
            </Text>
            <Text variant="bodyMedium" style={styles.note}>
              Rispondi entro le{' '}
              {new Date(proposal.expiresAt).toLocaleTimeString('it-IT', {
                hour: '2-digit',
                minute: '2-digit',
              })}
            </Text>
          </View>
          <View style={layoutStyles.actions}>
            {proposal.categoryIds.map((id) => (
              <Text key={id} style={styles.category}>
                {themeLabel(id)}
              </Text>
            ))}
          </View>
          {proposal.description ? <Text>{proposal.description}</Text> : null}
          <View style={layoutStyles.actions}>
            <AppButton
              disabled={busyProposal !== undefined}
              onPress={() => void decideProposal(proposal, true)}
            >
              {busyProposal === proposal.proposalId
                ? 'Assegnazione in corso'
                : 'Accetta proposta'}
            </AppButton>
            <AppButton
              kind="secondary"
              disabled={busyProposal !== undefined}
              onPress={() => void decideProposal(proposal, false)}
            >
              Rifiuta proposta
            </AppButton>
          </View>
        </MockupPanel>
      ))}
      <ListeningFootnote />
    </AppPage>
  );
}

const styles = StyleSheet.create({
  desktop: { paddingTop: 44, paddingHorizontal: 36, maxWidth: 1420, gap: 30 },
  compact: { paddingTop: foundations.space.m, gap: foundations.space.m },
  welcome: {
    paddingLeft: foundations.space.xl,
    minHeight: 100,
    paddingRight: 60,
    justifyContent: 'center',
    gap: foundations.space.xs,
  },
  welcomeCompact: {
    minHeight: 0,
    backgroundColor: mockup.selected,
    borderRadius: foundations.radius.card,
    paddingHorizontal: foundations.space.m,
    paddingVertical: foundations.space.l,
  },
  title: { color: mockup.rail, fontWeight: '700' },
  note: { color: mockup.subdued },
  tiles: {
    flexDirection: 'row',
    alignItems: 'stretch',
    gap: foundations.space.m,
  },
  tile: {
    flex: 1,
    minWidth: 0,
    padding: foundations.space.m,
    borderRadius: foundations.radius.large,
    gap: foundations.space.xs,
    alignItems: 'flex-start',
    justifyContent: 'center',
    backgroundColor: mockup.panel,
    minHeight: 108,
  },
  proposals: { backgroundColor: mockup.lavender },
  proposalDetails: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    justifyContent: 'space-between',
    alignItems: 'baseline',
    gap: foundations.space.s,
  },
  category: {
    borderRadius: 24,
    backgroundColor: mockup.lavender,
    color: mockup.rail,
    paddingHorizontal: foundations.space.m,
    paddingVertical: foundations.space.xs,
  },
});
