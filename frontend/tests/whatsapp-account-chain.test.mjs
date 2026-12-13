import { test } from 'node:test';
import assert from 'node:assert/strict';
import { createServer } from 'node:http';
import { spawn } from 'node:child_process';
import { once } from 'node:events';
import { setTimeout as delay } from 'node:timers/promises';
import { fileURLToPath } from 'node:url';
import { existsSync } from 'node:fs';
import path from 'node:path';
import process from 'node:process';
import { randomBytes } from 'node:crypto';

const frontend = fileURLToPath(new URL('../', import.meta.url));
const root = path.resolve(frontend, '..');
const origin = 'http://127.0.0.1:3000';
const backend = 'http://127.0.0.1:8000';
const base = '/api/whatsapp/accounts';
const id = '01234567-89ab-4cde-8123-456789abcdef';
const token = randomBytes(32).toString('hex');
const internal = randomBytes(32).toString('hex');
const label = 'Fictional integration account';
const flags = ['WHATSAPP_GATEWAY_ENABLED', 'WHATSAPP_DEV_SEND_ENABLED', 'WHATSAPP_REPORT_SEND_ENABLED', 'WHATSAPP_DASHBOARD_TEST_SEND_ENABLED', 'INFINITE_FINANCIAL_DISTRIBUTION_ENABLED', 'INFINITE_LOCAL_REPORTING_ENABLED', 'INFINITE_IMPORT_DEV_ENABLED', 'INFINITE_IMPORT_CONFIRM_ENABLED', 'INFINITE_IMPORT_EXECUTION_ENABLED', 'INFINITE_IMPORT_UI_EXECUTION_ENABLED', 'INFINITE_FINANCIAL_REVIEW_ENABLED'];
const env = { ...process.env };
for (const key of Object.keys(env)) {
  if (/^(INFINITE_|WHATSAPP_|NEXT_PUBLIC_|NODE_OPTIONS$|PYTHONPATH$|PYTHONHOME$)/i.test(key)) delete env[key];
}
Object.assign(env, Object.fromEntries(flags.map(key => [key, 'false'])), {
  NODE_ENV: 'production', NEXT_TELEMETRY_DISABLED: '1',
  INFINITE_API_BASE_URL: backend, INFINITE_RUNTIME_PROFILE: 'local',
  INFINITE_REPORT_API_TOKEN: token, INFINITE_TRUSTED_WORKSTATION_MODE: 'true',
  WHATSAPP_V2_ACCOUNT_MODE: 'true', WHATSAPP_INTERNAL_API_TOKEN: internal,
  WHATSAPP_SERVICE_URL: 'http://127.0.0.1:3100',
  WHATSAPP_ALLOWED_TEST_GROUPS: '', WHATSAPP_ALLOWED_REPORT_GROUPS: '',
  INFINITE_IMPORT_DEV_TOKEN: '', INFINITE_IMPORT_OPERATOR_CODE: '', INFINITE_OPERATOR_SESSION_SECRET: '',
  NO_PROXY: '127.0.0.1,localhost',
});

async function listen(server, port) {
  await new Promise((resolve, reject) => {
    server.once('error', reject);
    server.listen({ host: '127.0.0.1', port, exclusive: true }, () => {
      server.removeListener('error', reject);
      resolve();
    });
  });
}
async function close(server) {
  if (!server.listening) return;
  await new Promise((resolve, reject) => {
    server.close(error => error ? reject(error) : resolve());
    server.closeAllConnections();
  });
}
async function start(t, executable, args, cwd, ready) {
  const child = spawn(executable, args, { cwd, env, windowsHide: true, stdio: ['ignore', 'pipe', 'pipe'] });
  let output = '';
  let error;
  child.on('error', e => { error = e; });
  for (const stream of [child.stdout, child.stderr]) stream.on('data', chunk => { output = (output + chunk.toString()).slice(-8000); });
  t.after(async () => {
    if (child.pid && child.exitCode === null && child.signalCode === null) {
      const exited = once(child, 'exit');
      child.kill();
      await Promise.race([exited, delay(5000, undefined, { ref: false }).then(() => { throw new Error('Owned test process did not stop; inspect before continuing'); })]);
    }
  });
  for (let i = 0; i < 160; i++) {
    if (error) throw error;
    if (child.exitCode !== null || child.signalCode !== null) throw new Error('Test process exited before readiness');
    if (ready.test(output)) return child;
    await delay(250);
  }
  throw new Error('Test process readiness not confirmed');
}

