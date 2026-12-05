import {
  MediaStream,
  mediaDevices,
  RTCPeerConnection,
} from 'react-native-webrtc';
import { AUDIO_ONLY, type SessionTransport } from './transport';

export const webRtc: SessionTransport<RTCPeerConnection, MediaStream> = {
  createPeerConnection(config) {
    return new RTCPeerConnection(config);
  },
  requestAudio() {
    return mediaDevices.getUserMedia(AUDIO_ONLY);
  },
};
