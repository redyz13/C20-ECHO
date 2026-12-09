import { Link, router } from 'expo-router';
import { useEffect, useState } from 'react';
import { useWindowDimensions, View } from 'react-native';
import { Text } from 'react-native-paper';
import {
  AppPage,
  PageHeading,
  SectionHeading,
  layoutStyles,
} from '../../components/layouts/AppPage';
import { ActionCard } from '../../components/layouts/ActionCard';
import { AppCard } from '../../components/ui/AppCard';
import { EmptyState } from '../../components/ui/EmptyState';
import { themeLabel } from '../../src/design/themeLabels';
import { AppButton } from '../../components/ui/AppButton';
import { StatusBanner } from '../../components/ui/StatusBanner';
import { getRestClient } from '../../src/api/client';
import { readSessionCredential } from '../../src/auth/session';
import {
  acceptMatchingProposal,
  listMyProposals,
  rejectMatchingProposal,
} from '../../src/generated/sdk.gen';
import type { MatchingProposal } from '../../src/generated/types.gen';

export default function HelperDashboard() {
  const { width } = useWindowDimensions();
  const wide = width >= 1060;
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
    <AppPage>
      <PageHeading
        title="Area Helper"
        description="Segui le richieste di ascolto e organizza la tua disponibilità."
      />
      <View style={wide ? layoutStyles.columns : layoutStyles.stack}>
        <View style={[layoutStyles.stack, wide && layoutStyles.mainColumn]}>
          {current?.sessionId ? (
            <AppCard tone="brand">
              <SectionHeading title="Sessione di ascolto" icon="message-text" />
              <View style={layoutStyles.actions}>
                <Link
                  href={{
                    pathname: '/helper/session/',
                    params: { sessionId: current.sessionId },
                  }}
                  asChild
                >
                  <AppButton>Riprendi la sessione</AppButton>
                </Link>
              </View>
            </AppCard>
          ) : null}
          <SectionHeading title="Proposte di ascolto" />
          {proposalError ? (
            <StatusBanner
              title="Proposte non aggiornate"
              message={proposalError}
              tone="warning"
            />
          ) : null}
          {pending.length === 0 && !proposalError ? (
            <AppCard>
              <EmptyState
                title="Nessuna proposta in attesa"
                message="Le proposte arrivano durante gli orari di disponibilità."
                icon="inbox"
              />
            </AppCard>
          ) : null}
          {pending.map((proposal) => (
            <AppCard key={proposal.proposalId}>
              <SectionHeading
                title="Richiesta di ascolto"
                description={
                  proposal.desiredChannel === 'CHAT' ? 'Chat' : 'Chiamata audio'
                }
                icon={
                  proposal.desiredChannel === 'CHAT'
                    ? 'message-text'
                    : 'microphone-outline'
                }
              />
              <Text>
                Categorie: {proposal.categoryIds.map(themeLabel).join(', ')}
              </Text>
              {proposal.description ? (
                <Text>{proposal.description}</Text>
              ) : null}
              <Text>
                Rispondi entro le{' '}
                {new Date(proposal.expiresAt).toLocaleTimeString('it-IT')}
              </Text>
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
                  kind="text"
                  disabled={busyProposal !== undefined}
                  onPress={() => void decideProposal(proposal, false)}
                >
                  Rifiuta proposta
                </AppButton>
              </View>
            </AppCard>
          ))}
        </View>
        <View style={[layoutStyles.stack, wide && layoutStyles.sideColumn]}>
          <ActionCard
            title="Disponibilità"
            description="Imposta gli orari e consulta temi e idoneità."
            icon="calendar-clock"
            href="/helper/availability/"
            action="Gestisci orari"
          />
          <ActionCard
            title="Profilo Helper"
            description="Consulta i dati verificati e aggiorna le tue preferenze."
            icon="account"
            href="/helper/profile/"
            action="Profilo Helper"
          />
        </View>
      </View>
    </AppPage>
  );
}
