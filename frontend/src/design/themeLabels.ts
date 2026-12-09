const themes = new Map([
  ['ANXIETY', 'Ansia'],
  ['LONELINESS', 'Solitudine'],
]);

export const serviceThemes = [...themes.keys()];

export function themeLabel(code: string) {
  return themes.get(code) ?? code;
}
