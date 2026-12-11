"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const { EventEmitter } = require("node:events");
const express = require("express");
const source = fs.readFileSync(path.join(__dirname, "index.js"), "utf8");
const TOKEN = "0123456789abcdef0123456789abcdef";

async function setup(t, overrides = {}, controls = {}) {
    const env = { WHATSAPP_INTERNAL_API_TOKEN: TOKEN, ...overrides };
    const events = new Map();
    const calls = { legacy: 0, v2: 0, shutdown: 0, exits: [] };
    let server, ready, storagePath, factoryOptions, legacyClient;
    const pendingQR = new Map();
    class LegacyClient extends EventEmitter {
        constructor() { super(); calls.legacy++; legacyClient = this; }
        async getChats() { return controls.getChats ? await controls.getChats() : []; }
        async logout() {}
        async initialize() { if (controls.initialize) await controls.initialize(); }
        async destroy() { if (controls.destroy) await controls.destroy(); }
    }
    class FakeClient extends EventEmitter {
        async initialize() {}
        async destroy() { calls.shutdown++; }
    }
    const directory = fs.mkdtempSync(path.join(require("node:os").tmpdir(), "ibv-v2-integration-"));
    t.after(async () => {
        if (server?.listening) {
            server.closeAllConnections();
            await new Promise(resolve => server.close(resolve));
        }
        fs.rmSync(directory, { recursive: true, force: true });
    });
    const localFs = { ...fs, existsSync: p => p.endsWith(".env") ? false : true };
    function localExpress() {
        const app = express();
        const listen = app.listen.bind(app);
        app.listen = (port, host, callback) => {
            assert.equal(port, 3100);
            assert.equal(host, "127.0.0.1");
            server = listen(0, host, callback);
            ready = new Promise(resolve => server.once("listening", resolve));
            return server;
        };
        return app;
    }
    localExpress.json = express.json;
    const modules = {
        fs: localFs,
        express: localExpress,
        qrcode: { toDataURL: qr => new Promise(resolve => pendingQR.set(qr, resolve)) },
        "whatsapp-web.js": { Client: LegacyClient, LocalAuth: class {}, MessageMedia: class {} },
        "./account-manager": { AccountManager: class extends require("./account-manager").AccountManager {
            constructor(file) { storagePath = file; super(path.join(directory, "accounts.json")); }
        } },
        "./whatsapp-client-factory": { createWhatsAppClientFactory: opts => {
            factoryOptions = opts;
            return () => { calls.v2++; return new FakeClient(); };
        } }
    };
    const context = {
        require: name => Object.hasOwn(modules, name) ? modules[name] : require(name),
        __dirname, Buffer, setTimeout: (fn, ms) => setTimeout(fn, controls.fastRetry && ms === 5000 ? 10 : ms), clearTimeout, setInterval, clearInterval,
        console: { log() {}, warn() {}, error() {} },
        process: { env, on: (event, fn) => events.set(event, fn), exit: code => calls.exits.push(code) }
    };
    vm.runInNewContext(source, context, { filename: "index.js" });
    await ready;
    async function request(route, method = "GET", body, token = TOKEN) {
        const headers = {};
        if (token !== null) headers["X-WhatsApp-Token"] = token;
        if (body !== undefined) headers["Content-Type"] = "application/json";
        const response = await fetch(`http://127.0.0.1:${server.address().port}${route}`, {
            method, headers, body: body === undefined ? undefined : JSON.stringify(body)
        });
        const text = await response.text();
        return { status: response.status, body: response.headers.get("content-type")?.includes("json") ? JSON.parse(text) : text };
    }
    return { request, calls, events, storagePath, factoryOptions, legacyClient, pendingQR };
}

const base = "/api/whatsapp/accounts";

test("default mode preserves legacy startup and does not mount account API", async t => {
    const { request, calls } = await setup(t);
    assert.equal(calls.legacy, 1);
    assert.equal(calls.v2, 0);
    assert.equal((await request(base)).status, 404);
    assert.equal((await request("/health")).body.mode, "dev-auth-only");
});

