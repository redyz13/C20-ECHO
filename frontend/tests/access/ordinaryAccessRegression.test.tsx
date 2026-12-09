import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import {
  fireEvent,
  render,
  screen,
  waitFor,
} from '@testing-library/react-native';
import { router, usePathname } from 'expo-router';
import type { PropsWithChildren, ReactElement } from 'react';
import { Text, PaperProvider } from 'react-native-paper';
import { SafeAreaProvider } from 'react-native-safe-area-context';
import AccessInformation from '../../app/access';
import CallerLogout from '../../app/caller/logout';
import { RoleLayout } from '../../components/layouts/RoleLayout';
import { getRestClient } from '../../src/api/client';
import {
  clearPendingBinding,
  clearSessionCredential,
  readSessionCredential,
} from '../../src/auth/session';
import { theme } from '../../src/design/theme';
import { createClient } from '../../src/generated/client';
import {
  admitGuest,
  getAccessInformation,
  getAccessSession,
  logout,
  requestParentalAuthorization,
  startOrdinaryAccess,
} from '../../src/generated/sdk.gen';
import type {
  AccessInformation as Information,
  AccessOutcome,
  AccessSession,
} from '../../src/generated/types.gen';

jest.mock('expo-constants', () => ({
  __esModule: true,
  default: {
    expoConfig: {
      extra: { publicEnvironment: { apiUrl: 'https://echo.example.test' } },
    },
  },
}));
jest.mock('expo-router', () => ({
  Link: ({ children }: PropsWithChildren) => children,
  router: { replace: jest.fn() },
  usePathname: jest.fn(),
}));
jest.mock('../../src/api/client', () => ({ getRestClient: jest.fn() }));
jest.mock('../../src/auth/session', () => ({
  readSessionCredential: jest.fn(),
  clearSessionCredential: jest.fn(),
  clearPendingBinding: jest.fn(),
}));
jest.mock('../../src/generated/sdk.gen', () => ({
  admitGuest: jest.fn(),
  getAccessInformation: jest.fn(),
  getAccessSession: jest.fn(),
  startOrdinaryAccess: jest.fn(),
  requestParentalAuthorization: jest.fn(),
  logout: jest.fn(),
}));

const information: Information = {
  minimumAge: 14,
  ageDeclarationRequired: true,
  parentalAuthorizationRequired: true,
  noticeVersion: 'echo-access-v1',
};
const session: AccessSession = {
  sessionId: '00000000-0000-4000-8000-000000000001',
  role: 'CALLER',
  authenticated: true,
  mode: 'ORDINARY',
  expiresAt: '2026-11-30T20:00:00Z',
  ageCategory: 'MINOR',
};
const challengeId = '00000000-0000-4000-8000-000000000002';

// Only the external REST boundary is simulated here. The actual screen and
// its navigation, questionnaire and feedback logic are exercised.
function result<T>(data: T, status = 200) {
  return {
    data,
    request: new Request('https://echo.example.test/api/v1/access/session'),
    response: new Response(null, { status }),
  };
}

let queryClient: QueryClient;
beforeEach(() => {
  jest.resetAllMocks();
  queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false, gcTime: Infinity } },
  });
  jest
    .mocked(getRestClient)
    .mockReturnValue(createClient({ baseUrl: 'https://echo.example.test' }));
  jest.mocked(usePathname).mockReturnValue('/caller/profile/');
  jest
    .mocked(readSessionCredential)
    .mockResolvedValue('synthetic-opaque-token');
  jest.mocked(clearSessionCredential).mockResolvedValue(undefined);
  jest.mocked(clearPendingBinding).mockResolvedValue(undefined);
  jest.mocked(getAccessInformation).mockResolvedValue(result(information));
});
afterEach(() => {
  queryClient.clear();
  jest.resetAllMocks();
});

function Providers({ children }: PropsWithChildren) {
  return (
    <SafeAreaProvider
      initialMetrics={{
        frame: { x: 0, y: 0, width: 400, height: 800 },
        insets: { top: 0, right: 0, bottom: 0, left: 0 },
      }}
    >
      <QueryClientProvider client={queryClient}>
        <PaperProvider theme={theme}>{children}</PaperProvider>
      </QueryClientProvider>
    </SafeAreaProvider>
  );
}

async function withScreen(
  element: ReactElement,
  exercise: () => Promise<void>,
) {
  const view = await render(element, { wrapper: Providers });
  try {
    await exercise();
  } finally {
    await view.unmount();
  }
}

