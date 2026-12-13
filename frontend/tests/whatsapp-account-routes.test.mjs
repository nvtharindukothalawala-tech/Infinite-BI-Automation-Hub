import { test } from 'node:test';
import assert from 'node:assert/strict';
import { createServer, request as httpRequest } from 'node:http';
import { spawn } from 'node:child_process';
import { once } from 'node:events';
import { setTimeout as delay } from 'node:timers/promises';
import { fileURLToPath } from 'node:url';
import { existsSync } from 'node:fs';
import path from 'node:path';
import process from 'node:process';

const root = fileURLToPath(new URL('../', import.meta.url));
const origin = 'http://127.0.0.1:3000';
const base = '/api/whatsapp/accounts';
const id = '01234567-89ab-4cde-8123-456789abcdef';
const token = 'fictional-backend-token-' + 'a'.repeat(32);
const account = { id, label: 'Fictional test account', status: 'disconnected', connected: false, authenticated: false, qrReady: false, initializing: false };
const flags = ['WHATSAPP_GATEWAY_ENABLED', 'WHATSAPP_DEV_SEND_ENABLED', 'WHATSAPP_REPORT_SEND_ENABLED', 'WHATSAPP_DASHBOARD_TEST_SEND_ENABLED', 'INFINITE_FINANCIAL_DISTRIBUTION_ENABLED'];
const pngFixture = 'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAACAAAAAgAQAAAABbAUdZAAAAEUlEQVR4nGP8z8DAwMQwaAkAswEBPxOv44gAAAAASUVORK5CYII=';
const groupId = '123456789@g.us';
const groupList = { id, groups: [{ id: groupId, name: 'Fictional group', approved: false }], approvedGroupIds: [] };
const preparePath = `${base}/${id}/report-prepare`;
const prepareInput = { report_date: '2026-12-13', batch_id: 'fictional-batch', group_id: groupId, caption: 'Fictional report', approved: true, source_confirmed: true };
const prepareResult = { id, group_id: groupId, batch_id: prepareInput.batch_id, preparation_status: 'READY_FOR_REVIEW', delivery_enabled: false, actual_sent: false };
const sendPath = `${base}/${id}/report-send`;
const sendResult = { id, group_id: groupId, batch_id: prepareInput.batch_id, delivery_status: 'SENT', actual_sent: true };
const uncertainDelivery = {error: 'Delivery outcome unverified. Review history before any further action.'};
const cases = [
  ['POST', preparePath, prepareInput, prepareResult, 200],
  ['GET', `${base}/${id}/groups`, undefined, groupList, 200],
  ['POST', `${base}/${id}/groups/approve`, {groupId}, {id, groupId, approved: true}, 200],
  ['POST', `${base}/${id}/groups/revoke`, {groupId}, {id, groupId, approved: false}, 200],
  ['GET', base, undefined, { accounts: [account], activeAccountId: id }, 200],
  ['POST', base, { label: account.label }, { account: { id, label: account.label } }, 201],
  ['GET', `${base}/${id}/status`, undefined, { account }, 200],
  ['GET', `${base}/${id}/qr`, undefined, { qrAvailable: true, qr: 'fictional,qr,value' }, 200],
  ['GET', `${base}/${id}/qr-image`, undefined, { id, qrAvailable: true, image: pngFixture }, 200],
  ['POST', `${base}/${id}/select`, {}, { activeAccount: { id, label: account.label } }, 200],
  ...['connect', 'disconnect', 'reconnect'].map(action => ['POST', `${base}/${id}/${action}`, {}, { account }, 200]),
];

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
  server.closeAllConnections();
  await new Promise((resolve, reject) => server.close(error => error ? reject(error) : resolve()));
}
async function request(method, endpoint, body, overrides = {}) {
  const headers = { 'sec-fetch-site': 'same-origin', 'x-import-request': '1', ...(method === 'POST' ? { origin, 'content-type': 'application/json' } : {}), ...overrides };
  if (Object.hasOwn(overrides, 'host')) {
    return new Promise((resolve, reject) => {
      const req = httpRequest({
        hostname: '127.0.0.1',
        port: 3000,
        path: endpoint,
        method,
        headers,
        timeout: 10000,
      }, res => {
        const chunks = [];
        res.on('data', chunk => chunks.push(chunk));
        res.on('error', reject);
        res.on('end', () => {
          resolve(new Response(Buffer.concat(chunks), {
            status: res.statusCode,
            headers: new Headers(res.headers),
          }));
        });
      });
      req.on('error', reject);
      req.on('timeout', () => {
        req.destroy(new Error('HTTP request timed out'));
      });
      req.end(body === undefined ? undefined :
        typeof body === 'string' ? body : JSON.stringify(body));
    });
  }
  return fetch(origin + endpoint, { method, headers, body: body === undefined ? undefined : typeof body === 'string' ? body : JSON.stringify(body), redirect: 'error', signal: AbortSignal.timeout(10000) });
}