test("V2 mode mounts authenticated API without starting a legacy or V2 browser", async t => {
    const { request, calls, storagePath, factoryOptions } = await setup(t, { WHATSAPP_V2_ACCOUNT_MODE: "true" });
    assert.equal(calls.legacy, 0);
    assert.equal(calls.v2, 0);
    assert.equal(storagePath, path.join(__dirname, "sessions", "v2-accounts.json"));
    assert.equal(factoryOptions.authDataPath, path.join(__dirname, ".wwebjs_auth", "v2"));
    assert.equal((await request(base, "GET", undefined, null)).status, 401);
    assert.equal((await request(base)).status, 200);
    const health = (await request("/health")).body;
    assert.equal(health.mode, "v2-account-management");
    assert.equal(health.sendingEnabled, false);
});

test("V2 mode blocks every legacy account and delivery route", async t => {
    const { request, calls } = await setup(t, { WHATSAPP_V2_ACCOUNT_MODE: "true" });
    for (const [route, method] of [["status", "GET"], ["qr", "GET"], ["groups", "GET"], ["test-send", "POST"], ["logout", "POST"]]) {
        const url = "/api/whatsapp/" + route;
        assert.equal((await request(url, method, undefined, null)).status, 401);
        assert.equal((await request(url, method)).status, 503);
    }
    assert.equal(calls.legacy, 0);
    assert.equal(calls.v2, 0);
});

test("V2 account operations use the mounted router and clean up on shutdown", async t => {
    const { request, calls, events } = await setup(t, { WHATSAPP_V2_ACCOUNT_MODE: "true" });
    const created = await request(base, "POST", { label: "Simulated" });
    assert.equal(created.status, 201);
    const id = created.body.account.id;
    assert.equal((await request(`${base}/${id}/connect`, "POST")).status, 200);
    assert.equal(calls.v2, 1);
    await events.get("SIGTERM")();
    assert.equal(calls.shutdown, 1);
    // server.close callback can run after shutdown returns.
    for (let i = 0; i < 50 && calls.exits.length === 0; i++) await new Promise(r => setTimeout(r, 10));
    assert.deepEqual(calls.exits, [0]);
});

test("V2 startup rejects invalid mode, missing token and enabled delivery flags", async t => {
    await assert.rejects(setup(t, { WHATSAPP_V2_ACCOUNT_MODE: "invalid" }), /Invalid WHATSAPP_V2_ACCOUNT_MODE/);
    await assert.rejects(setup(t, { WHATSAPP_V2_ACCOUNT_MODE: "true", WHATSAPP_INTERNAL_API_TOKEN: "" }), /secure account API token/);
    for (const flag of ["WHATSAPP_GATEWAY_ENABLED", "WHATSAPP_DEV_SEND_ENABLED", "WHATSAPP_REPORT_SEND_ENABLED", "WHATSAPP_DASHBOARD_TEST_SEND_ENABLED", "INFINITE_FINANCIAL_DISTRIBUTION_ENABLED"]) {
        await assert.rejects(setup(t, { WHATSAPP_V2_ACCOUNT_MODE: "true", [flag]: "true" }), /delivery flags/);
    }
});

test("legacy read endpoints require the internal token", async t => {
    const { request, legacyClient } = await setup(t);
    for (const route of ["status", "groups", "qr"]) {
        for (const token of [null, "wrong-token"]) {
            const result = await request("/api/whatsapp/" + route, "GET", undefined, token);
            assert.equal(result.status, 401);
        }
    }
    assert.equal((await request("/api/whatsapp/status")).status, 200);
    assert.equal((await request("/api/whatsapp/qr")).status, 202);
    legacyClient.emit("ready");
    assert.equal((await request("/api/whatsapp/groups")).status, 200);
    assert.equal((await request("/health", "GET", undefined, null)).status, 200);
});

test("legacy reads fail closed without a configured token", async t => {
    const { request } = await setup(t, { WHATSAPP_INTERNAL_API_TOKEN: "" });
    for (const route of ["status", "groups", "qr"]) {
        assert.equal((await request("/api/whatsapp/" + route)).status, 401);
    }
});

