import { render, screen } from '@testing-library/react-native';
import type { PropsWithChildren } from 'react';
import { PaperProvider } from 'react-native-paper';
import { InformationNotice } from '../../components/access/InformationNotice';
import { GuidePage } from '../../components/guide/GuidePage';
import Home from '../../app/index';
import { theme } from '../../src/design/theme';

jest.mock('expo-router', () => ({
  Link: ({ children }: PropsWithChildren) => children,
}));

function TestProviders({ children }: PropsWithChildren) {
  return <PaperProvider theme={theme}>{children}</PaperProvider>;
}

type SampleOwner = 'home' | 'notice' | 'guide';

type ReadabilitySample = {
  id: string;
  owner: SampleOwner;
  text: string;
  words: number;
  letters: number;
};

const samples: ReadabilitySample[] = [
  {
    id: 'home.serviceSummary',
    owner: 'home',
    text: 'Qui puoi chiedere ascolto.',
    words: 4,
    letters: 22,
  },
  {
    id: 'access.privacyIntro',
    owner: 'notice',
    text: 'Leggi come usiamo i tuoi dati.',
    words: 6,
    letters: 24,
  },
  {
    id: 'service.limits',
    owner: 'notice',
    text: 'Il servizio non offre emergenza.',
    words: 5,
    letters: 27,
  },
  {
    id: 'guide.exit',
    owner: 'guide',
    text: 'Puoi uscire quando vuoi.',
    words: 4,
    letters: 20,
  },
];

function renderSample(owner: SampleOwner) {
  switch (owner) {
    case 'home':
      return render(<Home />, { wrapper: TestProviders });
    case 'notice':
      return render(<InformationNotice />, { wrapper: TestProviders });
    case 'guide':
      return render(<GuidePage />, { wrapper: TestProviders });
  }
}

function gulpease(text: string) {
  const sentences = (text.match(/[.!?]+/gu) ?? []).length;
  const words = text.trim().split(/\s+/u).length;
  const letters = (text.match(/\p{L}/gu) ?? []).length;

  return {
    sentences,
    words,
    letters,
    score: 89 + (300 * sentences - 10 * letters) / words,
  };
}

it.each(samples)(
  '[IV_2_2e7f42a25aab9c8d] [RNF_U_1] $id is visible and exceeds 80 with deterministic GULPEASE counts',
  async (sample) => {
    await renderSample(sample.owner);

    expect(screen.getByText(sample.text)).toBeTruthy();

    const result = gulpease(sample.text);
    expect(result.sentences).toBe(1);
    expect(result.words).toBe(sample.words);
    expect(result.letters).toBe(sample.letters);
    expect(result.score).toBeGreaterThan(80);
  },
);
