import { Stack } from 'expo-router';
import Head from 'expo-router/head';
import { StatusBar } from 'expo-status-bar';
import { EchoProviders } from '../src/design/EchoProviders';
import { colors } from '../src/design/theme';

export default function RootLayout() {
  return (
    <EchoProviders>
      <Head>
        <title>E.C.H.O.</title>
      </Head>
      <StatusBar style="dark" />
      <Stack
        screenOptions={{
          headerShown: false,
          contentStyle: { backgroundColor: colors.background },
        }}
      />
    </EchoProviders>
  );
}