test("legacy QR encoding cannot overwrite a newer QR", async t => {
    const { request, legacyClient, pendingQR } = await setup(t);
    legacyClient.emit("qr", "old");
    legacyClient.emit("qr", "new");
    pendingQR.get("new")("data:image/png;base64,NEW");
    pendingQR.get("old")("data:image/png;base64,OLD");
    const result = await request("/api/whatsapp/qr");
    assert.equal(result.status, 200);
    assert.match(result.body, /base64,NEW/);
    assert.doesNotMatch(result.body, /base64,OLD/);
});

test("legacy pending QR is invalidated by authentication and terminal events", async t => {
    for (const event of ["authenticated", "ready", "auth_failure", "disconnected"]) {
        const { request, legacyClient, pendingQR } = await setup(t);
        legacyClient.emit("qr", "pending");
        legacyClient.emit(event);
        pendingQR.get("pending")("data:image/png;base64,STALE");
        legacyClient.emit("qr", "late");
        assert.equal(pendingQR.has("late"), false);
        const status = await request("/api/whatsapp/status");
        assert.equal(status.body.qrReady, false);
        const result = await request("/api/whatsapp/qr");
        assert.doesNotMatch(result.body, /base64,STALE/);
    }
});

test("legacy logout invalidates pending QR encoding", async t => {
    const { request, legacyClient, pendingQR } = await setup(t);
    legacyClient.emit("qr", "pending");
    assert.equal((await request("/api/whatsapp/logout", "POST")).status, 200);
    pendingQR.get("pending")("data:image/png;base64,STALE");
    const status = await request("/api/whatsapp/status");
    assert.equal(status.body.qrReady, false);
    assert.doesNotMatch((await request("/api/whatsapp/qr")).body, /base64,STALE/);
});


test("legacy shutdown waits for initialization and retries failed cleanup", async t => {
    let finish, attempts = 0, releaseRetry;
    const initialized = new Promise(resolve => { finish = resolve; });
    const retry = new Promise(resolve => { releaseRetry = resolve; });
    const { request, calls, events, legacyClient } = await setup(t, {}, {
        initialize: () => initialized,
        fastRetry: true,
        destroy: async () => { if (++attempts === 1) throw new Error("simulated failure"); await retry; }
    });
    const stopping = events.get("SIGTERM")();
    try {
        await events.get("SIGINT")();
        assert.equal(attempts, 0);
        assert.equal((await request("/health")).status, 503);
        legacyClient.emit("ready");
        assert.equal((await request("/api/whatsapp/status")).body.connected, false);
        assert.equal((await request("/api/whatsapp/logout", "POST")).status, 409);
        finish();
        for (let i = 0; i < 100 && attempts < 2; i++) await new Promise(r => setTimeout(r, 10));
        assert.equal(attempts, 2);
        assert.deepEqual(calls.exits, []);
    } finally {
        finish();
        releaseRetry();
        await stopping;
    }
    for (let i = 0; i < 100 && calls.exits.length === 0; i++) await new Promise(r => setTimeout(r, 10));
    assert.deepEqual(calls.exits, [0]);
});

test("legacy shutdown drains an active group read and rejects overlapping logout", async t => {
    let finish, entered, destroys = 0;
    const reading = new Promise(resolve => { finish = resolve; });
    const started = new Promise(resolve => { entered = resolve; });
    const { request, events, legacyClient } = await setup(t, {}, {
        getChats: async () => { entered(); return await reading; },
        destroy: async () => { destroys++; }
    });
    legacyClient.emit("ready");
    const pending = request("/api/whatsapp/groups");
    await started;
    const stopping = events.get("SIGTERM")();
    try {
        assert.equal((await request("/api/whatsapp/logout", "POST")).status, 409);
        assert.equal((await request("/api/whatsapp/groups")).status, 503);
        assert.equal(destroys, 0);
    } finally {
        finish([]);
        await pending;
        await stopping;
    }
    assert.equal(destroys, 1);
});
