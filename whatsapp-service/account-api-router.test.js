"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const express = require("express");
const { EventEmitter } = require("node:events");

const { AccountManager } = require("./account-manager");
const {
    WhatsAppClientManager
} = require("./whatsapp-client-manager");
const {
    createAccountApiRouter
} = require("./account-api-router");

const TOKEN = "0123456789abcdef0123456789abcdef";
const BASE_PATH = "/api/whatsapp/accounts";

class FakeClient extends EventEmitter {
    async initialize() {
        this.initialized = true;
    }

    async destroy() {
        this.destroyed = true;
    }
}

async function setup(t, renderQR) {
    const directory = fs.mkdtempSync(
        path.join(os.tmpdir(), "ibv-api-")
    );

    const accountManager = new AccountManager(
        path.join(directory, "accounts.json")
    );

    const clients = new Map();

    const clientManager = new WhatsAppClientManager(
        accountManager,
        account => {
            const client = new FakeClient();
            clients.set(account.id, client);
            return client;
        }
    );

    const app = express();

    app.disable("x-powered-by");
    app.use(express.json({ limit: "16kb" }));

    app.use(
        BASE_PATH,
        createAccountApiRouter({
            accountManager,
            clientManager,
            token: TOKEN,
            renderQR
        })
    );

    const server = await new Promise(resolve => {
        const instance = app.listen(
            0,
            "127.0.0.1",
            () => resolve(instance)
        );
    });

    t.after(async () => {
        server.closeAllConnections();

        await new Promise((resolve, reject) => {
            server.close(error =>
                error ? reject(error) : resolve()
            );
        });

        fs.rmSync(directory, {
            recursive: true,
            force: true
        });
    });

    const origin = `http://127.0.0.1:${server.address().port}`;

    async function request(
        method,
        route = "",
        body,
        providedToken = TOKEN
    ) {
        const headers = {};

        if (providedToken !== null) {
            headers["X-WhatsApp-Token"] = providedToken;
        }

        if (body !== undefined) {
            headers["Content-Type"] = "application/json";
        }

        const response = await fetch(
            origin + BASE_PATH + route,
            {
                method,
                headers,
                body: body === undefined
                    ? undefined
                    : JSON.stringify(body)
            }
        );

        return {
            status: response.status,
            cacheControl: response.headers.get("cache-control"),
            body: await response.json()
        };
    }

    return {
        request,
        accountManager,
        clientManager,
        clients
    };
}

test("rejects unauthorized account listing", async t => {
    const { request } = await setup(t);

    const result = await request("GET", "", undefined, null);

    assert.equal(result.status, 401);
    assert.equal(result.body.error, "Unauthorized");
});

test("rejects an incorrect API token", async t => {
    const { request } = await setup(t);

    const result = await request(
        "GET",
        "",
        undefined,
        "incorrect"
    );

    assert.equal(result.status, 401);
});

test("lists registered accounts securely", async t => {
    const { request } = await setup(t);

    const result = await request("GET");

    assert.equal(result.status, 200);
    assert.deepEqual(result.body.accounts, []);
    assert.equal(result.body.activeAccountId, null);
    assert.equal(result.cacheControl, "no-store");
});

test("creates and persists an account", async t => {
    const { request, accountManager } = await setup(t);

    const created = await request(
        "POST",
        "",
        { label: "Primary" }
    );

    assert.equal(created.status, 201);
    assert.equal(created.body.account.label, "Primary");

    assert.equal(
        accountManager.list().length,
        1
    );

    const listed = await request("GET");

    assert.equal(listed.body.accounts.length, 1);
    assert.equal(
        listed.body.accounts[0].label,
        "Primary"
    );
});

test("rejects invalid account labels", async t => {
    const { request } = await setup(t);

    const result = await request(
        "POST",
        "",
        { label: " " }
    );

    assert.equal(result.status, 400);
});

test("selects the active account", async t => {
    const { request } = await setup(t);

    const created = await request(
        "POST",
        "",
        { label: "Primary" }
    );

    const id = created.body.account.id;

    const selected = await request(
        "POST",
        `/${id}/select`
    );

    assert.equal(selected.status, 200);

    const listed = await request("GET");

    assert.equal(listed.body.activeAccountId, id);
});

