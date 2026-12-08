import { getRestClient, getSignalingEndpoint } from '../api/client';
import { readSessionCredential } from '../auth/session';
import { issueTurnCredentials } from '../generated/sdk.gen';
import { attachRemoteAudio, openSignaling, webRtc } from './webrtc';

const MAX_TEXT = 2000;
const HEARTBEAT_MS = 2500;

export type ChatMessage = { id: string; text: string; own: boolean };
export type PeerStatus =
  'waiting' | 'negotiating' | 'connected' | 'reconnecting' | 'ended';

type Description = { type: 'offer' | 'answer'; sdp: string };
type Candidate = {
  type: 'ice';
  candidate: string;
  sdpMid: string | null;
  sdpMLineIndex: number | null;
};
type SignalingMessage =
  | Description
  | Candidate
  | { type: 'ready' | 'waiting' | 'peer-disconnected' | 'ended' | 'pong' };

export class ListeningPeer {
  private socket?: WebSocket;
  private peer?: RTCPeerConnection;
  private channel?: RTCDataChannel;
  private remote?: ReturnType<typeof attachRemoteAudio>;
  private audio?: MediaStream;
  private retry?: ReturnType<typeof setTimeout>;
  private ICERecovery?: ReturnType<typeof setTimeout>;
  private heartbeat?: ReturnType<typeof setInterval>;
  private disposed = false;
  private candidates: RTCIceCandidateInit[] = [];
  private messages = new Map<string, ChatMessage>();
  private sequence = 0;
  private lastPong = 0;

  constructor(
    private readonly sessionId: string,
    private readonly channelType: 'CHAT' | 'AUDIO',
    private readonly caller: boolean,
    private readonly updateStatus: (status: PeerStatus) => void,
    private readonly updateMessages: (messages: ChatMessage[]) => void,
    private readonly audioBlocked: (blocked: boolean) => void,
  ) {}

  async start() {
    if (this.channelType === 'AUDIO' && !this.audio) {
      const audio = await webRtc.requestAudio();
      if (this.disposed) {
        audio.getTracks().forEach((track) => track.stop());
        return;
      }
      this.audio = audio;
    }
    await this.connect();
  }

  send(text: string): boolean {
    const value = text.trim();
    if (
      !value ||
      value.length > MAX_TEXT ||
      this.channel?.readyState !== 'open'
    )
      return false;
    const id = (this.caller ? 'C:' : 'H:') + ++this.sequence;
    try {
      this.channel.send(JSON.stringify({ id, text: value }));
      this.messages.set(id, { id, text: value, own: true });
      this.publishMessages();
      return true;
    } catch {
      return false;
    }
  }

  async playAudio() {
    await this.remote?.play();
    this.audioBlocked(false);
  }

  dispose() {
    this.disposed = true;
    clearTimeout(this.retry);
    this.clearSocket();
    this.clearPeer();
    this.audio?.getTracks().forEach((track) => track.stop());
    this.audio = undefined;
    this.messages.clear();
    this.publishMessages();
  }

  private async connect() {
    const endpoint = getSignalingEndpoint();
    if (!endpoint) throw new Error('Signaling unavailable');
    const credential = await readSessionCredential();
    if (this.disposed) return;
    this.clearSocket();
    const url = new URL(endpoint);
    url.searchParams.set('sessionId', this.sessionId);
    const socket = openSignaling(url.toString(), credential);
    this.socket = socket;
    let queue = Promise.resolve();
    socket.onopen = () => {
      this.lastPong = Date.now();
      this.heartbeat = setInterval(() => {
        if (Date.now() - this.lastPong > 4 * HEARTBEAT_MS) {
          this.reconnect();
          return;
        }
        this.signal({ type: 'ping' });
      }, HEARTBEAT_MS);
    };
    socket.onmessage = ({ data }) => {
      if (typeof data !== 'string') return;
      queue = queue
        .then(async () => {
          if (this.socket === socket) {
            await this.receive(JSON.parse(data) as SignalingMessage, socket);
          }
        })
        .catch(() => {
          if (this.socket === socket) this.reconnect();
        });
    };
    socket.onclose = ({ code }) => {
      if (this.socket !== socket || this.disposed) return;
      if (code === 1000 || code === 1008) {
        this.dispose();
        this.updateStatus('ended');
      } else {
        this.reconnect();
      }
    };
  }

  private async receive(message: SignalingMessage, socket: WebSocket) {
    switch (message.type) {
      case 'pong':
        this.lastPong = Date.now();
        return;
      case 'waiting':
        this.updateStatus('waiting');
        return;
      case 'peer-disconnected':
        this.updateStatus('reconnecting');
        return;
      case 'ended':
        this.dispose();
        this.updateStatus('ended');
        return;
      case 'ready':
        await this.negotiate(socket);
        return;
      case 'ice': {
        const { candidate, sdpMid, sdpMLineIndex } = message;
        const ice = { candidate, sdpMid, sdpMLineIndex };
        if (this.peer?.remoteDescription) {
          await this.peer.addIceCandidate(ice);
        } else {
          this.candidates.push(ice);
        }
        return;
      }
      case 'offer':
      case 'answer': {
        const peer = this.peer;
        if (!peer) return;
        await peer.setRemoteDescription(message);
        for (const candidate of this.candidates.splice(0)) {
          await peer.addIceCandidate(candidate);
        }
        if (message.type === 'offer') {
          const answer = await peer.createAnswer();
          await peer.setLocalDescription(answer);
          if (this.peer === peer) this.signal(answer);
        }
      }
    }
  }

