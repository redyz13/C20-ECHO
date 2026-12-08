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

export function openSignaling(url: string, _credential?: string): WebSocket {
  return new WebSocket(url);
}

export function attachRemoteAudio(stream: MediaStream) {
  const audio = new Audio();
  audio.srcObject = stream;
  return {
    play: () => audio.play(),
    dispose() {
      audio.pause();
      audio.srcObject = null;
    },
  };
}