test("connects an account and exposes status", async t => {
    const { request } = await setup(t);

    const created = await request(
        "POST",
        "",
        { label: "Primary" }
    );

    const id = created.body.account.id;

    const connected = await request(
        "POST",
        `/${id}/connect`
    );

    assert.equal(connected.status, 200);

    const status = await request(
        "GET",
        `/${id}/status`
    );

    assert.equal(status.status, 200);
    assert.equal(
        status.body.account.status,
        "initializing"
    );
});

test("protects QR data with authentication", async t => {
    const { request, clients } = await setup(t);

    const created = await request(
        "POST",
        "",
        { label: "Primary" }
    );

    const id = created.body.account.id;

    await request("POST", `/${id}/connect`);

    clients.get(id).emit("qr", "test-qr-not-real");

    const unauthorized = await request(
        "GET",
        `/${id}/qr`,
        undefined,
        null
    );

    assert.equal(unauthorized.status, 401);

    const authorized = await request(
        "GET",
        `/${id}/qr`
    );

    assert.equal(authorized.status, 200);
    assert.equal(authorized.body.qrAvailable, true);
    assert.equal(authorized.body.qr, "test-qr-not-real");
    assert.equal(authorized.cacheControl, "no-store");
});

test("keeps account QR codes independent", async t => {
    const { request, clients } = await setup(t);

    const first = (
        await request("POST", "", { label: "First" })
    ).body.account.id;

    const second = (
        await request("POST", "", { label: "Second" })
    ).body.account.id;

    await request("POST", `/${first}/connect`);
    await request("POST", `/${second}/connect`);

    clients.get(first).emit("qr", "first-qr");

    const firstQR = await request(
        "GET",
        `/${first}/qr`
    );

    const secondQR = await request(
        "GET",
        `/${second}/qr`
    );

    assert.equal(firstQR.body.qr, "first-qr");
    assert.equal(secondQR.body.qr, null);
});

test("rejects duplicate account connections", async t => {
    const { request } = await setup(t);

    const created = await request(
        "POST",
        "",
        { label: "Primary" }
    );

    const id = created.body.account.id;

    await request("POST", `/${id}/connect`);

    const duplicate = await request(
        "POST",
        `/${id}/connect`
    );

    assert.equal(duplicate.status, 409);
    assert.equal(
        duplicate.body.error,
        "Account operation conflict"
    );
});

test("disconnects and reconnects an account", async t => {
    const { request } = await setup(t);

    const created = await request(
        "POST",
        "",
        { label: "Primary" }
    );

    const id = created.body.account.id;

    await request("POST", `/${id}/connect`);

    const disconnected = await request(
        "POST",
        `/${id}/disconnect`
    );

    assert.equal(disconnected.status, 200);
    assert.equal(
        disconnected.body.account.status,
        "disconnected"
    );

    const reconnected = await request(
        "POST",
        `/${id}/reconnect`
    );

    assert.equal(reconnected.status, 200);
});

test("rejects unknown and malformed accounts", async t => {
    const { request } = await setup(t);

    const malformed = await request(
        "GET",
        "/invalid-id/status"
    );

    assert.equal(malformed.status, 400);

    const unknown = await request(
        "GET",
        "/123e4567-e89b-42d3-a456-426614174000/status"
    );

    assert.equal(unknown.status, 404);
});


test("rejects unauthorized access to every account endpoint", async t => {
    const { request, clients } = await setup(t);

    const first = (
        await request("POST", "", { label: "Primary" })
    ).body.account.id;

    const second = (
        await request("POST", "", { label: "Secondary" })
    ).body.account.id;

    await request("POST", `/${first}/select`);
    await request("POST", `/${first}/connect`);

    const originalClient = clients.get(first);
    originalClient.emit("qr", "private-test-qr");

    const before = await request("GET");

    const routes = [
        ["GET", "", undefined],
        ["POST", "", { label: "Unauthorized" }],
        ["POST", `/${second}/select`, undefined],
        ["GET", `/${first}/status`, undefined],
        ["GET", `/${first}/qr`, undefined],
        ["GET", `/${first}/qr-image`, undefined],
        ["GET", `/${first}/groups`, undefined],
        ["POST", `/${first}/groups/approve`, { groupId: "123@g.us" }],
        ["POST", `/${first}/groups/revoke`, { groupId: "123@g.us" }],
        ["POST", `/${second}/connect`, undefined],
        ["POST", `/${first}/disconnect`, undefined],
        ["POST", `/${first}/reconnect`, undefined]
    ];

    for (const token of [null, "incorrect-token"]) {
        for (const [method, route, body] of routes) {
            const result = await request(
                method,
                route,
                body,
                token
            );

            assert.equal(
                result.status,
                401,
                `${method} ${route} must reject unauthorized access`
            );

            assert.deepEqual(result.body, {
                error: "Unauthorized"
            });
        }
    }

    const after = await request("GET");

    assert.deepEqual(after.body, before.body);
    assert.equal(after.body.accounts.length, 2);
    assert.equal(after.body.activeAccountId, first);
    assert.equal(clients.get(first), originalClient);
    assert.equal(clients.has(second), false);
    assert.equal(Boolean(originalClient.destroyed), false);

    const qr = await request("GET", `/${first}/qr`);

    assert.equal(qr.body.qr, "private-test-qr");
});

