import type { ConfigContext, ExpoConfig } from 'expo/config';

type PublicInput = Readonly<Record<string, string | undefined>>;

export type PublicEnvironment = {
  apiUrl?: string;
  wsUrl?: string;
  basePath: string;
};

function endpoint(
  input: string,
  secureProtocol: string,
  localProtocol: string,
  allowInsecureLocal: boolean,
): string {
  const url = new URL(input);
  if (url.username || url.password || url.search || url.hash) {
    throw new Error(
      'Public endpoint URLs must omit credentials, query, and fragments.',
    );
  }
  const loopback = ['localhost', '127.0.0.1', '[::1]'].includes(url.hostname);
  if (
    url.protocol !== secureProtocol &&
    (url.protocol !== localProtocol || (!loopback && !allowInsecureLocal))
  ) {
    throw new Error(
      'Public endpoints require HTTPS/WSS outside authorized local development.',
    );
  }
  return url.href.replace(/\/$/, '');
}

export function readPublicEnvironment(env: PublicInput): PublicEnvironment {
  const basePath = env.EXPO_PUBLIC_BASE_PATH ?? '';
  if (basePath && !/^\/[A-Za-z0-9][A-Za-z0-9_.-]*$/.test(basePath)) {
    throw new Error(
      'The deployment base path must be empty or a single project path.',
    );
  }
  const api = env.EXPO_PUBLIC_API_URL;
  const websocket = env.EXPO_PUBLIC_WS_URL;
  if (Boolean(api) !== Boolean(websocket)) {
    throw new Error(
      'Configure both the API and signaling endpoints or leave both empty.',
    );
  }
  const pagesLoopback =
    Boolean(basePath) && env.EXPO_PUBLIC_PAGES_LOOPBACK === '1';
  if (pagesLoopback && (!api || !websocket)) {
    throw new Error('Pages loopback mode requires both local endpoints.');
  }
  if (!api || !websocket) return { basePath };

  const local = !basePath && env.EXPO_PUBLIC_LOCAL_HTTP === '1';
  const apiUrl = endpoint(api, 'https:', 'http:', local);
  const wsUrl = endpoint(websocket, 'wss:', 'ws:', local);
  if (pagesLoopback) {
    const rest = new URL(apiUrl);
    const signaling = new URL(wsUrl);
    if (
      rest.protocol !== 'http:' ||
      signaling.protocol !== 'ws:' ||
      rest.hostname !== 'localhost' ||
      signaling.hostname !== 'localhost' ||
      !rest.port ||
      rest.port !== signaling.port ||
      rest.pathname !== '/' ||
      signaling.pathname !== '/ws/signaling'
    ) {
      throw new Error(
        'Pages loopback mode requires matching explicit localhost HTTP/WS endpoints.',
      );
    }
  } else if (
    basePath &&
    (!apiUrl.startsWith('https:') || !wsUrl.startsWith('wss:'))
  ) {
    throw new Error('Project sites require HTTPS and WSS endpoints.');
  }
  if (apiUrl.startsWith('https:') !== wsUrl.startsWith('wss:')) {
    throw new Error(
      'API and signaling endpoints must use a consistent security scheme.',
    );
  }

  return { apiUrl, wsUrl, basePath };
}

export default ({ config }: ConfigContext): ExpoConfig => {
  const environment = readPublicEnvironment(process.env);
  return {
    ...config,
    name: 'E.C.H.O.',
    slug: 'c20-echo',
    version: '0.1.0',
    scheme: 'c20echo',
    userInterfaceStyle: 'light',
    icon: './assets/icon.png',
    ios: {
      bundleIdentifier: 'it.c20.echo',
      supportsTablet: true,
    },
    android: {
      package: 'it.c20.echo',
      blockedPermissions: [
        'android.permission.CAMERA',
        'android.permission.SYSTEM_ALERT_WINDOW',
      ],
      adaptiveIcon: {
        foregroundImage: './assets/adaptive-icon.png',
        backgroundColor: '#FFFFFF',
      },
    },
    web: {
      bundler: 'metro',
      output: 'static',
      favicon: './public/favicon-32x32.png',
    },
    plugins: [
      'expo-router',
      'expo-secure-store',
      'expo-dev-client',
      // SDK 56's default Hermes V1 has a documented Reanimated memory regression.
      [
        'expo-build-properties',
        {
          useHermesV1: false,
          buildReactNativeFromSource: true,
        },
      ],
      './plugins/withAudioOnly.cjs',
      [
        '@config-plugins/react-native-webrtc',
        {
          microphonePermission:
            'Consenti a E.C.H.O. di usare il microfono per le chiamate audio.',
        },
      ],
    ],
    experiments: environment.basePath ? { baseUrl: environment.basePath } : {},
    extra: { publicEnvironment: environment },
  };
};
