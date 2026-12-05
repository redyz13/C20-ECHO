import { AUDIO_ONLY } from '../../src/rtc/transport';
import { webRtc } from '../../src/rtc/webrtc.web';

test('declares audio-only media constraints', () => {
  expect(AUDIO_ONLY).toEqual({ audio: true, video: false });
});

test('requires a secure browsing context before accessing WebRTC or media', async () => {
  const original = Object.getOwnPropertyDescriptor(
    globalThis,
    'isSecureContext',
  );
  Object.defineProperty(globalThis, 'isSecureContext', {
    value: false,
    configurable: true,
  });
  try {
    expect(() => webRtc.createPeerConnection({ iceServers: [] })).toThrow(
      'secure context',
    );
    await expect(webRtc.requestAudio()).rejects.toThrow('secure context');
  } finally {
    if (original) {
      Object.defineProperty(globalThis, 'isSecureContext', original);
    } else {
      Reflect.deleteProperty(globalThis, 'isSecureContext');
    }
  }
});
