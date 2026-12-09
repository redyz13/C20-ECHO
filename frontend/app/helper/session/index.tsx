import { useLocalSearchParams } from 'expo-router';
import { SessionMetadataView } from '../../../components/listening/SessionMetadataView';

export default function HelperSession() {
  const { sessionId } = useLocalSearchParams<{ sessionId?: string }>();
  return <SessionMetadataView sessionId={sessionId} role="helper" />;
}
