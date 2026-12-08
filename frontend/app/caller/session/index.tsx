import { useLocalSearchParams } from 'expo-router';
import { SessionLayout } from '../../../components/layouts/SessionLayout';
import { SessionMetadataView } from '../../../components/listening/SessionMetadataView';

export default function CallerSession() {
  const { sessionId } = useLocalSearchParams<{ sessionId?: string }>();
  return (
    <SessionLayout>
      <SessionMetadataView sessionId={sessionId} role="caller" />
    </SessionLayout>
  );
}
