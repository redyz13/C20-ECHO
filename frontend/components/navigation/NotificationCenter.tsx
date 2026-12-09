import { useState } from 'react';
import { ScrollView, StyleSheet, View } from 'react-native';
import { Dialog, Portal, Text } from 'react-native-paper';
import { useQuery } from '@tanstack/react-query';
import { getRestClient } from '../../src/api/client';
import { readSessionCredential } from '../../src/auth/session';
import { colors, foundations } from '../../src/design/theme';
import { listMyNotifications } from '../../src/generated/sdk.gen';
import type { Notification } from '../../src/generated/types.gen';
import { AppButton } from '../ui/AppButton';
import { EmptyState } from '../ui/EmptyState';
import { IconBadge } from '../ui/IconBadge';
import { LoadingState } from '../ui/LoadingState';
import { StatusBanner } from '../ui/StatusBanner';

const messages: Record<Notification['type'], string> = {
  MATCHING_PROPOSAL: 'Nuova proposta di ascolto',
  REQUEST_OUTCOME: 'Aggiornamento sulla richiesta di ascolto',
  ESCALATION_REQUEST: 'Richiesta di Safe Escalation',
  SUPERVISOR_ALERT: 'Nuova segnalazione da esaminare',
  QUALIFICATION_UPDATE: 'Aggiornamento delle qualifiche',
};

export function NotificationCenter({
  sessionId,
  chrome = false,
}: {
  sessionId: string;
  chrome?: boolean;
}) {
  const [visible, setVisible] = useState(false);
  const notifications = useQuery({
    queryKey: ['my-notifications', sessionId],
    gcTime: 0,
    enabled: visible,
    retry: false,
    staleTime: 0,
    queryFn: async () => {
      const client = getRestClient(await readSessionCredential());
      if (!client) throw new Error('Notifications API is not configured');
      const { data } = await listMyNotifications({
        client,
        throwOnError: true,
      });
      return data;
    },
  });
  const items = notifications.data;

  return (
    <>
      <AppButton
        icon="bell-outline"
        accessibilityLabel="Notifiche"
        kind={chrome ? 'secondary' : 'text'}
        onPress={() => setVisible(true)}
      >
        {chrome ? null : 'Notifiche'}
      </AppButton>
      <Portal>
        <Dialog
          visible={visible}
          onDismiss={() => setVisible(false)}
          style={styles.dialog}
        >
          <Dialog.Title>Notifiche</Dialog.Title>
          <Dialog.ScrollArea style={styles.region}>
            <ScrollView contentContainerStyle={styles.list}>
              {notifications.isFetching ? (
                <LoadingState label="Caricamento delle notifiche" />
              ) : null}
              {notifications.isError ? (
                <StatusBanner
                  title="Notifiche non disponibili"
                  message="Riprova tra poco."
                  tone="error"
                />
              ) : null}
              {!notifications.isFetching &&
              !notifications.isError &&
              items?.length === 0 ? (
                <EmptyState
                  title="Nessuna notifica"
                  message="Qui trovi gli aggiornamenti sulle attività della tua area."
                />
              ) : null}
              {!notifications.isFetching && !notifications.isError
                ? items?.map((item) => (
                    <View key={item.notificationId} style={styles.row}>
                      <IconBadge icon="bell-outline" size={36} />
                      <View style={styles.copy}>
                        <Text variant="titleSmall">{messages[item.type]}</Text>
                        <Text variant="bodySmall" style={styles.date}>
                          {new Date(item.createdAt).toLocaleString('it-IT', {
                            dateStyle: 'medium',
                            timeStyle: 'short',
                          })}
                        </Text>
                      </View>
                    </View>
                  ))
                : null}
            </ScrollView>
          </Dialog.ScrollArea>
          <Dialog.Actions>
            {notifications.isError ? (
              <AppButton
                kind="secondary"
                onPress={() => void notifications.refetch()}
              >
                Riprova
              </AppButton>
            ) : null}
            <AppButton kind="text" onPress={() => setVisible(false)}>
              Chiudi
            </AppButton>
          </Dialog.Actions>
        </Dialog>
      </Portal>
    </>
  );
}

const styles = StyleSheet.create({
  dialog: {
    width: '92%',
    maxWidth: 480,
    alignSelf: 'center',
    backgroundColor: colors.surface,
  },
  region: { maxHeight: 360, paddingHorizontal: foundations.space.l },
  list: { gap: foundations.space.s, paddingVertical: foundations.space.m },
  row: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: foundations.space.m,
    paddingVertical: foundations.space.s,
    borderBottomWidth: 1,
    borderColor: colors.hairline,
  },
  copy: { flex: 1, minWidth: 0, gap: foundations.space.xs },
  date: { color: colors.mutedText },
});
