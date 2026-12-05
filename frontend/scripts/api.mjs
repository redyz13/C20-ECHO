import SwaggerParser from '@apidevtools/swagger-parser';
import { createClient } from '@hey-api/openapi-ts';
import {
  mkdir,
  mkdtemp,
  readdir,
  readFile,
  realpath,
  rm,
} from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const contract = fileURLToPath(
  new URL('../../contracts/openapi.yaml', import.meta.url),
);
const target = fileURLToPath(new URL('../src/generated/', import.meta.url));
const check = process.argv.includes('--check');

function assertLocalReferences(document) {
  const pending = [document];
  const visited = new WeakSet();
  while (pending.length) {
    const node = pending.pop();
    if (node === null || typeof node !== 'object' || visited.has(node))
      continue;
    visited.add(node);
    if (Object.hasOwn(node, '$ref') && !String(node.$ref).startsWith('#/')) {
      throw new Error('The REST contract must use only internal references.');
    }
    pending.push(...Object.values(node));
  }
}

async function snapshot(directory) {
  const entries = await readdir(directory, {
    recursive: true,
    withFileTypes: true,
  });
  const files = entries.filter((entry) => entry.isFile());
  const results = await Promise.all(
    files.map(async (entry) => {
      const file = path.join(entry.parentPath, entry.name);
      return [
        path.relative(directory, file).split(path.sep).join('/'),
        (await readFile(file, 'utf8')).replaceAll('\r\n', '\n'),
      ];
    }),
  );
  return JSON.stringify(
    results.sort(([left], [right]) => left.localeCompare(right, 'en')),
  );
}

const specification = await SwaggerParser.parse(contract);
assertLocalReferences(specification);
await SwaggerParser.validate(specification, { resolve: { external: false } });

const reports = fileURLToPath(new URL('../reports/', import.meta.url));
if (check) await mkdir(reports, { recursive: true });
const directory = check
  ? await mkdtemp(path.join(await realpath(reports), 'echo-client-'))
  : target;

try {
  await createClient({
    input: contract,
    output: { path: directory },
    plugins: ['@hey-api/client-fetch', '@hey-api/typescript', '@hey-api/sdk'],
  });
  if (check && (await snapshot(target)) !== (await snapshot(directory))) {
    throw new Error(
      'Generated REST client is stale. Run npm run generate:api.',
    );
  }
} finally {
  if (
    check &&
    path.dirname(await realpath(directory)) === (await realpath(reports))
  ) {
    await rm(directory, { recursive: true });
  }
}