test("does not expose private session information in account status", async t => {
    const { request, clients } = await setup(t);

    const created = await request(
        "POST",
        "",
        { label: "Primary" }
    );

    const id = created.body.account.id;

    await request("POST", `/${id}/connect`);

    clients.get(id).emit("qr", "sensitive-test-qr");

    const expectedKeys = [
        "id",
        "label",
        "status",
        "connected",
        "authenticated",
        "qrReady",
        "initializing"
    ].sort();

    const status = await request("GET", `/${id}/status`);
    const listed = await request("GET");

    assert.equal(status.status, 200);
    assert.equal(listed.status, 200);

    assert.deepEqual(
        Object.keys(status.body.account).sort(),
        expectedKeys
    );

    assert.deepEqual(
        Object.keys(listed.body.accounts[0]).sort(),
        expectedKeys
    );

    assert.equal(status.body.account.qrReady, true);

    for (const result of [status, listed]) {
        const serialized = JSON.stringify(result.body);

        assert.equal(
            serialized.includes("sensitive-test-qr"),
            false
        );

        assert.equal(
            serialized.includes(TOKEN),
            false
        );

        assert.equal(result.cacheControl, "no-store");
    }
});

test("prevents stale QR exposure across authentication and reconnect", async t => {
    const { request, clients } = await setup(t);

    const created = await request(
        "POST",
        "",
        { label: "Primary" }
    );

    const id = created.body.account.id;

    await request("POST", `/${id}/connect`);

    const oldClient = clients.get(id);

    oldClient.emit("qr", "original-test-qr");

    const initial = await request("GET", `/${id}/qr`);

    assert.equal(initial.body.qr, "original-test-qr");

    oldClient.emit("authenticated");
    oldClient.emit("qr", "outdated-test-qr");

    const authenticated = await request(
        "GET",
        `/${id}/qr`
    );

    assert.equal(authenticated.body.qrAvailable, false);
    assert.equal(authenticated.body.qr, null);

    const disconnected = await request(
        "POST",
        `/${id}/disconnect`
    );

    assert.equal(disconnected.status, 200);

    const disconnectedQR = await request(
        "GET",
        `/${id}/qr`
    );

    assert.equal(disconnectedQR.body.qr, null);

    const reconnected = await request(
        "POST",
        `/${id}/reconnect`
    );

    assert.equal(reconnected.status, 200);

    const newClient = clients.get(id);

    assert.notEqual(newClient, oldClient);

    oldClient.emit("qr", "stale-client-qr");

    const stale = await request("GET", `/${id}/qr`);

    assert.equal(stale.body.qrAvailable, false);
    assert.equal(stale.body.qr, null);

    newClient.emit("qr", "new-client-qr");

    const fresh = await request("GET", `/${id}/qr`);

    assert.equal(fresh.body.qrAvailable, true);
    assert.equal(fresh.body.qr, "new-client-qr");
});


test("renders protected account-specific PNG QR images", async t => {
    const { request, clients } = await setup(t);
    const first = (await request("POST", "", { label: "First" })).body.account.id;
    const second = (await request("POST", "", { label: "Second" })).body.account.id;
    await request("POST", `/${first}/connect`);
    await request("POST", `/${second}/connect`);
    assert.deepEqual((await request("GET", `/${first}/qr-image`)).body,
        { id: first, qrAvailable: false, image: null });
    clients.get(first).emit("qr", "fictional-first-qr");
    clients.get(second).emit("qr", "fictional-second-qr");
    const a = await request("GET", `/${first}/qr-image`);
    const b = await request("GET", `/${second}/qr-image`);
    assert.equal(a.status, 200);
    assert.equal(b.status, 200);
    assert.equal(a.cacheControl, "no-store");
    assert.equal(a.body.id, first);
    assert.equal(b.body.id, second);
    assert.equal(a.body.qrAvailable, true);
    assert.match(a.body.image, /^data:image\/png;base64,iVBORw0KGgo/);
    assert.notEqual(a.body.image, b.body.image);
    assert.deepEqual(Object.keys(a.body).sort(), ["id", "image", "qrAvailable"]);
    clients.get(first).emit("authenticated");
    assert.deepEqual((await request("GET", `/${first}/qr-image`)).body,
        { id: first, qrAvailable: false, image: null });
});