async function begin(label: string) {
  await fireEvent.press(screen.getByText(label));
  await fireEvent.press(
    screen.getByRole('checkbox', { name: /^Ho letto le informazioni/ }),
  );
  const login = screen.getByRole('button', {
    name: 'Continua con SPID (simulazione)',
  });
  await waitFor(() => expect(login).not.toBeDisabled());
  await fireEvent.press(login);
}

it('TC_1.2 - a provider refusal communicates alternative resources and does not navigate', async () => {
  const refused: AccessOutcome = { status: 'REFUSED' };
  jest.mocked(startOrdinaryAccess).mockResolvedValue(result(refused));
  await withScreen(<AccessInformation />, async () => {
    await begin('18 anni o più');
    expect(
      await screen.findByText(
        /Se hai meno di 14 anni, consulta il Telefono Azzurro/,
      ),
    ).toBeTruthy();
    expect(startOrdinaryAccess).toHaveBeenCalledWith(
      expect.objectContaining({
        body: {
          declaredAgeCategory: 'ADULT',
          consentAccepted: true,
          consentVersion: information.noticeVersion,
          authenticationMethod: 'SPID',
        },
      }),
    );
    expect(requestParentalAuthorization).not.toHaveBeenCalled();
    expect(router.replace).not.toHaveBeenCalled();
  });
});

it.each([
  { id: 'TC_2.4', created: true },
  { id: 'TC_2.9', created: false },
])(
  '$id - successful simulated minor authorization opens the personal area',
  async ({ created }) => {
    const challenge: AccessOutcome = {
      status: 'PARENTAL_AUTHORIZATION_REQUIRED',
      accessChallengeId: challengeId,
    };
    const authorized: AccessOutcome = {
      status: 'AUTHENTICATED',
      session,
      accountCreated: created,
    };
    jest.mocked(startOrdinaryAccess).mockResolvedValue(result(challenge));
    jest
      .mocked(requestParentalAuthorization)
      .mockResolvedValue(result(authorized));
    await withScreen(<AccessInformation />, async () => {
      await begin('Da 14 a 17 anni');
      const authorize = await screen.findByRole('button', {
        name: 'Verifica autorizzazione genitore/tutore',
      });
      expect(router.replace).not.toHaveBeenCalled();
      await fireEvent.press(authorize);
      expect(startOrdinaryAccess).toHaveBeenCalledWith(
        expect.objectContaining({
          body: {
            declaredAgeCategory: 'MINOR',
            consentAccepted: true,
            consentVersion: information.noticeVersion,
            authenticationMethod: 'SPID',
          },
        }),
      );
      expect(requestParentalAuthorization).toHaveBeenCalledWith(
        expect.objectContaining({ body: { accessChallengeId: challengeId } }),
      );
      if (created) {
        expect(
          await screen.findByText('Registrazione completata'),
        ).toBeTruthy();
        expect(router.replace).not.toHaveBeenCalled();
        await fireEvent.press(
          screen.getByRole('button', { name: 'Accedi all’area personale' }),
        );
      }
      await waitFor(() =>
        expect(router.replace).toHaveBeenCalledWith('/caller/'),
      );
      if (!created)
        expect(screen.queryByText('Registrazione completata')).toBeNull();
      expect(
        screen.queryByRole('button', {
          name: 'Verifica autorizzazione genitore/tutore',
        }),
      ).toBeNull();
    });
  },
);

it('RF_GA_5 - logout clears client session and query cache after server success', async () => {
  jest.mocked(logout).mockResolvedValue(result(undefined, 204));
  queryClient.setQueryData(['access-session'], session);
  expect(queryClient.getQueryData(['access-session'])).toEqual(session);
  await withScreen(<CallerLogout />, async () => {
    await fireEvent.press(screen.getByRole('button', { name: 'Esci' }));
    await waitFor(() => expect(router.replace).toHaveBeenCalledWith('/'));
    expect(logout).toHaveBeenCalledTimes(1);
    expect(clearSessionCredential).toHaveBeenCalledTimes(1);
    expect(clearPendingBinding).toHaveBeenCalledTimes(1);
    expect(queryClient.getQueryData(['access-session'])).toBeUndefined();
  });
});

