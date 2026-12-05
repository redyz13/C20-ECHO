import { AUDIO_ONLY, type SessionTransport } from './transport';

export const webRtc: SessionTransport<RTCPeerConnection, MediaStream> = {
  createPeerConnection(config) {
    if (!globalThis.isSecureContext || !globalThis.RTCPeerConnection) {
      throw new Error(
        'WebRTC requires a supported browser and a secure context.',
      );
    }
    return new RTCPeerConnection(config);
  },
  async requestAudio() {
    if (
      !globalThis.isSecureContext ||
      !globalThis.navigator?.mediaDevices?.getUserMedia
    ) {
      throw new Error(
        'Microphone access requires a supported browser and a secure context.',
      );
    }
    return navigator.mediaDevices.getUserMedia(AUDIO_ONLY);
  },
};