// Only the WhatsApp HTTP service is simulated. No Chrome, account store or delivery API is started.
test('Next.js to FastAPI to simulated WhatsApp account service', { timeout: 180000 }, async t => {
  const python = process.env.IBV_TEST_PYTHON;
  assert.ok(python && path.isAbsolute(python) && existsSync(python), 'Set IBV_TEST_PYTHON to the project virtual environment Python executable');
  assert.ok(existsSync(path.join(frontend, '.next', 'BUILD_ID')), 'Run npm run build first');
  // Refuse to start if any required port is already occupied.
  for (const port of [3000, 8000, 3100]) {
    const probe = createServer();
    await listen(probe, port);
    await close(probe);
  }
  const calls = [];
  const groupId = '123456789@g.us';
  let approved = false;
  const groups = () => ({id, groups: [{id: groupId, name: 'Fictional group', approved}], approvedGroupIds: approved ? [groupId] : []});
  let registered = false;
  let activeAccountId = null;
  let connected = false;
  let reply = null;
  const account = () => ({ id, label, status: connected ? 'ready' : 'disconnected', connected, authenticated: connected, qrReady: false, initializing: false });
  const service = createServer(async (req, res) => {
    const chunks = [];
    for await (const chunk of req) chunks.push(chunk);
    calls.push({ method: req.method, url: req.url, token: req.headers['x-whatsapp-token'], apiKey: req.headers['x-api-key'], body: Buffer.concat(chunks).toString() });
    if (req.headers['x-whatsapp-token'] !== internal) return res.writeHead(401).end();
    const send = (status, body) => res.writeHead(status, { 'content-type': 'application/json' }).end(JSON.stringify(body));
    if (reply) return send(reply.status, reply.body);
    if (req.method === 'GET' && req.url === base) return send(200, { accounts: registered ? [{ ...account(), private: internal }] : [], activeAccountId });
    if (req.method === 'POST' && req.url === base) {
      if (registered) return send(409, { error: 'Already registered' });
      registered = true;
      return send(201, { account: { id, label, private: internal } });
    }
    if (registered && req.method === 'GET' && req.url === `${base}/${id}/status`) return send(200, { account: account() });
    if (registered && req.method === 'GET' && req.url === `${base}/${id}/qr`) return send(200, { qrAvailable: false, qr: null });
    if (registered && req.method === 'POST' && req.url === `${base}/${id}/select`) {
      activeAccountId = id;
      return send(200, {activeAccount: {id, label, private: internal}});
    }
    if (registered && req.method === 'GET' && req.url === `${base}/${id}/groups`) return send(200, groups());
    if (registered && req.method === 'POST' && [`${base}/${id}/groups/approve`, `${base}/${id}/groups/revoke`].includes(req.url)) {
      if (JSON.parse(Buffer.concat(chunks).toString()).groupId !== groupId) return send(403, {error: 'Not a member'});
      approved = req.url.endsWith('/approve');
      return send(200, {id, groupId, approved});
    }
    if (registered && req.method === 'POST') {
      for (const action of ['connect', 'disconnect', 'reconnect']) {
        if (req.url === `${base}/${id}/${action}`) {
          connected = action !== 'disconnect';
          return send(200, { account: account() });
        }
      }
    }
    return send(404, { error: 'Not permitted' });
  });
  await listen(service, 3100);
  t.after(() => close(service));
  await start(t, python, ['-m', 'uvicorn', 'backend.app.main:app', '--host', '127.0.0.1', '--port', '8000', '--no-proxy-headers'], root, /Uvicorn running on http:\/\/127\.0\.0\.1:8000/);
  await start(t, process.execPath, [path.join(frontend, 'node_modules', 'next', 'dist', 'bin', 'next'), 'start', '--hostname', '127.0.0.1', '--port', '3000'], frontend, /Ready in|Ready on|Ready\s*$/im);
  async function check(method, endpoint, body, status, forwarded, expected, overrides = {}) {
    const before = calls.length;
    const response = await fetch(origin + endpoint, { method, headers: { 'sec-fetch-site': 'same-origin', 'x-import-request': '1', ...(method === 'POST' ? { origin, 'content-type': 'application/json' } : {}), ...overrides }, body: body === undefined ? undefined : JSON.stringify(body), redirect: 'error', signal: AbortSignal.timeout(15000) });
    const text = await response.text();
    assert.equal(response.status, status);
    assert.equal(response.headers.get('cache-control'), 'no-store');
    assert.ok(!text.includes(token) && !text.includes(internal));
    assert.equal(calls.length - before, forwarded);
    if (forwarded) {
      const call = calls.at(-1);
      assert.equal(call.token, internal);
      assert.equal(call.apiKey, undefined);
      assert.equal(call.url, endpoint);
      assert.equal(call.method, method);
      assert.deepEqual(call.body ? JSON.parse(call.body) : undefined, body);
    }
    if (expected !== undefined) assert.deepEqual(JSON.parse(text), expected);
  }
  await t.test('empty account list', () => check('GET', base, undefined, 200, 1, { accounts: [], activeAccountId: null }));
  await t.test('register account and strip private fields', () => check('POST', base, { label }, 201, 1, { account: { id, label } }));
  await t.test('list registered account', () => check('GET', base, undefined, 200, 1, { accounts: [account()], activeAccountId: null }));
  await t.test('individual status', () => check('GET', `${base}/${id}/status`, undefined, 200, 1, { account: account() }));
  for (const action of ['connect', 'disconnect', 'reconnect']) {
    await t.test(`simulated ${action}`, () => {
      const ready = action !== 'disconnect';
      return check('POST', `${base}/${id}/${action}`, {}, 200, 1, { account: { ...account(), status: ready ? 'ready' : 'disconnected', connected: ready, authenticated: ready } });
    });
  }
  for (const [name, headers] of [['missing API key', {}], ['wrong API key', { 'X-API-Key': 'wrong' }]]) {
    await t.test(name, async () => {
      const before = calls.length;
      const response = await fetch(backend + base, { headers, redirect: 'error', signal: AbortSignal.timeout(10000) });
      assert.equal(response.status, 401);
      await response.text();
      assert.equal(calls.length, before);
    });
  }
  await t.test('untrusted frontend request', () => check('GET', base, undefined, 403, 0, undefined, { 'x-import-request': '' }));
  await t.test('invalid account ID', () => check('GET', base + '/invalid/status', undefined, 400, 0));
  await t.test('QR not available', () => check('GET', `${base}/${id}/qr`, undefined, 200, 1, { qrAvailable: false, qr: null }));
  await t.test('QR available through protected chain', async () => {
    reply = {status: 200, body: {qrAvailable: true, qr: 'fictional,qr,value'}};
    try { await check('GET', `${base}/${id}/qr`, undefined, 200, 1, reply.body); } finally { reply = null; }
  });
  await t.test('QR rejects malformed upstream response', async () => {
    reply = {status: 200, body: {qrAvailable: true, qr: null}};
    try { await check('GET', `${base}/${id}/qr`, undefined, 503, 1, {error: 'Account service unavailable.'}); } finally { reply = null; }
  });
  await t.test('QR rejects cross-site request', () => check('GET', `${base}/${id}/qr`, undefined, 403, 0, undefined, {'sec-fetch-site': 'cross-site'}));
  await t.test('QR image available through protected chain', async () => {
    reply = {status: 200, body: {id, qrAvailable: true, image: 'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAACAAAAAgAQAAAABbAUdZAAAAEUlEQVR4nGP8z8DAwMQwaAkAswEBPxOv44gAAAAASUVORK5CYII='}};
    try { await check('GET', `${base}/${id}/qr-image`, undefined, 200, 1, reply.body); } finally { reply = null; }
  });
  await t.test('QR image wrong identity rejected', async () => {
    reply = {status: 200, body: {id: '11234567-89ab-4cde-8123-456789abcdef', qrAvailable: false, image: null}};
    try { await check('GET', `${base}/${id}/qr-image`, undefined, 503, 1, {error: 'Account service unavailable.'}); } finally { reply = null; }
  });
  await t.test('QR image cross-site request rejected', () => check('GET', `${base}/${id}/qr-image`, undefined, 403, 0, undefined, {'sec-fetch-site': 'cross-site'}));
  await t.test('select account through protected chain', () => check('POST', `${base}/${id}/select`, {}, 200, 1, {activeAccount: {id, label}}));
  await t.test('list reflects selection without changing connection', () => check('GET', base, undefined, 200, 1, {accounts: [account()], activeAccountId: id}));
  await t.test('selection rejects cross-site', () => check('POST', `${base}/${id}/select`, {}, 403, 0, undefined, {'sec-fetch-site': 'cross-site'}));
  await t.test('group list through protected chain', () => check('GET', `${base}/${id}/groups`, undefined, 200, 1, groups()));
  await t.test('approve group through protected chain', () => check('POST', `${base}/${id}/groups/approve`, {groupId}, 200, 1, {id, groupId, approved: true}));
  await t.test('group list reflects approval', () => check('GET', `${base}/${id}/groups`, undefined, 200, 1, groups()));
  await t.test('revoke group through protected chain', () => check('POST', `${base}/${id}/groups/revoke`, {groupId}, 200, 1, {id, groupId, approved: false}));
  await t.test('group membership rejection through chain', () => check('POST', `${base}/${id}/groups/approve`, {groupId: '999@g.us'}, 403, 1));
  await t.test('group mutation cross-site rejected', () => check('POST', `${base}/${id}/groups/revoke`, {groupId}, 403, 0, undefined, {'sec-fetch-site': 'cross-site'}));
  await t.test('sending unavailable' , () => check('POST', `${base}/${id}/send`, {}, 404, 0));
  await t.test('duplicate registration conflict', () => check('POST', base, { label }, 409, 1));
  await t.test('wrong upstream account identity', async () => {
    reply = { status: 200, body: { account: { ...account(), id: '11234567-89ab-4cde-8123-456789abcdef' } } };
    try { await check('GET', `${base}/${id}/status`, undefined, 503, 1); } finally { reply = null; }
  });
  await t.test('upstream failure does not leak credentials or retry mutation', async () => {
    reply = { status: 503, body: { error: internal } };
    try { await check('POST', `${base}/${id}/connect`, {}, 503, 1, { error: 'Account operation outcome unverified. Refresh account status before retrying.' }); } finally { reply = null; }
  });
});
