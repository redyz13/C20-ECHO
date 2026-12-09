import { Redirect, useLocalSearchParams } from 'expo-router';

export default function Feedback() {
  const { sessionId } = useLocalSearchParams<{ sessionId?: string }>();
  return (
    <Redirect
      href={
        sessionId
          ? { pathname: '/caller/session/', params: { sessionId } }
          : '/caller/'
      }
    />
  );
}
