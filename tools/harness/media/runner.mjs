// Trusted entry point: use the actual candidate, attribute each result to the file that ran it.
import assert from 'node:assert/strict';
import { readdir, lstat } from 'node:fs/promises';
import { createServer, request } from 'node:http';
import path from 'node:path';
import { pathToFileURL } from 'node:url';
import { chromium, firefox } from 'playwright';

const ROOT = '/suite';
const SOURCE = 'frontend/tests/independent/media/';
const FILE = /^[A-Za-z0-9][A-Za-z0-9_-]{0,80}\.media\.mjs$/;
const LIMIT = 80;
const XML = text => String(text).replace(/[&<>"']/g, char => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&apos;',
}[char]));
const hosts = { web: 'frontend', api: 'backend' };
const ports = { web: 34900, api: 34980 };

function startProxy(kind) {
  const host = hosts[kind];
  const port = ports[kind];
  const listener = createServer((incoming, outgoing) => {
    const req = request({ host, port: 8080, path: incoming.url, method: incoming.method,
      headers: incoming.headers }, response => {
      outgoing.writeHead(response.statusCode, response.headers);
      response.pipe(outgoing);
    });
    req.on('error', () => { if (!outgoing.headersSent) outgoing.writeHead(502); outgoing.end(); });
    incoming.pipe(req);
  });
  listener.on('upgrade', (incoming, client, head) => {
    if (kind !== 'api') return client.end();
    const req = request({ host, port: 8080, path: incoming.url, method: incoming.method, headers: incoming.headers });
    req.once('upgrade', (reply, upstream, data) => {
      client.write('HTTP/1.1 ' + reply.statusCode + ' ' + reply.statusMessage + '\r\n' +
        reply.rawHeaders.reduce((out, value, index, headers) =>
          index % 2 ? out : out + value + ': ' + headers[index + 1] + '\r\n', '') + '\r\n');
      if (data.length) client.write(data);
      if (head.length) upstream.write(head);
      upstream.on('error', () => client.destroy());
      client.on('error', () => upstream.destroy());
      upstream.pipe(client).pipe(upstream);
    });
    req.once('response', reply => {
      reply.resume();
      client.end('HTTP/1.1 ' + reply.statusCode + ' ' + reply.statusMessage + '\r\nConnection: close\r\nContent-Length: 0\r\n\r\n');
    });
    req.once('error', () => client.destroy());
    req.end();
  });
  return new Promise((resolve, reject) => {
    listener.once('error', reject);
    listener.listen(port, '127.0.0.1', () => resolve(listener));
  });
}

async function collect() {
  const entries = (await readdir(ROOT)).filter(file => FILE.test(file)).sort();
  assert(entries.length && entries.length <= 24, 'Invalid media suite count');
  const results = [];
  for (const file of entries) {
    const sourcePath = path.join(ROOT, file);
    const stat = await lstat(sourcePath);
    assert(stat.isFile() && stat.size <= 75000, 'Invalid media suite source');
    const { default: cases } = await import(pathToFileURL(sourcePath));
    assert(Array.isArray(cases) && cases.length && results.length + cases.length <= LIMIT,
      'Invalid media execution count');
    const seen = new Set();
    for (const item of cases) {
      assert(typeof item?.run === 'function' && typeof item.name === 'string' &&
        item.name.length <= 500 && /^[\x20-\x7e]+$/.test(item.name) && !seen.has(item.name),
      'Invalid or duplicate media test name');
      const tc = item.name.match(/\bTC_\d+\.\d+(?!\.\d|\w)/g) ?? [];
      const iv = item.name.match(/\bIV_\d+_[a-f0-9]{16}\b/g) ?? [];
      assert(tc.length + iv.length <= 1, 'Separate media TC and incremental executions');
      seen.add(item.name);
      results.push({ file: SOURCE + file, name: item.name, run: item.run });
    }
  }
  return results;
}

function xml(items) {
  let payload = '<?xml version="1.0" encoding="UTF-8"?>\n';
  payload += '<testsuite name="echo-media" tests="' + items.length + '">';
  for (const item of items) {
    payload += '<testcase classname="' + XML(item.file) + '" file="' + XML(item.file) + '" name="' + XML(item.name) + '" time="' +
      item.elapsed + '">';
    if (item.failure) payload += '<failure message="' + XML(item.failure) + '"/>';
    payload += '</testcase>';
  }
  return payload + '</testsuite>\n';
}

const write = process.stdout.write.bind(process.stdout);
const diagnostic = process.stderr.write.bind(process.stderr);
process.stdout.write = () => true;
process.stderr.write = () => true; // Preserve privacy. Result evidence only contains the test file and bounded test names.
const servers = [];
let phase = 'listener';
try {
  servers.push(await startProxy('web'), await startProxy('api'));
  phase = 'candidate endpoint';
  for (const [url, accepted] of [['http://127.0.0.1:34900/', [200]], ['http://127.0.0.1:34980/actuator/health', [200]]]) {
    phase = url.endsWith('/actuator/health') ? 'backend endpoint' : 'frontend endpoint';
    const response = await fetch(url, { signal: AbortSignal.timeout(6000) });
    if (!accepted.includes(response.status)) diagnostic('Unexpected HTTP status ' + response.status + '\n');
    assert(accepted.includes(response.status), 'Candidate endpoint unavailable');
  }
  phase = 'suite inventory';
  const tests = await collect();
  phase = 'test execution';
  const results = [];
  for (const item of tests) {
    const started = Date.now();
    const browsers = [];
    let timer;
    let failure;
    try {
      const open = async engine => {
        assert(engine === 'chromium' || engine === 'firefox', 'Unsupported browser');
        const driver = { chromium, firefox }[engine];
        const browser = await driver.launch({ timeout: 10000 });
        browsers.push(browser);
        return browser;
      };
      await Promise.race([
        new Promise((_, reject) => { timer = setTimeout(() => reject(new Error('deadline')), 45000); }),
        Promise.resolve().then(() => item.run({
          open, webOrigin: 'http://localhost:34900', apiOrigin: 'http://localhost:34980',
        })),
      ]);
    } catch (error) {
      failure = error?.message === 'deadline' ? 'Media test exceeded its deadline' : 'Media test assertion or browser setup failed';
    } finally {
      clearTimeout(timer);
      await Promise.allSettled(browsers.map(browser => browser.close()));
    }
    results.push({ file: item.file, name: item.name, failure, elapsed: ((Date.now() - started) / 1000).toFixed(3) });
  }
  write(xml(results));
  process.exitCode = results.some(item => item.failure) ? 1 : 0;
} catch {
  diagnostic('Echo media runner stopped during ' + phase + '\n');
  process.exitCode = 2;
} finally {
  for (const server of servers) {
    server.closeAllConnections();
    server.close();
  }
}
