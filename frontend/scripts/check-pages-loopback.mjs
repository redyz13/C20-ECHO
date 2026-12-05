import assert from 'node:assert/strict';
import { readPublicEnvironment } from '../app.config.ts';

const pages = {
  EXPO_PUBLIC_BASE_PATH: '/C20-ECHO',
  EXPO_PUBLIC_API_URL: 'http://localhost:8080',
  EXPO_PUBLIC_WS_URL: 'ws://localhost:8080/ws/signaling',
};
const enabled = { ...pages, EXPO_PUBLIC_PAGES_LOOPBACK: '1' };
assert.throws(() => readPublicEnvironment(pages), /require HTTPS and WSS/);
assert.deepEqual(readPublicEnvironment(enabled), {
  basePath: '/C20-ECHO',
  apiUrl: 'http://localhost:8080',
  wsUrl: 'ws://localhost:8080/ws/signaling',
});
for (const overrides of [
  { EXPO_PUBLIC_API_URL: 'http://192.168.1.1:8080' },
  { EXPO_PUBLIC_API_URL: 'http://localhost.example.com:8080' },
  { EXPO_PUBLIC_WS_URL: 'ws://localhost:8081/ws/signaling' },
  { EXPO_PUBLIC_WS_URL: 'ws://localhost:8080/other' },
  { EXPO_PUBLIC_API_URL: 'http://localhost:8080/other' },
  { EXPO_PUBLIC_API_URL: '' },
]) {
  assert.throws(() => readPublicEnvironment({ ...enabled, ...overrides }));
}
assert.deepEqual(
  readPublicEnvironment({ ...pages, EXPO_PUBLIC_BASE_PATH: '' }),
  {
    basePath: '',
    apiUrl: pages.EXPO_PUBLIC_API_URL,
    wsUrl: pages.EXPO_PUBLIC_WS_URL,
  },
);
assert.deepEqual(
  readPublicEnvironment({
    EXPO_PUBLIC_BASE_PATH: '/C20-ECHO',
    EXPO_PUBLIC_API_URL: 'https://api.example.test',
    EXPO_PUBLIC_WS_URL: 'wss://api.example.test/ws/signaling',
  }),
  {
    basePath: '/C20-ECHO',
    apiUrl: 'https://api.example.test',
    wsUrl: 'wss://api.example.test/ws/signaling',
  },
);
console.log(
  'Pages loopback and existing local/HTTPS configuration checks passed.',
);
