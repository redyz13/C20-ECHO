import { Link, router } from 'expo-router';
import { useEffect, useState } from 'react';
import { ScrollView, StyleSheet, View } from 'react-native';
import { Text } from 'react-native-paper';
import { AppButton } from '../../components/ui/AppButton';
import { StatusBanner } from '../../components/ui/StatusBanner';
import { getRestClient } from '../../src/api/client';
import { readSessionCredential } from '../../src/auth/session';
import {
  acceptMatchingProposal,
  getAccessSession,
  listMyProposals,
  logout,
  rejectMatchingProposal,
} from '../../src/generated/sdk.gen';
import type {
  AccessSession,
  MatchingProposal,
} from '../../src/generated/types.gen';
import { colors, foundations } from '../../src/design/theme';

export default function HelperDashboard() {
  const [session, setSession] = useState<AccessSession>();
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);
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

  async function endSession() {
    const client = getRestClient();
    if (!client) return;
    setBusy(true);
    try {
      await logout({ client, throwOnError: true });
      router.replace('/');
    } catch {
      setError('Non è stato possibile chiudere la sessione. Riprova.');
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    let active = true;
    const client = getRestClient();
    if (!client) {
      void Promise.resolve().then(() => {
        if (active) setError('Il servizio di accesso non è configurato.');
      });
      return () => {
        active = false;
      };
    }
    void getAccessSession({ client, throwOnError: true })
      .then(({ data }) => {
        if (active && data.role === 'HELPER') setSession(data);
        else if (active)
          setError('La sessione non corrisponde al ruolo Helper.');
      })
      .catch(() => {
        if (active) setError('Sessione non disponibile. Accedi di nuovo.');
      });
    return () => {
      active = false;
    };
  }, []);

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

  return (
    <ScrollView contentContainerStyle={styles.content}>
      <Text
        accessibilityRole="header"
        variant="headlineSmall"
        style={styles.title}
      >
        Area Helper
      </Text>
      {error ? (
        <StatusBanner
          title="Sessione non disponibile"
          message={error}
          tone="error"
        />
      ) : null}
      {session ? (
        <Text>
          Sessione verificata, valida fino al{' '}
          {new Date(session.expiresAt).toLocaleString('it-IT')}.
        </Text>
      ) : null}
      <Text>
        Gestisci il profilo e gli intervalli di disponibilità verificati.
      </Text>
      <Text
        accessibilityRole="header"
        variant="titleLarge"
        style={styles.title}
      >
        Proposte di ascolto
      </Text>
      {proposalError ? (
        <StatusBanner
          title="Proposte non aggiornate"
          message={proposalError}
          tone="warning"
        />
      ) : null}
      {proposals.length === 0 && !proposalError ? (
        <Text>Non ci sono proposte in attesa.</Text>
      ) : null}
      {proposals.map((proposal) => (
        <View key={proposal.proposalId} style={styles.proposal}>
          <Text variant="titleMedium" style={styles.title}>
            Richiesta di ascolto
          </Text>
          <Text>
            Categorie:{' '}
            {proposal.categoryIds
              .map((category) =>
                category === 'ANXIETY'
                  ? 'Ansia'
                  : category === 'LONELINESS'
                    ? 'Solitudine'
                    : category,
              )
              .join(', ')}
          </Text>
          {proposal.description ? <Text>{proposal.description}</Text> : null}
          <Text>
            Canale: {proposal.desiredChannel === 'CHAT' ? 'chat' : 'audio'}
          </Text>
          <Text>
            Rispondi entro il{' '}
            {new Date(proposal.expiresAt).toLocaleTimeString('it-IT')}
          </Text>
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
      ))}
      <Link href="/helper/profile/" asChild>
        <AppButton>Profilo Helper</AppButton>
      </Link>
      <Link href="/helper/availability/" asChild>
        <AppButton kind="secondary">Disponibilità</AppButton>
      </Link>
      <Link href="/helper/session/" asChild>
        <AppButton kind="secondary">Sessione attiva</AppButton>
      </Link>
      <AppButton
        kind="secondary"
        disabled={busy}
        onPress={() => void endSession()}
      >
        Esci
      </AppButton>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  content: { gap: foundations.space.m, padding: foundations.space.l },
  title: { color: colors.text },
  proposal: {
    gap: foundations.space.s,
    borderRadius: foundations.radius.card,
    padding: foundations.space.l,
    backgroundColor: colors.surface,
  },
});
