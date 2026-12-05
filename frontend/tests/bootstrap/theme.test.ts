import { colors, foundations, theme } from '../../src/design/theme';

function luminance(color: string) {
  const channels = [1, 3, 5].map((index) => {
    const value = Number.parseInt(color.slice(index, index + 2), 16) / 255;
    return value <= 0.04045 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4;
  });
  return (
    (channels[0] ?? 0) * 0.2126 +
    (channels[1] ?? 0) * 0.7152 +
    (channels[2] ?? 0) * 0.0722
  );
}

function contrast(foreground: string, background: string) {
  const fg = luminance(foreground);
  const bg = luminance(background);
  return (Math.max(fg, bg) + 0.05) / (Math.min(fg, bg) + 0.05);
}

describe('shared light design system', () => {
  test.each([
    colors.text,
    colors.mutedText,
    colors.primary,
    colors.success,
    colors.warning,
    colors.danger,
  ])(
    'pairs %s with the approved reading surfaces at 4.5:1 or better',
    (foreground) => {
      expect(contrast(foreground, colors.background)).toBeGreaterThanOrEqual(
        4.5,
      );
      expect(contrast(foreground, colors.surface)).toBeGreaterThanOrEqual(4.5);
    },
  );

  test.each([colors.primary, colors.secondary, colors.accent])(
    'pairs the filled action %s with white text at 4.5:1 or better',
    (fill) =>
      expect(contrast(colors.surface, fill)).toBeGreaterThanOrEqual(4.5),
  );

  test('reserves the stronger outline for control boundaries', () => {
    expect(
      contrast(colors.controlBorder, colors.surface),
    ).toBeGreaterThanOrEqual(3);
    expect(
      contrast(colors.controlBorder, colors.background),
    ).toBeGreaterThanOrEqual(3);
    expect(theme.colors.outline).toBe(colors.controlBorder);
    expect(theme.colors.outlineVariant).toBe(colors.border);
    expect(foundations.minimumTarget).toBe(48);
  });
});
