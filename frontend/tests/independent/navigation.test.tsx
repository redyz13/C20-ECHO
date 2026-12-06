import { render, screen, within } from '@testing-library/react-native';
import type { PropsWithChildren } from 'react';
import { PaperProvider } from 'react-native-paper';
import { usePathname } from 'expo-router';
import {
  RoleNavigation,
  type EchoRole,
} from '../../components/navigation/RoleNavigation';
import { theme } from '../../src/design/theme';

jest.mock('expo-router', () => ({
  Link: ({ children }: PropsWithChildren) => children,
  usePathname: jest.fn(),
}));

type NavigationCase = {
  role: EchoRole;
  pathname: string;
  links: string[];
};

const navigationCases: NavigationCase[] = [
  {
    role: 'caller',
    pathname: '/caller/',
    links: ['Inizio', 'Profilo', 'Richiesta', 'Esci'],
  },
  {
    role: 'guest',
    pathname: '/guest/',
    links: ['Area ospiti', 'Richiesta', 'Esci'],
  },
  {
    role: 'helper',
    pathname: '/helper/',
    links: ['Inizio', 'Disponibilità', 'Profilo'],
  },
  {
    role: 'supervisor',
    pathname: '/supervisor/',
    links: ['Inizio', 'Helper', 'Report', 'Profilo'],
  },
];

function TestProviders({ children }: PropsWithChildren) {
  return <PaperProvider theme={theme}>{children}</PaperProvider>;
}

it.each(navigationCases)(
  '[IV_2_ece95a556063bb49] [RNF_PA_1] $role navigation exposes its labeled destinations',
  async ({ role, pathname, links }) => {
    jest.mocked(usePathname).mockReturnValue(pathname);

    await render(<RoleNavigation role={role} />, { wrapper: TestProviders });

    const navigation = screen.getByLabelText(`Navigazione ${role}`);
    expect(within(navigation).getAllByRole('link')).toHaveLength(links.length);

    for (const label of links) {
      expect(
        within(navigation).getByRole('link', { name: label }),
      ).toBeTruthy();
    }
  },
);

it('[IV_2_ece95a556063bb49] [RNF_PA_1] guest navigation does not expose registered-user destinations', async () => {
  jest.mocked(usePathname).mockReturnValue('/guest/');

  await render(<RoleNavigation role="guest" />, { wrapper: TestProviders });

  const navigation = screen.getByLabelText('Navigazione guest');
  expect(
    within(navigation).queryByRole('link', { name: 'Profilo' }),
  ).toBeNull();
  expect(
    within(navigation).queryByRole('link', { name: 'Disponibilità' }),
  ).toBeNull();
  expect(within(navigation).queryByRole('link', { name: 'Helper' })).toBeNull();
  expect(within(navigation).queryByRole('link', { name: 'Report' })).toBeNull();
});
