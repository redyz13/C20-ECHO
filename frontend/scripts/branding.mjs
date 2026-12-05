import { Buffer } from 'node:buffer';
import { mkdir, readFile, writeFile } from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import sharp from 'sharp';

const root = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const canonical = path.join(root, '../docs/ground-truth/engineering/assets');
const check = process.argv.includes('--check');

async function materialize(relativePath, bytes, comparePixels = false) {
  const file = path.join(root, relativePath);
  if (!check) {
    await mkdir(path.dirname(file), { recursive: true });
    await writeFile(file, bytes);
    return;
  }
  const actual = await readFile(file);
  if (comparePixels) {
    const [expectedImage, actualImage] = await Promise.all(
      [bytes, actual].map((image) =>
        sharp(image).ensureAlpha().raw().toBuffer({ resolveWithObject: true }),
      ),
    );
    if (
      actualImage.info.width === 1024 &&
      actualImage.info.height === 1024 &&
      actualImage.data.equals(expectedImage.data)
    ) {
      return;
    }
  } else if (actual.equals(bytes)) {
    return;
  }
  throw new Error(
    `${relativePath} differs from the canonical branding. Run npm run generate:branding.`,
  );
}

for (const name of [
  'favicon.ico',
  'favicon-16x16.png',
  'favicon-32x32.png',
  'apple-touch-icon.png',
  'android-chrome-192x192.png',
  'android-chrome-512x512.png',
]) {
  await materialize(
    `public/${name}`,
    await readFile(path.join(canonical, name)),
  );
}

await materialize(
  'assets/logo_echo.png',
  await readFile(path.join(canonical, 'logo_echo.png')),
);

const manifest = JSON.parse(
  await readFile(path.join(canonical, 'site.webmanifest'), 'utf8'),
);
manifest.name = 'E.C.H.O.';
manifest.short_name = 'E.C.H.O.';
manifest.start_url = './';
manifest.scope = './';
await materialize(
  'public/site.webmanifest',
  Buffer.from(JSON.stringify(manifest, null, 2) + '\n'),
);

const mark = await readFile(path.join(canonical, 'logo_echo.svg'));
const size = 1024;
for (const [filename, markSize, opaque] of [
  ['icon.png', 704, true],
  ['adaptive-icon.png', 480, false],
]) {
  const canvas = {
    create: {
      width: size,
      height: size,
      channels: 4,
      background: opaque ? '#FFFFFF' : '#00000000',
    },
  };
  const artwork = await sharp(mark, { density: 288 })
    .resize(markSize, markSize, { fit: 'contain', background: '#00000000' })
    .png()
    .toBuffer();
  const image = sharp(canvas).composite([
    { input: artwork, gravity: 'center' },
  ]);
  const bytes = await (opaque ? image.removeAlpha() : image).png().toBuffer();
  await materialize(`assets/${filename}`, bytes, true);
}
