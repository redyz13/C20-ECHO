import {
  mediaDevices,
  RTCPeerConnection as NativePeerConnection,
} from 'react-native-webrtc';
import { AUDIO_ONLY, type SessionTransport } from './transport';

export const webRtc: SessionTransport<RTCPeerConnection, MediaStream> = {
  createPeerConnection(config) {
    return new NativePeerConnection(config) as unknown as RTCPeerConnection;
  },
  async requestAudio() {
    return (await mediaDevices.getUserMedia(
      AUDIO_ONLY,
    )) as unknown as MediaStream;
  },
};

export function openSignaling(url: string, credential?: string): WebSocket {
  const NativeSocket = WebSocket as unknown as new (
    url: string,
    protocols?: string[],
    options?: { headers: Record<string, string> },
  ) => WebSocket;
  return new NativeSocket(url, undefined, {
    headers: credential ? { Authorization: 'Bearer ' + credential } : {},
  });
}

export function attachRemoteAudio(_stream: MediaStream) {
  // Native libwebrtc plays received audio through the active audio route.
  return { play: async () => {}, dispose: () => {} };
}