it('RF_GA_5 - a direct protected leaf with a rejected session never renders its content', async () => {
  jest
    .mocked(getAccessSession)
    .mockRejectedValue(new Error('AUTHENTICATION_REQUIRED'));
  await withScreen(
    <RoleLayout role="caller">
      <Text>Protected content</Text>
    </RoleLayout>,
    async () => {
      expect(await screen.findByText('Accesso non autorizzato')).toBeTruthy();
      await waitFor(() =>
        expect(router.replace).toHaveBeenCalledWith('/access/'),
      );
      expect(screen.queryByText('Protected content')).toBeNull();
    },
  );
});

it.each([
  {
    label: 'Helper',
    identity: 'HELPER_ADULT',
    role: 'HELPER',
    path: '/helper/',
  },
  {
    label: 'Supervisor',
    identity: 'SUPERVISOR_ADULT',
    role: 'SUPERVISOR',
    path: '/supervisor/',
  },
] as const)(
  'demo $label selects a synthetic identity and navigates only after admission',
  async ({ label, identity, role, path }) => {
    jest
      .mocked(getAccessInformation)
      .mockResolvedValue(
        result({ ...information, demoIdentitiesEnabled: true }),
      );
    const admitted: AccessOutcome = {
      status: 'AUTHENTICATED',
      session: { ...session, role, ageCategory: 'ADULT' },
      accountCreated: false,
    };
    jest.mocked(startOrdinaryAccess).mockResolvedValue(result(admitted));
    await withScreen(<AccessInformation />, async () => {
      await fireEvent.press(screen.getByText('18 anni o più'));
      await fireEvent.press(await screen.findByText(label));
      await fireEvent.changeText(
        screen.getByLabelText('Codice ente partner'),
        'ECHO-PARTNER',
      );
      await fireEvent.press(
        screen.getByRole('checkbox', { name: /^Ho letto le informazioni/ }),
      );
      expect(router.replace).not.toHaveBeenCalled();
      await fireEvent.press(
        screen.getByRole('button', { name: 'Continua con SPID (simulazione)' }),
      );
      await waitFor(() => expect(router.replace).toHaveBeenCalledWith(path));
      expect(startOrdinaryAccess).toHaveBeenCalledWith(
        expect.objectContaining({
          body: {
            declaredAgeCategory: 'ADULT',
            consentAccepted: true,
            consentVersion: information.noticeVersion,
            authenticationMethod: 'SPID',
            entityCode: 'ECHO-PARTNER',
            demoIdentity: identity,
          },
        }),
      );
    });
  },
);

it('RF_GA_2 · changing to guest access clears the unconfirmed parental step', async () => {
  const challenge: AccessOutcome = {
    status: 'PARENTAL_AUTHORIZATION_REQUIRED',
    accessChallengeId: challengeId,
  };
  let release: () => void = () => undefined;
  jest.mocked(startOrdinaryAccess).mockReturnValueOnce(
    new Promise<ReturnType<typeof result<AccessOutcome>>>((resolve) => {
      release = () => resolve(result(challenge));
    }),
  );

  await withScreen(<AccessInformation />, async () => {
    await begin('Da 14 a 17 anni');
    const difficulty = screen.getByRole('checkbox', {
      name: /^Coinvolgere un genitore/,
    });
    expect(difficulty).toBeDisabled();
    expect(
      screen.queryByRole('button', { name: 'Continua in modalità ospite' }),
    ).toBeNull();
    release();

    await screen.findByRole('button', {
      name: 'Verifica autorizzazione genitore/tutore',
    });
    expect(
      screen.queryByRole('button', { name: 'Continua con SPID (simulazione)' }),
    ).toBeNull();
    await fireEvent.press(difficulty);
    expect(
      screen.getByRole('button', { name: 'Continua in modalità ospite' }),
    ).toBeEnabled();
    expect(
      screen.queryByRole('button', {
        name: 'Verifica autorizzazione genitore/tutore',
      }),
    ).toBeNull();
    expect(
      screen.queryByRole('button', { name: 'Continua con SPID (simulazione)' }),
    ).toBeNull();
    expect(requestParentalAuthorization).not.toHaveBeenCalled();
    expect(admitGuest).not.toHaveBeenCalled();
    expect(router.replace).not.toHaveBeenCalled();

    await fireEvent.press(
      screen.getByRole('checkbox', { name: /^Coinvolgere un genitore/ }),
    );
    expect(
      screen.getByRole('button', { name: 'Continua con SPID (simulazione)' }),
    ).toBeEnabled();
    expect(
      screen.queryByRole('button', {
        name: 'Verifica autorizzazione genitore/tutore',
      }),
    ).toBeNull();
  });
});
