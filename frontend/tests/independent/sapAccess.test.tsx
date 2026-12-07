import {
  fireEvent,
  render,
  screen,
  waitFor,
} from '@testing-library/react-native';
import { router } from 'expo-router';
import type { PropsWithChildren } from 'react';
import { PaperProvider } from 'react-native-paper';
import { theme } from '../../src/design/theme';
import AccessScreen from '../../app/access';
import {
  admitGuest,
  getAccessInformation,
  requestParentalAuthorization,
  startOrdinaryAccess,
} from '../../src/generated/sdk.gen';
import {
  admissionIdempotencyKey,
  clearAdmissionIdempotencyKey,
} from '../../src/auth/sapInstallation';

jest.mock('expo-constants', () => ({
  __esModule: true,
  default: {
    expoConfig: {
      extra: {
        publicEnvironment: {
          apiUrl: 'https://echo.example.test',
        },
      },
    },
  },
}));

jest.mock('expo-router', () => ({
  Link: ({ children }: { children: React.ReactNode }) => children,
  router: { replace: jest.fn() },
}));

jest.mock('../../src/generated/sdk.gen', () => ({
  admitGuest: jest.fn(),
  getAccessInformation: jest.fn(),
  requestParentalAuthorization: jest.fn(),
  startOrdinaryAccess: jest.fn(),
}));

jest.mock('../../src/auth/sapInstallation', () => ({
  admissionIdempotencyKey: jest.fn(),
  clearAdmissionIdempotencyKey: jest.fn(),
}));

const CONSENT_VERSION = 'notice-v1';
const IDEMPOTENCY_KEY = '00000000-0000-4000-8000-000000000201';
const SESSION_ID = '00000000-0000-4000-8000-000000000202';

function apiResult<T>(data: T, status = 200) {
  return {
    data,
    request: new Request('https://echo.example.test/api/v1/access'),
    response: new Response(null, { status }),
  };
}

function admittedGuestResult() {
  return apiResult(
    {
      admissionId: '00000000-0000-4000-8000-000000000203',
      status: 'ADMITTED' as const,
      session: {
        sessionId: SESSION_ID,
        role: 'CALLER' as const,
        authenticated: true as const,
        mode: 'SAP_GUEST' as const,
        expiresAt: '2026-11-30T20:00:00Z',
        ageCategory: 'MINOR' as const,
      },
    },
    201,
  );
}

function Providers({ children }: PropsWithChildren) {
  return <PaperProvider theme={theme}>{children}</PaperProvider>;
}

async function selectSapPath() {
  await render(<AccessScreen />, { wrapper: Providers });
  await waitFor(() => expect(getAccessInformation).toHaveBeenCalledTimes(1));
  await fireEvent.press(screen.getByText('Da 14 a 17 anni'));
  await fireEvent.press(
    screen.getByRole('checkbox', { name: /^Ho letto le informazioni/ }),
  );
  await fireEvent.press(
    screen.getByRole('checkbox', { name: /^Coinvolgere un genitore/ }),
  );
  await waitFor(() =>
    expect(
      screen.getByRole('button', { name: 'Continua in modalità ospite' }),
    ).not.toBeDisabled(),
  );
}

beforeEach(() => {
  jest.resetAllMocks();
  jest.mocked(getAccessInformation).mockResolvedValueOnce(
    apiResult({
      minimumAge: 14,
      ageDeclarationRequired: true,
      parentalAuthorizationRequired: true,
      noticeVersion: CONSENT_VERSION,
    }),
  );
  jest.mocked(admissionIdempotencyKey).mockResolvedValue(IDEMPOTENCY_KEY);
  jest.mocked(admitGuest).mockResolvedValue(admittedGuestResult());
  jest.mocked(clearAdmissionIdempotencyKey).mockResolvedValue(undefined);
});

test('RF_GA_2: eligible minor selects guest access without parental or identity-provider authentication', async () => {
  await selectSapPath();
  await fireEvent.press(
    screen.getByRole('button', { name: 'Continua in modalità ospite' }),
  );

  await waitFor(() => expect(router.replace).toHaveBeenCalled());
  expect(admitGuest).toHaveBeenCalledTimes(1);
  expect(admitGuest).toHaveBeenCalledWith(
    expect.objectContaining({
      body: {
        declaredAgeCategory: 'AGE_14_TO_17',
        parentInvolvementProblematic: true,
        consentAccepted: true,
        consentVersion: CONSENT_VERSION,
      },
      headers: { 'Idempotency-Key': IDEMPOTENCY_KEY },
      throwOnError: true,
    }),
  );
  expect(startOrdinaryAccess).not.toHaveBeenCalled();
  expect(requestParentalAuthorization).not.toHaveBeenCalled();
  expect(clearAdmissionIdempotencyKey).toHaveBeenCalledTimes(1);
  expect(router.replace).toHaveBeenCalledWith(
    expect.stringMatching(/^\/guest(?:\/|$)/),
  );
});

test('TC_2.5: inhibited SAP installation is reported as an access failure', async () => {
  jest.mocked(admitGuest).mockRejectedValueOnce({
    error: { code: 'SAP_ACCESS_DENIED' },
  });
  await selectSapPath();
  await fireEvent.press(
    screen.getByRole('button', { name: 'Continua in modalità ospite' }),
  );

  expect(
    await screen.findByText(
      /non è stato possibile autorizzare.*percorso ospite/i,
    ),
  ).toBeTruthy();
  expect(router.replace).not.toHaveBeenCalled();
});

test('TC_2.6: exhausted SAP quota informs the Caller that access cannot continue', async () => {
  jest.mocked(admitGuest).mockRejectedValueOnce({
    error: { code: 'SAP_QUOTA_EXCEEDED' },
  });
  await selectSapPath();
  await fireEvent.press(
    screen.getByRole('button', { name: 'Continua in modalità ospite' }),
  );

  expect(
    await screen.findByText(/limite di utilizzo.*raggiunto/i),
  ).toBeTruthy();
  expect(router.replace).not.toHaveBeenCalled();
});

export {};
