import { render, screen } from '@testing-library/react-native';
import type { PropsWithChildren } from 'react';
import { PaperProvider } from 'react-native-paper';
import { InformationNotice } from '../../components/access/InformationNotice';
import { GuidePage } from '../../components/guide/GuidePage';
import { theme } from '../../src/design/theme';

jest.mock('expo-router', () => ({
  Link: ({ children }: PropsWithChildren) => children,
}));

function TestProviders({ children }: PropsWithChildren) {
  return <PaperProvider theme={theme}>{children}</PaperProvider>;
}

it('[IV_2_3c355bb96561906a] [RNF_L_3] explains service use, data processing, and current limits without collecting consent', async () => {
  await render(<InformationNotice />, { wrapper: TestProviders });

  expect(
    screen.getByText(
      'E.C.H.O. propone uno spazio di ascolto e orientamento. Non è un servizio professionale né un servizio di emergenza.',
    ),
  ).toBeTruthy();
  expect(screen.getByText('Privacy e uso dei dati')).toBeTruthy();
  expect(screen.getByText('Leggi come usiamo i tuoi dati.')).toBeTruthy();
  expect(
    screen.getByText(
      /I contenuti delle conversazioni non vengono conservati in modo permanente\./,
    ),
  ).toBeTruthy();
  expect(screen.getByText('Il servizio non offre emergenza.')).toBeTruthy();
  expect(
    screen.getByText(
      /questa pagina non raccoglie consensi e non avvia una richiesta\./i,
    ),
  ).toBeTruthy();
  expect(screen.queryByRole('button', { name: /consenso/i })).toBeNull();
});

it('[IV_2_ece95a556063bb49] [RNF_PA_1] provides an accessible guide with privacy, limits, and reusable workflow sections', async () => {
  await render(<GuidePage />, { wrapper: TestProviders });

  expect(screen.getByRole('button', { name: 'Pagina iniziale' })).toBeTruthy();

  for (const section of [
    'A cosa serve',
    'Come orientarsi',
    'Richiesta e annullamento',
    'Sessione e feedback',
    'Profilo e disponibilità',
    'Gestione e segnalazioni',
    'Privacy e limiti',
    'Uscire',
  ]) {
    expect(screen.getByRole('header', { name: section })).toBeTruthy();
  }

  expect(
    screen.getByText(
      /Le funzioni operative saranno disponibili solo dopo la loro integrazione\./,
    ),
  ).toBeTruthy();
  expect(
    screen.getByText(
      /non sostituisce un aiuto professionale e non è un servizio di emergenza\./i,
    ),
  ).toBeTruthy();
  expect(
    screen.getByText(
      /questa guida non sostituisce un’informativa o una richiesta di consenso\./,
    ),
  ).toBeTruthy();
});
