import { useLocalSearchParams } from 'expo-router';
import { SessionMetadataView } from '../../../components/listening/SessionMetadataView';

export default function CallerSession() {
  const { sessionId } = useLocalSearchParams<{ sessionId?: string }>();
  return <SessionMetadataView sessionId={sessionId} role="caller" />;
}