for (const change of ["rotation", "same value rotation", "authentication", "reconnect", "shutdown"]) {
    test(`discards image when QR changes during rendering: ${change}`, async t => {
        let release, started;
        const rendering = new Promise(resolve => { started = resolve; });
        const { request, clients, clientManager } = await setup(t, () => {
            started();
            return new Promise(resolve => { release = resolve; });
        });
        const id = (await request("POST", "", { label: "Primary" })).body.account.id;
        await request("POST", `/${id}/connect`);
        const client = clients.get(id);
        client.emit("qr", "fictional-original");
        const pending = request("GET", `/${id}/qr-image`);
        await rendering;
        try {
            if (change === "rotation") client.emit("qr", "fictional-new");
            if (change === "same value rotation") client.emit("qr", "fictional-original");
            if (change === "authentication") client.emit("authenticated");
            if (change === "reconnect") {
                await clientManager.reconnect(id);
                clients.get(id).emit("qr", "fictional-original");
            }
            if (change === "shutdown") await clientManager.shutdown();
        } finally {
            release("data:image/png;base64,iVBORw0KGgo=");
        }
        const result = await pending;
        assert.equal(result.status, 200);
        assert.deepEqual(result.body, { id, qrAvailable: false, image: null });
    });
}

test("QR render failure does not expose authentication data", async t => {
    const { request, clients } = await setup(t, async () => { throw new Error("fictional-secret"); });
    const id = (await request("POST", "", { label: "Primary" })).body.account.id;
    await request("POST", `/${id}/connect`);
    clients.get(id).emit("qr", "fictional-secret");
    const result = await request("GET", `/${id}/qr-image`);
    assert.equal(result.status, 503);
    assert.deepEqual(result.body, { error: "QR image unavailable" });
});

async function groupFixture(t) {
    const fixture = await setup(t);
    const { request, clients } = fixture;
    const a = (await request("POST", "", { label: "A" })).body.account.id;
    const b = (await request("POST", "", { label: "B" })).body.account.id;
    for (const id of [a, b]) {
        await request("POST", `/${id}/connect`);
        clients.get(id).emit("ready");
    }
    clients.get(a).getChats = async () => [{ isGroup: true, id: { _serialized: "123@g.us" }, name: "Sales", participants: ["private"] }];
    clients.get(b).getChats = async () => [{ isGroup: true, id: { _serialized: "456@g.us" }, name: "Other" }];
    return { ...fixture, a, b };
}

test("group endpoints isolate accounts, verify membership and expose only public group data", async t => {
    const { request, accountManager, a, b } = await groupFixture(t);
    const body = { groupId: "123@g.us" };
    assert.equal((await request("POST", `/${b}/groups/approve`, body)).status, 403);
    for (let i = 0; i < 2; i++) {
        const result = await request("POST", `/${a}/groups/approve`, body);
        assert.equal(result.status, 200);
        assert.deepEqual(result.body, { id: a, groupId: body.groupId, approved: true });
    }
    const result = await request("GET", `/${a}/groups`);
    assert.equal(result.status, 200);
    assert.equal(result.cacheControl, "no-store");
    assert.deepEqual(result.body, { id: a, groups: [{ id: body.groupId, name: "Sales", approved: true }], approvedGroupIds: [body.groupId] });
    assert.deepEqual(accountManager.get(b).approvedGroups, []);
    assert.deepEqual((await request("GET", `/${b}/groups`)).body.groups, [{ id: "456@g.us", name: "Other", approved: false }]);
});

