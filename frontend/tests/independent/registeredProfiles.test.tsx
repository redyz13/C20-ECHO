import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import {
  fireEvent,
  render,
  screen,
  waitFor,
} from '@testing-library/react-native';
import { router } from 'expo-router';
import type { PropsWithChildren } from 'react';
import { PaperProvider } from 'react-native-paper';
import { SafeAreaProvider } from 'react-native-safe-area-context';
import AccessInformation from '../../app/access';
import { getRestClient } from '../../src/api/client';
import { theme } from '../../src/design/theme';
import { createClient } from '../../src/generated/client';
import {
  getAccessInformation,
  startOrdinaryAccess,
} from '../../src/generated/sdk.gen';
import type {
  AccessInformation as Information,
  AccessOutcome,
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
}));
jest.mock('../../src/api/client', () => ({ getRestClient: jest.fn() }));
jest.mock('../../src/generated/sdk.gen', () => ({
  getAccessInformation: jest.fn(),
  startOrdinaryAccess: jest.fn(),
}));

function result<T>(data: T, status = 200) {
  return {
    data,
    request: new Request('https://echo.example.test/api/v1/access/session'),
    response: new Response(null, { status }),
  };
}
const information: Information = {
  minimumAge: 14,
  ageDeclarationRequired: true,
  parentalAuthorizationRequired: true,
  noticeVersion: 'echo-access-v1',
};
let queryClient: QueryClient;
beforeEach(() => {
  jest.resetAllMocks();
  queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false, gcTime: Infinity } },
  });
  jest
    .mocked(getRestClient)
    .mockReturnValue(createClient({ baseUrl: 'https://echo.example.test' }));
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

// The backend independent tests exercise actual Supervisor admission; here the real screen
// receives the corresponding REST outcomes, with only the external REST boundary simulated.
it.each([
  { id: 'TC_3.7', timeout: false, message: /autenticazione rifiutata/ },
  { id: 'TC_3.8', timeout: true, message: /puoi riprovare/ },
])(
  '$id: visible denied access and provider retry guidance',
  async ({ timeout, message }) => {
    if (timeout) {
      jest
        .mocked(startOrdinaryAccess)
        .mockRejectedValue(
          Object.assign(new Error('PROVIDER_UNAVAILABLE'), { status: 503 }),
        );
    } else {
      const refused: AccessOutcome = { status: 'REFUSED' };
      jest.mocked(startOrdinaryAccess).mockResolvedValue(result(refused));
    }
    const view = await render(<AccessInformation />, { wrapper: Providers });
    try {
      await fireEvent.press(screen.getByText('18 anni o più'));
      await fireEvent.press(
        screen.getByRole('checkbox', { name: /^Ho letto le informazioni/ }),
      );
      if (timeout)
        await fireEvent.changeText(
          screen.getByLabelText('Codice ente partner'),
          'ECHO-PARTNER',
        );
      const button = screen.getByRole('button', {
        name: 'Continua con SPID (simulazione)',
      });
      await waitFor(() => expect(button).not.toBeDisabled());
      await fireEvent.press(button);
      expect(await screen.findByText('Accesso non completato')).toBeVisible();
      expect(await screen.findByText(message)).toBeVisible();
      expect(startOrdinaryAccess).toHaveBeenCalledWith(
        expect.objectContaining({
          body: {
            declaredAgeCategory: 'ADULT',
            consentAccepted: true,
            consentVersion: information.noticeVersion,
            authenticationMethod: 'SPID',
            ...(timeout ? { entityCode: 'ECHO-PARTNER' } : {}),
          },
          throwOnError: true,
        }),
      );
      expect(router.replace).not.toHaveBeenCalled();
      await waitFor(() => expect(button).not.toBeDisabled());
    } finally {
      await view.unmount();
    }
  },
);
