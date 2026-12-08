import { useLocalSearchParams } from 'expo-router';
import { SessionLayout } from '../../../components/layouts/SessionLayout';
import { SessionMetadataView } from '../../../components/listening/SessionMetadataView';

export default function GuestSession() {
  const { sessionId } = useLocalSearchParams<{ sessionId?: string }>();
  return (
    <SessionLayout>
      <SessionMetadataView sessionId={sessionId} role="guest" />
    </SessionLayout>
  );
}
