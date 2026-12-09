import { Redirect, useLocalSearchParams } from 'expo-router';

export default function EscalationReport() {
  const { sessionId } = useLocalSearchParams<{ sessionId?: string }>();
  return (
    <Redirect
      href={
        sessionId
          ? { pathname: '/helper/session/', params: { sessionId } }
          : '/helper/'
      }
    />
  );
}
