import {
  Roboto_400Regular,
  Roboto_500Medium,
  Roboto_600SemiBold,
  useFonts,
} from '@expo-google-fonts/roboto';
import { MaterialDesignIcons } from '@react-native-vector-icons/material-design-icons/static';
import materialIconFont from '@react-native-vector-icons/material-design-icons/fonts/MaterialDesignIcons.ttf';
import materialGlyphs from '@react-native-vector-icons/material-design-icons/glyphmaps/MaterialDesignIcons.json';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { type ComponentProps, type PropsWithChildren, useState } from 'react';
import { MD3LightTheme, PaperProvider } from 'react-native-paper';
import { theme } from './theme';

type MaterialIconName = ComponentProps<typeof MaterialDesignIcons>['name'];

function isMaterialIconName(name: unknown): name is MaterialIconName {
  return typeof name === 'string' && Object.hasOwn(materialGlyphs, name);
}

const iconSettings: NonNullable<
  ComponentProps<typeof PaperProvider>['settings']
> = {
  icon: ({ name, size, color, direction }) => (
    <MaterialDesignIcons
      name={isMaterialIconName(name) ? name : 'help-circle'}
      size={size}
      color={color}
      style={{ transform: [{ scaleX: direction === 'rtl' ? -1 : 1 }] }}
      accessible={false}
      aria-hidden
    />
  ),
};

const systemFontTheme = { ...theme, fonts: MD3LightTheme.fonts };

export function EchoProviders({ children }: PropsWithChildren) {
  const [queryClient] = useState(() => new QueryClient());
  const [fontsLoaded] = useFonts({
    Roboto_400: Roboto_400Regular,
    Roboto_500: Roboto_500Medium,
    Roboto_600: Roboto_600SemiBold,
    MaterialDesignIcons: materialIconFont,
  });

  return (
    <QueryClientProvider client={queryClient}>
      <PaperProvider
        theme={fontsLoaded ? theme : systemFontTheme}
        settings={iconSettings}
      >
        {children}
      </PaperProvider>
    </QueryClientProvider>
  );
}
