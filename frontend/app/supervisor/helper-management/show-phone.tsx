import { router, useLocalSearchParams } from 'expo-router';
import { useEffect, useState } from 'react';
import { View } from 'react-native';
import { Text } from 'react-native-paper';
import {
  AppPage,
  PageHeading,
  layoutStyles,
} from '../../../components/layouts/AppPage';
import { AppCard } from '../../../components/ui/AppCard';
import { AppButton } from '../../../components/ui/AppButton';
import { StatusBanner } from '../../../components/ui/StatusBanner';
import { getRestClient } from '../../../src/api/client';
import { getHelperContact } from '../../../src/generated/sdk.gen';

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
    <AppPage narrow>
      <PageHeading title="Contatto Helper" />
      <AppCard>
        {error ? (
          <StatusBanner
            title="Contatto non disponibile"
            message={error}
            tone="error"
          />
        ) : null}
        <Text variant={phone ? 'titleMedium' : 'bodyMedium'}>
          {phone
            ? `Telefono simulato (non contattabile): ${phone}`
            : 'Nessun numero è disponibile per questo Helper. La richiesta autorizzata è stata registrata.'}
        </Text>
        <View style={layoutStyles.actions}>
          <AppButton kind="secondary" onPress={() => router.back()}>
            Torna alla gestione Helper
          </AppButton>
        </View>
      </AppCard>
    </AppPage>
  );
}
