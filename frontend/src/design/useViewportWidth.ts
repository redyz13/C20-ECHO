import { useSyncExternalStore } from 'react';
import { useWindowDimensions } from 'react-native';

const subscribe = () => () => undefined;
const getServerWidth = () => 0;

export function useViewportWidth() {
  const { width } = useWindowDimensions();
  // Expo's static render has no viewport. The first web render matches it,
  // then the current dimensions drive the same layout as on native.
  return useSyncExternalStore(subscribe, () => width, getServerWidth);
}
