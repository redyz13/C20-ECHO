import { router, useLocalSearchParams } from 'expo-router';
import { useEffect, useState } from 'react';
import { ScrollView, StyleSheet } from 'react-native';
import { Text } from 'react-native-paper';
import { AppButton } from '../../../components/ui/AppButton';
import { StatusBanner } from '../../../components/ui/StatusBanner';
import { getRestClient } from '../../../src/api/client';
import { getHelperContact } from '../../../src/generated/sdk.gen';
import { colors, foundations } from '../../../src/design/theme';

export default function ShowPhone() {
  const { helperId } = useLocalSearchParams<{ helperId: string }>();
  const [phone, setPhone] = useState<string>();
  const [error, setError] = useState<string>();

  useEffect(() => {
    let active = true;
    const client = getRestClient();
    if (!client || !helperId) {
      void Promise.resolve().then(() => {
        if (active) setError('Seleziona un Helper valido e riprova.');
      });
      return () => {
        active = false;
      };
    }
    void getHelperContact({
      client,
      path: { helperId },
      throwOnError: true,
    })
      .then(({ data }) => {
        if (active) setPhone(data.phoneNumber ?? undefined);
      })
      .catch(() => {
        if (active)
          setError(
            'Contatto non disponibile o accesso Supervisor non autorizzato.',
          );
      });
    return () => {
      active = false;
    };
  }, [helperId]);

  return (
    <ScrollView contentContainerStyle={styles.content}>
      <Text
        accessibilityRole="header"
        variant="headlineSmall"
        style={styles.title}
      >
        Contatto Helper
      </Text>
      {error ? (
        <StatusBanner
          title="Contatto non disponibile"
          message={error}
          tone="error"
        />
      ) : null}
      <Text>
        {phone
          ? `Telefono simulato (non contattabile): ${phone}`
          : 'Nessun numero è disponibile per questo Helper. La richiesta autorizzata è stata registrata.'}
      </Text>
      <AppButton kind="secondary" onPress={() => router.back()}>
        Torna alla gestione Helper
      </AppButton>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  content: { gap: foundations.space.m, padding: foundations.space.l },
  title: { color: colors.text },
});
