import { render, screen } from '@testing-library/react-native';
import { PaperProvider } from 'react-native-paper';
import { SafeAreaProvider } from 'react-native-safe-area-context';
import Home from '../../app/index';
import { theme } from '../../src/design/theme';

test('displays E.C.H.O. as an accessible heading', async () => {
  await render(
    <SafeAreaProvider
      initialMetrics={{
        frame: { x: 0, y: 0, height: 800, width: 400 },
        insets: { top: 0, left: 0, right: 0, bottom: 0 },
      }}
    >
      <PaperProvider theme={theme}>
        <Home />
      </PaperProvider>
    </SafeAreaProvider>,
  );
  expect(screen.getByRole('header', { name: 'E.C.H.O.' })).toBeVisible();
});
