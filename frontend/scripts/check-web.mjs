import { readFile, stat } from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const output = fileURLToPath(new URL('../dist/', import.meta.url));
const basePath = process.env.EXPO_PUBLIC_BASE_PATH ?? '';
const home = await readFile(path.join(output, 'index.html'), 'utf8');
const manifestName = 'site.webmanifest';
const assets = ['favicon.ico', 'apple-touch-icon.png', manifestName];

if (
  !/<html\b[^>]*\blang="it"/i.test(home) ||
  !/<title\b[^>]*>E\.C\.H\.O\.<\/title>/.test(home)
) {
  throw new Error(
    'The static home page is missing its document title or language.',
  );
}

for (const name of assets) {
  if (!home.includes(`href="${basePath}/${name}"`)) {
    throw new Error(`The static home has an incorrect URL for ${name}.`);
  }
}

const scripts = Array.from(
  home.matchAll(/<script\b[^>]*\bsrc="([^"]+)"/g),
  (match) => match[1],
);
if (
  !scripts.length ||
  scripts.some((source) => !source.startsWith(`${basePath}/_expo/`))
) {
  throw new Error(
    'The static home page does not load its entry bundle at the configured base path.',
  );
}
assets.push(...scripts.map((source) => source.slice(basePath.length + 1)));

const manifest = JSON.parse(
  await readFile(path.join(output, manifestName), 'utf8'),
);
if (manifest.name !== 'E.C.H.O.' || manifest.short_name !== 'E.C.H.O.') {
  throw new Error('The web manifest must display the name E.C.H.O.');
}
if (
  manifest.scope !== './' ||
  manifest.start_url !== './' ||
  !manifest.icons?.length
) {
  throw new Error(
    'The web manifest does not resolve relative to the project path.',
  );
}
for (const icon of manifest.icons) {
  if (!/^[\w.-]+\.png$/.test(icon.src))
    throw new Error('Invalid manifest icon path.');
  assets.push(icon.src);
}

for (const name of assets) {
  const file = await stat(path.join(output, name));
  if (!file.isFile() || file.size === 0)
    throw new Error(`Static export did not include ${name}.`);
}

console.log(
  `Verified static home, manifest and entry bundles at ${basePath || '/'}.`,
);