test("revocation works for missing groups and disconnected accounts", async t => {
    const { request, clients, accountManager, a } = await groupFixture(t);
    const body = { groupId: "123@g.us" };
    assert.equal((await request("POST", `/${a}/groups/approve`, body)).status, 200);
    clients.get(a).getChats = async () => [];
    assert.deepEqual((await request("GET", `/${a}/groups`)).body, { id: a, groups: [], approvedGroupIds: [body.groupId] });
    assert.equal((await request("POST", `/${a}/disconnect`)).status, 200);
    assert.equal((await request("GET", `/${a}/groups`)).status, 503);
    assert.equal((await request("POST", `/${a}/groups/approve`, body)).status, 503);
    for (let i = 0; i < 2; i++) {
        const result = await request("POST", `/${a}/groups/revoke`, body);
        assert.equal(result.status, 200);
        assert.deepEqual(result.body, { id: a, groupId: body.groupId, approved: false });
    }
    assert.deepEqual(accountManager.get(a).approvedGroups, []);
});

test("group endpoints reject malformed account and group requests", async t => {
    const { request, a, accountManager } = await groupFixture(t);
    for (const action of ["approve", "revoke"]) {
        for (const body of [{}, { groupId: "123@c.us" }, { groupId: "123@g.us\n" }, { groupId: "123@g.us", approved: true }, []]) {
            assert.equal((await request("POST", `/${a}/groups/${action}`, body)).status, 400);
        }
        assert.equal((await request("POST", `/invalid/groups/${action}`, { groupId: "123@g.us" })).status, 400);
        assert.equal((await request("POST", `/01234567-89ab-4cde-8123-456789abcdef/groups/${action}`, { groupId: "123@g.us" })).status, 404);
    }
    assert.deepEqual(accountManager.get(a).approvedGroups, []);
});

test("pending group approval blocks overlapping same-account permission mutations", async t => {
    const { request, clients, a, b } = await groupFixture(t);
    let release, started;
    const reading = new Promise(resolve => { started = resolve; });
    clients.get(a).getChats = () => new Promise(resolve => { release = resolve; started(); });
    const body = { groupId: "123@g.us" };
    const pending = request("POST", `/${a}/groups/approve`, body);
    await reading;
    try {
        assert.equal((await request("POST", `/${a}/groups/revoke`, body)).status, 409);
        assert.equal((await request("POST", `/${a}/groups/approve`, body)).status, 409);
        assert.equal((await request("POST", `/${b}/groups/approve`, { groupId: "456@g.us" })).status, 200);
    } finally {
        release([{ isGroup: true, id: { _serialized: body.groupId }, name: "Sales" }]);
    }
    assert.equal((await pending).status, 200);
});

test("failed or stale membership reads do not approve groups or expose errors", async t => {
    const { request, clients, accountManager, a } = await groupFixture(t);
    const body = { groupId: "123@g.us" };
    clients.get(a).getChats = async () => { throw new Error("private browser detail"); };
    assert.deepEqual((await request("POST", `/${a}/groups/approve`, body)).body, { error: "Group permission outcome unverified" });
    clients.get(a).getChats = async () => {
        clients.get(a).emit("disconnected", "private reason");
        return [{ isGroup: true, id: { _serialized: body.groupId }, name: "Sales" }];
    };
    assert.equal((await request("POST", `/${a}/groups/approve`, body)).status, 503);
    assert.deepEqual(accountManager.get(a).approvedGroups, []);
});

test("delivery preparation endpoint is authenticated, account-specific and never sends", async t => {
    const { request, clients, accountManager, a, b } = await groupFixture(t);
    const body = { groupId: "123@g.us" };
    const route = `/${a}/delivery/prepare`;
    assert.equal((await request("POST", route, body, null)).status, 401);
    assert.equal((await request("POST", route, { ...body, approved: true })).status, 400);
    await request("POST", `/${a}/select`);
    assert.equal((await request("POST", route, body)).status, 403);
    assert.equal((await request("POST", `/${a}/groups/approve`, body)).status, 200);
    const result = await request("POST", route, body);
    assert.equal(result.status, 200);
    assert.equal(result.cacheControl, "no-store");
    assert.deepEqual(result.body, { id: a, groupId: body.groupId, eligible: true, deliveryEnabled: false });
    await request("POST", `/${b}/select`);
    assert.equal((await request("POST", route, body)).status, 403);
    await request("POST", `/${a}/select`);
    clients.get(a).getChats = async () => [];
    assert.equal((await request("POST", route, body)).status, 403);
    assert.deepEqual(accountManager.get(a).approvedGroups, [body.groupId]);
});