  private async negotiate(socket: WebSocket) {
    this.clearPeer();
    this.updateStatus('negotiating');
    const client = getRestClient(await readSessionCredential());
    if (!client) throw new Error('TURN unavailable');
    const { data } = await issueTurnCredentials({
      client,
      path: { sessionId: this.sessionId },
      throwOnError: true,
    });
    if (this.disposed || this.socket !== socket) return;
    const peer = webRtc.createPeerConnection({
      iceServers: data.iceServers,
      iceTransportPolicy: 'relay',
    });
    this.peer = peer;
    const pendingIce: Candidate[] = [];
    let descriptionSent = false;
    const sendDescription = (description: RTCSessionDescriptionInit) => {
      this.signal(description);
      descriptionSent = true;
      for (const frame of pendingIce.splice(0)) this.signal(frame);
    };
    peer.addEventListener('icecandidate', ({ candidate }) => {
      if (!candidate?.candidate.includes(' typ relay') || this.peer !== peer)
        return;
      const frame: Candidate = {
        type: 'ice',
        candidate: candidate.candidate,
        sdpMid: candidate.sdpMid,
        sdpMLineIndex: candidate.sdpMLineIndex,
      };
      if (descriptionSent || !this.caller) this.signal(frame);
      else pendingIce.push(frame);
    });
    peer.addEventListener('connectionstatechange', () => {
      if (this.peer !== peer) return;
      if (peer.connectionState === 'connected') {
        clearTimeout(this.ICERecovery);
        this.signal({ type: 'connected' });
        if (
          this.channelType === 'AUDIO' ||
          this.channel?.readyState === 'open'
        ) {
          this.updateStatus('connected');
        }
      } else if (['disconnected', 'failed'].includes(peer.connectionState)) {
        this.updateStatus('reconnecting');
        this.signal({ type: 'disconnected' });
        clearTimeout(this.ICERecovery);
        this.ICERecovery = setTimeout(() => this.reconnect(), 1500);
      }
    });
    if (this.audio) {
      for (const track of this.audio.getAudioTracks())
        peer.addTrack(track, this.audio);
      peer.addEventListener('track', ({ streams }) => {
        const stream = streams[0];
        if (!stream || this.peer !== peer) return;
        this.remote?.dispose();
        this.remote = attachRemoteAudio(stream);
        void this.playAudio().catch(() => this.audioBlocked(true));
      });
    }
    if (this.channelType === 'CHAT') {
      if (this.caller) this.useChannel(peer.createDataChannel('echo-chat'));
      else
        peer.addEventListener('datachannel', ({ channel }) =>
          this.useChannel(channel),
        );
    }
    if (this.caller) {
      const offer = await peer.createOffer();
      await peer.setLocalDescription(offer);
      if (this.peer === peer) sendDescription(offer);
    }
  }

  private useChannel(channel: RTCDataChannel) {
    this.channel = channel;
    channel.addEventListener('open', () => {
      if (this.channel !== channel) return;
      if (this.peer?.connectionState === 'connected')
        this.updateStatus('connected');
      for (const { id, text, own } of this.messages.values()) {
        if (own && channel.readyState === 'open')
          channel.send(JSON.stringify({ id, text }));
      }
    });
    channel.addEventListener('message', ({ data }) => {
      if (typeof data !== 'string' || data.length > MAX_TEXT * 6 + 100) return;
      try {
        const message = JSON.parse(data) as Partial<ChatMessage>;
        const pattern = this.caller ? /^H:[1-9][0-9]*$/ : /^C:[1-9][0-9]*$/;
        if (
          typeof message.id !== 'string' ||
          !pattern.test(message.id) ||
          typeof message.text !== 'string' ||
          message.text.length > MAX_TEXT ||
          this.messages.has(message.id)
        )
          return;
        this.messages.set(message.id, {
          id: message.id,
          text: message.text,
          own: false,
        });
        this.publishMessages();
      } catch {
        // Bad peer frames are discarded.
      }
    });
  }

  private publishMessages() {
    this.updateMessages([...this.messages.values()]);
  }

  private signal(frame: object) {
    if (this.socket?.readyState === WebSocket.OPEN) {
      this.socket.send(JSON.stringify(frame));
    }
  }

  private reconnect() {
    if (this.disposed) return;
    this.clearSocket();
    this.clearPeer();
    clearTimeout(this.retry);
    this.updateStatus('reconnecting');
    this.retry = setTimeout(() => {
      void this.connect().catch(() => this.reconnect());
    }, 750);
  }

  private clearSocket() {
    const socket = this.socket;
    this.socket = undefined;
    clearInterval(this.heartbeat);
    socket?.close();
  }

  private clearPeer() {
    clearTimeout(this.ICERecovery);
    const peer = this.peer;
    this.peer = undefined;
    this.channel?.close();
    this.channel = undefined;
    this.remote?.dispose();
    this.remote = undefined;
    peer?.close();
    this.candidates = [];
  }
}
