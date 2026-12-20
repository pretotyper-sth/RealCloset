import test from 'node:test';
import assert from 'node:assert/strict';
import vm from 'node:vm';
import { readFileSync } from 'node:fs';

const source = readFileSync(new URL('../src/live-bridge.js', import.meta.url), 'utf8');
const bridge = source.slice(source.indexOf('function installFetchBridge'), source.indexOf('// Bootstrap:'));

function setup(statuses, tokens = ['session']) {
  const requests = [];
  let elapsed = 0;
  const window = { fetch: async (url, init) => {
    requests.push(init.headers.get('Authorization'));
    assert.ok(statuses.length, 'unexpected extra request');
    const status = statuses.shift();
    if (status instanceof Error) throw status;
    return { status };
  } };
  vm.runInNewContext(bridge.replaceAll('import.meta.env.PROD', 'true') + '\ninstallFetchBridge();', {
    window, Headers, configured: true, API_BASE: 'https://api.example',
    ensureToken: async () => tokens.length > 1 ? tokens.shift() : tokens[0],
    Date: { now: () => elapsed },
    setTimeout: (callback, ms) => { elapsed += ms; callback(); },
    refreshAccountToken: async () => assert.fail('503 must not refresh the session'),
    renewAnonymousSession: async () => assert.fail('503 must not replace the session'),
  });
  return { fetch: window.fetch, requests, window, elapsed: () => elapsed };
}

test('a temporary auth outage recovers on the same session', async () => {
  const { fetch, requests } = setup([503, 503, 200]);
  assert.equal((await fetch('/api/studio/feed')).status, 200);
  assert.deepEqual(requests, ['Bearer session', 'Bearer session', 'Bearer session']);
});

test('persistent outage is bounded and writes are never replayed on 503', async () => {
  const read = setup([503, 503, 503]);
  assert.equal((await read.fetch('/api/studio/feed')).status, 503);
  assert.equal(read.requests.length, 3);

  const write = setup([503]);
  assert.equal((await write.fetch('/api/studio/state', { method: 'PUT' })).status, 503);
  assert.equal(write.requests.length, 1);
});

test('an interrupted read is not retried under a different session', async () => {
  const { fetch, requests } = setup([503], ['old-session', 'new-session']);
  assert.equal((await fetch('/api/studio/feed')).status, 503);
  assert.deepEqual(requests, ['Bearer old-session']);
});

test('startup reads survive a 40 second cold start including a rejected preflight', async () => {
  for (const path of ['wardrobe?status=archived', 'outfits?saved=1', 'billing']) {
    const failure = new TypeError('Failed to fetch');
    const client = setup([failure, 502, failure, 503, 504, failure, failure, 200]);
    assert.equal((await client.fetch('/api/live/' + path)).status, 200);
    assert.equal(client.elapsed(), 46000);
    assert.deepEqual(client.requests, Array(8).fill('Bearer session'));
  }
});

test('startup recovery stops offline, on session change, or after the last delay', async () => {
  const path = '/api/live/wardrobe';
  const failure = new TypeError('Failed to fetch');
  const disconnected = setup([failure]);
  disconnected.window.navigator = { onLine: false };
  await assert.rejects(disconnected.fetch(path), /인터넷 연결/);
  assert.equal(disconnected.elapsed(), 0);
  const changed = setup([failure], ['old', 'new']);
  await assert.rejects(changed.fetch(path), { name: 'LiveReadError' });
  assert.equal(changed.requests.length, 1);
  const outage = setup(Array(9).fill(503));
  await assert.rejects(outage.fetch(path), /서버에 연결/);
  assert.equal(outage.elapsed(), 58000);
  assert.equal(outage.requests.length, 9);
  const denied = setup([403]);
  assert.equal((await denied.fetch(path)).status, 403);
  assert.equal(denied.elapsed(), 0);
});

test('liveJSON never restarts exhausted recovery or replays coordinate generation on disconnect', async () => {
  const app = readFileSync(new URL('../src/proto/09-app.jsx', import.meta.url), 'utf8');
  const code = app.slice(app.indexOf('async function liveJSON'), app.indexOf('function formatTryOnErr'));
  for (const path of ['wardrobe', 'coordinate', 'coordinate/looks']) {
    const read = path === 'wardrobe';
    const client = setup(Array(read ? 9 : 1).fill(new TypeError('Failed to fetch')));
    const liveJSON = vm.runInNewContext(code + '\nliveJSON', {
      fetch: client.fetch, AbortController, FormData, setTimeout, clearTimeout,
    });
    await assert.rejects(liveJSON('/api/live/' + path, { method: read ? 'GET' : 'POST' }),
      read ? /서버에 연결/ : /네트워크 연결/);
    assert.equal(client.requests.length, read ? 9 : 1);
  }
});
