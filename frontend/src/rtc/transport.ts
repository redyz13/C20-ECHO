export type IceConfiguration = {
  iceServers: {
    urls: string | string[];
    username?: string;
    credential?: string;
  }[];
  iceTransportPolicy?: 'all' | 'relay';
};

export interface SessionTransport<Connection, Stream> {
  createPeerConnection(config: IceConfiguration): Connection;
  requestAudio(): Promise<Stream>;
}

export const AUDIO_ONLY = { audio: true, video: false } as const;