// Run only against a freshly launched local Next.js server and a mock backend.
test('compiled Next.js account API runtime', { timeout: 180000 }, async t => {
  assert.ok(existsSync(path.join(root, '.next', 'BUILD_ID')), 'Run npm run build first');
  const calls = [];
  let reply = null;
  const backend = createServer(async (req, res) => {
    const chunks = [];
    for await (const chunk of req) chunks.push(chunk);
    calls.push({ method: req.method, url: req.url, token: req.headers['x-api-key'], body: Buffer.concat(chunks).toString() });
    if (req.headers['x-api-key'] !== token) { res.writeHead(401).end(); return; }
    const entry = cases.find(([method, endpoint]) => method === req.method && endpoint === req.url);
    if (!entry && !(req.method === 'POST' && req.url === sendPath)) { res.writeHead(404).end(); return; }
    const value = reply ?? (entry ? { status: entry[4], body: JSON.stringify(entry[3]) } : {status: 200, body: JSON.stringify(sendResult)});
    if (value.drop) { req.socket.destroy(); return; }
    res.writeHead(value.status, { 'content-type': 'application/json', ...value.headers });
    res.end(value.body);
  });
  await listen(backend, 8000);
  t.after(() => close(backend));

  let child;
  async function stop() {
    if (!child || child.exitCode !== null || child.signalCode !== null) return;
    const exited = once(child, 'exit');
    child.kill();
    await Promise.race([exited, delay(5000, undefined, { ref: false }).then(() => { throw new Error('Test frontend did not stop; inspect the owned process before continuing'); })]);
  }
  t.after(stop);
  async function start(overrides = {}) {
    const probe = createServer();
    await listen(probe, 3000);
    await close(probe);
    const env = { ...process.env, NODE_ENV: 'production', NEXT_TELEMETRY_DISABLED: '1', INFINITE_API_BASE_URL: 'http://127.0.0.1:8000', INFINITE_RUNTIME_PROFILE: 'local', INFINITE_REPORT_API_TOKEN: token, INFINITE_TRUSTED_WORKSTATION_MODE: 'true', INFINITE_LOCAL_REPORTING_ENABLED: 'true', WHATSAPP_V2_REPORT_DELIVERY_ENABLED: 'false', WHATSAPP_V2_ACCOUNT_MODE: 'true', WHATSAPP_INTERNAL_API_TOKEN: 'fictional-unused-token-' + 'b'.repeat(32), ...Object.fromEntries(flags.map(key => [key, 'false'])), ...overrides };
    delete env.NODE_OPTIONS;
    child = spawn(process.execPath, [path.join(root, 'node_modules', 'next', 'dist', 'bin', 'next'), 'start', '--hostname', '127.0.0.1', '--port', '3000'], { cwd: root, env, stdio: ['ignore', 'pipe', 'pipe'], windowsHide: true });
    let output = '';
    let spawnError;
    child.on('error', error => { spawnError = error; });
    for (const stream of [child.stdout, child.stderr]) stream.on('data', chunk => { output = (output + chunk.toString()).slice(-16000); });
    for (let i = 0; i < 120; i++) {
      if (spawnError) throw spawnError;
      if (child.exitCode !== null || child.signalCode !== null) throw new Error('Test frontend exited before readiness');
      if (/Ready in|Ready on|Ready\s*$/im.test(output)) return;
      await delay(250);
    }
    throw new Error('Test frontend readiness not confirmed');
  }
  await start();
  async function check(method, endpoint, body, status, { headers, forwarded = 0, expected } = {}) {
    const before = calls.length;
    const response = await request(method, endpoint, body, headers);
    const text = await response.text();
    assert.equal(response.status, status, text.slice(0, 200));
    assert.equal(response.headers.get('cache-control'), 'no-store');
    assert.ok(!text.includes(token));
    assert.equal(calls.length - before, forwarded);
    if (expected !== undefined) assert.deepEqual(JSON.parse(text), expected);
    return text;
  }
  for (const [method, endpoint, body, expected, status] of cases) {
    await t.test(`allowed ${method} ${endpoint}`, async () => {
      await check(method, endpoint, body, status, { forwarded: 1, expected });
      const call = calls.at(-1);
      assert.equal(call.token, token);
      assert.equal(call.method, method);
      assert.equal(call.url, endpoint);
      assert.equal(call.body, body === undefined ? '' : JSON.stringify(body));
    });
  }
  for (const [name, method, endpoint, body, headers, status] of [
    ['missing request header', 'GET', base, undefined, {'x-import-request': ''}, 403],
    ['cross-site request', 'GET', base, undefined, {'sec-fetch-site': 'cross-site'}, 403],
    ['wrong origin', 'POST', base, {label: 'Demo'}, {origin: 'https://example.invalid'}, 403],
    ['wrong host', 'GET', base, undefined, {host: 'localhost:3000'}, 403],
    ['query string', 'GET', base + '?x=1', undefined, {}, 403],
    ['invalid id', 'GET', base + '/invalid/status', undefined, {}, 400],
    ['empty label', 'POST', base, {label: ' '}, {}, 400],
    ['long label', 'POST', base, {label: 'a'.repeat(81)}, {}, 400],
    ['extra field', 'POST', base, {label: 'Demo', send: true}, {}, 400],
    ['invalid JSON', 'POST', base, '{', {}, 400],
    ['oversized request', 'POST', base, {label: 'a'.repeat(5000)}, {}, 400],
    ['wrong content type', 'POST', base, '{}', {'content-type': 'text/plain'}, 415],
    ['extra action fields', 'POST', `${base}/${id}/connect`, {send: true}, {}, 400],
    ['QR requires same-origin request', 'GET', `${base}/${id}/qr`, undefined, {'sec-fetch-site': 'cross-site'}, 403],
    ['QR requires request header', 'GET', `${base}/${id}/qr`, undefined, {'x-import-request': ''}, 403],
    ['QR rejects query string', 'GET', `${base}/${id}/qr?x=1`, undefined, {}, 403],
    ['QR rejects invalid ID', 'GET', `${base}/invalid/qr`, undefined, {}, 400],
    ['QR rejects POST', 'POST', `${base}/${id}/qr`, {}, {}, 404],
    ['QR image requires same origin', 'GET', `${base}/${id}/qr-image`, undefined, {'sec-fetch-site': 'cross-site'}, 403],
    ['QR image requires header', 'GET', `${base}/${id}/qr-image`, undefined, {'x-import-request': ''}, 403],
    ['QR image rejects POST', 'POST', `${base}/${id}/qr-image`, {}, {}, 404],
    ['selection rejects GET', 'GET', `${base}/${id}/select`, undefined, {}, 404],
    ['selection rejects cross-site', 'POST', `${base}/${id}/select`, {}, {'sec-fetch-site': 'cross-site'}, 403],
    ['selection rejects extra fields', 'POST', `${base}/${id}/select`, {send: true}, {}, 400],
    ['selection rejects wrong origin', 'POST', `${base}/${id}/select`, {}, {origin: 'https://example.invalid'}, 403],
    ['groups reject cross-site', 'GET', `${base}/${id}/groups`, undefined, {'sec-fetch-site': 'cross-site'}, 403],
    ['groups reject invalid ID', 'POST', `${base}/${id}/groups/approve`, {groupId: '123@c.us'}, {}, 400],
    ['groups reject extra fields', 'POST', `${base}/${id}/groups/revoke`, {groupId, send: true}, {}, 400],
    ['groups reject wrong origin', 'POST', `${base}/${id}/groups/approve`, {groupId}, {origin: 'https://example.invalid'}, 403],
    ['groups reject unknown permission', 'POST', `${base}/${id}/groups/send`, {groupId}, {}, 404],
    ['sending unavailable' , 'POST', `${base}/${id}/send`, {}, {}, 404],
  ]) await t.test(name, () => check(method, endpoint, body, status, {headers}));
  for (const [name, value, method, endpoint, body, status] of [
    ['malformed response', {status: 200, body: '{'}, 'GET', base, undefined, 503],
    ['private response field', {status: 200, body: JSON.stringify({accounts: [{...account, secret: token}], activeAccountId: id})}, 'GET', base, undefined, 503],
    ['duplicate accounts', {status: 200, body: JSON.stringify({accounts: [account, account], activeAccountId: id})}, 'GET', base, undefined, 503],
    ['wrong identity', {status: 200, body: JSON.stringify({account: {...account, id: '11234567-89ab-4cde-8123-456789abcdef'}})}, 'GET', `${base}/${id}/status`, undefined, 503],
    ['oversized response', {status: 200, body: ' '.repeat(1024 * 1024 + 1)}, 'GET', base, undefined, 503],
    ['backend conflict', {status: 409, body: token}, 'POST', `${base}/${id}/connect`, {}, 409],
    ['backend failure', {status: 500, body: token}, 'POST', base, {label: 'Demo'}, 503],
    ['backend redirect', {status: 302, body: '', headers: {location: 'http://127.0.0.1:8000/forbidden'}}, 'POST', base, {label: 'Demo'}, 503],
    ['uncertain mutation', {drop: true}, 'POST', base, {label: 'Demo'}, 503],
  ]) await t.test(name, async () => {
    reply = value;
    try { await check(method, endpoint, body, status, {forwarded: 1}); } finally { reply = null; }
  });
  for (const payload of [{activeAccount: {id: "11234567-89ab-4cde-8123-456789abcdef", label: account.label}}, {activeAccount: null}, {activeAccount: {id, label: account.label, private: token}}]) {
    await t.test("selection rejects invalid response", async () => {
      reply = {status: 200, body: JSON.stringify(payload)};
      try { await check("POST", `${base}/${id}/select`, {}, 503, {forwarded: 1, expected: {error: "Account operation outcome unverified. Refresh account status before retrying."}}); } finally { reply = null; }
    });
  }
  for (const invalid of [{...groupList, id: '11234567-89ab-4cde-8123-456789abcdef'}, {...groupList, groups: [{...groupList.groups[0], approved: true}]}, {...groupList, groups: [groupList.groups[0], groupList.groups[0]]}, {...groupList, groups: [{...groupList.groups[0], participants: []}]}]) {
    await t.test('groups reject invalid response', async () => {
      reply = {status: 200, body: JSON.stringify(invalid)};
      try { await check('GET', `${base}/${id}/groups`, undefined, 503, {forwarded: 1}); } finally { reply = null; }
    });
  }
  await t.test('group mutation rejects wrong identity', async () => {
    reply = {status: 200, body: JSON.stringify({id, groupId: '999@g.us', approved: true})};
    try { await check('POST', `${base}/${id}/groups/approve`, {groupId}, 503, {forwarded: 1}); } finally { reply = null; }
  });
  await t.test('QR not available' , async () => {
    reply = {status: 200, body: JSON.stringify({qrAvailable: false, qr: null})};
    try { await check('GET', `${base}/${id}/qr`, undefined, 200, {forwarded: 1, expected: {qrAvailable: false, qr: null}}); } finally { reply = null; }
  });
  for (const [name, payload] of [
    ['QR extra field', {qrAvailable: true, qr: 'fictional', extra: token}],
    ['QR inconsistent availability', {qrAvailable: false, qr: 'fictional'}],
    ['QR missing value', {qrAvailable: true, qr: null}],
    ['QR invalid flag', {qrAvailable: 'true', qr: 'fictional'}],
    ['QR empty value', {qrAvailable: true, qr: ''}],
    ['QR control characters', {qrAvailable: true, qr: 'fictional\n'}],
    ['QR oversized value', {qrAvailable: true, qr: 'a'.repeat(4097)}],
  ]) await t.test(name, async () => {
    reply = {status: 200, body: JSON.stringify(payload)};
    try { await check('GET', `${base}/${id}/qr`, undefined, 503, {forwarded: 1, expected: {error: 'Account service unavailable.'}}); } finally { reply = null; }
  });
  for (const [name, payload, status] of [
    ['QR image unavailable', {id, qrAvailable: false, image: null}, 200],
    ['QR image wrong identity', {id: '11234567-89ab-4cde-8123-456789abcdef', qrAvailable: true, image: pngFixture}, 503],
    ['QR image invalid PNG', {id, qrAvailable: true, image: 'data:image/png;base64,iVBORw0KGgo='}, 503],
    ['QR image external URL', {id, qrAvailable: true, image: 'https://example.invalid/qr.png'}, 503],
    ['QR image inconsistent', {id, qrAvailable: false, image: pngFixture}, 503],
    ['QR image extra secret', {id, qrAvailable: true, image: pngFixture, qr: 'fictional'}, 503],
    ['QR image oversized', {id, qrAvailable: true, image: 'a'.repeat(262145)}, 503],
  ]) await t.test(name, async () => {
    reply = {status: 200, body: JSON.stringify(payload)};
    try { await check('GET', `${base}/${id}/qr-image`, undefined, status, {forwarded: 1, expected: status === 200 ? payload : {error: 'Account service unavailable.'}}); } finally { reply = null; }
  });
  for (const [name, method, endpoint, body, headers, status] of [
    ['preparation rejects GET', 'GET', preparePath, undefined, {}, 404],
    ['preparation rejects cross-site', 'POST', preparePath, prepareInput, {'sec-fetch-site': 'cross-site'}, 403],
    ['preparation rejects wrong origin', 'POST', preparePath, prepareInput, {origin: 'https://example.invalid'}, 403],
    ['preparation requires request header', 'POST', preparePath, prepareInput, {'x-import-request': ''}, 403],
    ['preparation rejects query', 'POST', preparePath + '?send=true', prepareInput, {}, 403],
    ['preparation rejects invalid account', 'POST', `${base}/invalid/report-prepare`, prepareInput, {}, 400],
    ['preparation requires recipient approval', 'POST', preparePath, {...prepareInput, approved: false}, {}, 400],
    ['preparation requires source confirmation', 'POST', preparePath, {...prepareInput, source_confirmed: false}, {}, 400],
    ['preparation rejects extra send flag', 'POST', preparePath, {...prepareInput, send: true}, {}, 400],
    ['preparation rejects invalid date', 'POST', preparePath, {...prepareInput, report_date: '2026-02-30'}, {}, 400],
    ['preparation rejects invalid destination', 'POST', preparePath, {...prepareInput, group_id: '123@c.us'}, {}, 400],
    ['preparation rejects empty caption', 'POST', preparePath, {...prepareInput, caption: ' '}, {}, 400],
    ['preparation rejects oversized body', 'POST', preparePath, {...prepareInput, caption: 'a'.repeat(5000)}, {}, 400],
  ]) await t.test(name, () => check(method, endpoint, body, status, {headers}));
  for (const status of ['ALREADY_SENT', 'REVIEW_REQUIRED']) await t.test(`preparation preserves ${status}`, async () => {
    const expected = {...prepareResult, preparation_status: status};
    reply = {status: 200, body: JSON.stringify(expected)};
    try { await check('POST', preparePath, prepareInput, 200, {forwarded: 1, expected}); } finally { reply = null; }
  });
  for (const [name, changes] of [
    ['wrong account', {id: '11234567-89ab-4cde-8123-456789abcdef'}],
    ['wrong group', {group_id: '999@g.us'}],
    ['wrong batch', {batch_id: 'wrong'}],
    ['live enabled', {delivery_enabled: true}],
    ['actual sent', {actual_sent: true}],
    ['unknown status', {preparation_status: 'SENT'}],
    ['private field', {secret: token}],
  ]) await t.test(`preparation rejects ${name}`, async () => {
    reply = {status: 200, body: JSON.stringify({...prepareResult, ...changes})};
    try { await check('POST', preparePath, prepareInput, 503, {forwarded: 1}); } finally { reply = null; }
  });
  for (const status of [403, 409, 503]) await t.test(`preparation handles backend ${status} without retry`, async () => {
    reply = {status, body: token};
    try { await check('POST', preparePath, prepareInput, status, {forwarded: 1}); } finally { reply = null; }
  });
  await t.test('sending disabled by default', () => check('POST', sendPath, prepareInput, 403));
  await stop();
  await start({WHATSAPP_V2_REPORT_DELIVERY_ENABLED: 'true'});
  await t.test('configured preparation exposes availability but never sends', () => check('POST', preparePath, prepareInput, 200, {forwarded: 1, expected: {...prepareResult, delivery_configured: true}}));
  for (const status of ['ALREADY_SENT', 'REVIEW_REQUIRED']) await t.test(`configured preparation blocks ${status}`, async () => {
    const result = {...prepareResult, preparation_status: status};
    reply = {status: 200, body: JSON.stringify(result)};
    try { await check('POST', preparePath, prepareInput, 200, {forwarded: 1, expected: {...result, delivery_configured: false}}); } finally { reply = null; }
  });
  await t.test('sending forwards exactly one validated request', async () => {
    await check('POST', sendPath, prepareInput, 200, {forwarded: 1, expected: sendResult});
    assert.deepEqual(calls.at(-1), {method: 'POST', url: sendPath, token, body: JSON.stringify(prepareInput)});
  });
  for (const [name, method, endpoint, body, headers, status] of [
    ['GET', 'GET', sendPath, undefined, {}, 404],
    ['cross-site', 'POST', sendPath, prepareInput, {'sec-fetch-site': 'cross-site'}, 403],
    ['origin', 'POST', sendPath, prepareInput, {origin: 'https://example.invalid'}, 403],
    ['missing request header', 'POST', sendPath, prepareInput, {'x-import-request': ''}, 403],
    ['query', 'POST', sendPath+'?retry=true', prepareInput, {}, 403],
    ['account', 'POST', `${base}/invalid/report-send`, prepareInput, {}, 400],
    ['recipient approval', 'POST', sendPath, {...prepareInput, approved: false}, {}, 400],
    ['source approval', 'POST', sendPath, {...prepareInput, source_confirmed: false}, {}, 400],
    ['extra ticket', 'POST', sendPath, {...prepareInput, ticket: 'a'.repeat(64)}, {}, 400],
    ['invalid date', 'POST', sendPath, {...prepareInput, report_date: '2026-02-30'}, {}, 400],
    ['invalid group', 'POST', sendPath, {...prepareInput, group_id: '123@c.us'}, {}, 400],
    ['empty caption', 'POST', sendPath, {...prepareInput, caption: ' '}, {}, 400],
    ['oversized body', 'POST', sendPath, {...prepareInput, caption: 'a'.repeat(5000)}, {}, 400],
    ['wrong content type', 'POST', sendPath, prepareInput, {'content-type': 'text/plain'}, 415],
    ['internal claim action', 'POST', `${base}/${id}/delivery-claim`, {ticket: 'a'.repeat(64)}, {}, 404],
  ]) await t.test(`sending rejects ${name}`, () => check(method, endpoint, body, status, {headers}));
  for (const status of ['ALREADY_SENT', 'REVIEW_REQUIRED']) await t.test(`sending preserves ${status}`, async () => {
    const result = {...sendResult, delivery_status: status, actual_sent: false};
    reply = {status: 200, body: JSON.stringify(result)};
    try { await check('POST', sendPath, prepareInput, 200, {forwarded: 1, expected: result}); } finally { reply = null; }
  });
  for (const [name, changes] of [
    ['wrong account', {id: '11234567-89ab-4cde-8123-456789abcdef'}],
    ['wrong group', {group_id: '999@g.us'}],
    ['wrong batch', {batch_id: 'wrong'}],
    ['unverified success', {actual_sent: false}],
    ['inconsistent duplicate', {delivery_status: 'ALREADY_SENT'}],
    ['inconsistent review', {delivery_status: 'REVIEW_REQUIRED'}],
    ['unknown status', {delivery_status: 'PENDING'}],
    ['private field', {secret: token}],
  ]) await t.test(`sending rejects ${name}`, async () => {
    reply = {status: 200, body: JSON.stringify({...sendResult, ...changes})};
    try { await check('POST', sendPath, prepareInput, 503, {forwarded: 1, expected: uncertainDelivery}); } finally { reply = null; }
  });
  for (const [name, value] of [
    ...[403, 409, 503].map(status => [`backend ${status}`, {status, body: token}]),
    ['connection drop', {drop: true}],
    ['redirect', {status: 302, body: '', headers: {location: 'http://127.0.0.1:8000/forbidden'}}],
    ['malformed response', {status: 200, body: '{'}],
  ]) await t.test(`sending handles ${name} without retry`, async () => {
    reply = value;
    try { await check('POST', sendPath, prepareInput, 503, {forwarded: 1, expected: uncertainDelivery}); } finally { reply = null; }
  });
  await stop();
  for (const [name, overrides] of [
    ['invalid mode', {WHATSAPP_V2_REPORT_DELIVERY_ENABLED: 'TRUE'}],
    ['disabled reporting', {WHATSAPP_V2_REPORT_DELIVERY_ENABLED: 'true', INFINITE_LOCAL_REPORTING_ENABLED: 'false'}],
    ['legacy delivery conflict', {WHATSAPP_V2_REPORT_DELIVERY_ENABLED: 'true', WHATSAPP_GATEWAY_ENABLED: 'true'}],
  ]) await t.test(`sending rejects ${name}`, async () => {
    await start(overrides);
    try { await check('POST', sendPath, prepareInput, 403); } finally { await stop(); }
  });
  await t.test('preparation rejects disabled local reporting', async () => {
    await start({INFINITE_LOCAL_REPORTING_ENABLED: 'false'});
    try { await check('POST', preparePath, prepareInput, 403); } finally { await stop(); }
  });
  for (const [name, overrides] of [
    ['disabled V2 mode', {WHATSAPP_V2_ACCOUNT_MODE: 'false'}],
    ['untrusted workstation', {INFINITE_TRUSTED_WORKSTATION_MODE: 'false'}],
    ['delivery enabled', {WHATSAPP_GATEWAY_ENABLED: 'true'}],
    ['isolated profile', {INFINITE_RUNTIME_PROFILE: 'isolated', INFINITE_API_BASE_URL: 'http://127.0.0.1:8001'}],
  ]) await t.test(name, async () => {
    await start(overrides);
    try { await check('GET', base, undefined, 403); await check('GET', `${base}/${id}/qr`, undefined, 403); await check('GET', `${base}/${id}/qr-image`, undefined, 403); await check('POST', preparePath, prepareInput, 403); } finally { await stop(); }
  });
});
