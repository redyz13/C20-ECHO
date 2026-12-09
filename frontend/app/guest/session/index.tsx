import { useLocalSearchParams } from 'expo-router';
import { SessionMetadataView } from '../../../components/listening/SessionMetadataView';

export default function GuestSession() {
  const { sessionId } = useLocalSearchParams<{ sessionId?: string }>();
  return <SessionMetadataView sessionId={sessionId} role="guest" />;
}
