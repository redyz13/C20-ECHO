import { readPublicEnvironment } from '../../app.config';

describe('public application configuration', () => {
  test('supports a static bootstrap without a configured backend', () => {
    expect(
      readPublicEnvironment({ EXPO_PUBLIC_BASE_PATH: '/C20-ECHO' }),
    ).toEqual({
      basePath: '/C20-ECHO',
    });
  });

  test('uses the explicit secure API and signaling endpoints', () => {
    expect(
      readPublicEnvironment({
        EXPO_PUBLIC_BASE_PATH: '/C20-ECHO',
        EXPO_PUBLIC_API_URL: 'https://echo.example.test/echo/',
        EXPO_PUBLIC_WS_URL: 'wss://echo.example.test/echo/ws/signaling',
      }),
    ).toEqual({
      apiUrl: 'https://echo.example.test/echo',
      wsUrl: 'wss://echo.example.test/echo/ws/signaling',
      basePath: '/C20-ECHO',
    });
  });

  test('rejects credentials and partially configured endpoints', () => {
    expect(() =>
      readPublicEnvironment({
        EXPO_PUBLIC_API_URL: 'https://echo.example.test',
      }),
    ).toThrow('Configure both');
    expect(() =>
      readPublicEnvironment({
        EXPO_PUBLIC_API_URL: 'https://fixture:placeholder@echo.example.test',
        EXPO_PUBLIC_WS_URL: 'wss://echo.example.test/ws/signaling',
      }),
    ).toThrow('must omit credentials');
  });

  test('does not allow HTTP or WS on GitHub Pages', () => {
    expect(() =>
      readPublicEnvironment({
        EXPO_PUBLIC_BASE_PATH: '/C20-ECHO',
        EXPO_PUBLIC_API_URL: 'http://127.0.0.1:8080',
        EXPO_PUBLIC_WS_URL: 'ws://127.0.0.1:8080/ws/signaling',
        EXPO_PUBLIC_LOCAL_HTTP: '1',
      }),
    ).toThrow('require HTTPS and WSS');
  });

  test('supports an expressly configured local emulator endpoint', () => {
    expect(
      readPublicEnvironment({
        EXPO_PUBLIC_API_URL: 'http://10.0.2.2:8080',
        EXPO_PUBLIC_WS_URL: 'ws://10.0.2.2:8080/ws/signaling',
        EXPO_PUBLIC_LOCAL_HTTP: '1',
      }),
    ).toMatchObject({ apiUrl: 'http://10.0.2.2:8080' });
  });
});
