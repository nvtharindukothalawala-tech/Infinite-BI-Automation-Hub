const test = require("node:test");
const assert = require("node:assert/strict");
const { EventEmitter } = require("node:events");

const {
    AccountRegistry
} = require("./account-registry");

const {
    WhatsAppClientManager
} = require("./whatsapp-client-manager");

class FakeClient extends EventEmitter {
    constructor(account) {
        super();

        this.account = account;
        this.initialized = false;
        this.destroyed = false;
        this.failInitialize = false;
        this.failDestroy = false;
    }

    async initialize() {
        if (this.failInitialize) {
            throw new Error("Initialization failed.");
        }

        this.initialized = true;
    }

    async destroy() {
        if (this.failDestroy) {
            throw new Error("Destroy failed.");
        }

        this.destroyed = true;
    }
}

function setup() {
    const registry = new AccountRegistry();

    const first = registry.create("Primary");
    const second = registry.create("Secondary");

    const clients = new Map();

    const manager = new WhatsAppClientManager(
        registry,
        account => {
            const client = new FakeClient(account);

            clients.set(account.id, client);

            return client;
        }
    );

    return {
        manager,
        first,
        second,
        clients
    };
}

test("accounts initially disconnected", () => {
    const { manager, first } = setup();

    assert.equal(
        manager.getStatus(first.id).status,
        "disconnected"
    );

    assert.equal(manager.list().length, 2);
});

test("creates independent account clients", async () => {
    const { manager, first, second, clients } = setup();

    await manager.connect(first.id);
    await manager.connect(second.id);

    assert.notEqual(
        clients.get(first.id),
        clients.get(second.id)
    );

    assert.notEqual(
        clients.get(first.id).account.clientId,
        clients.get(second.id).account.clientId
    );
});

test("handles QR authentication lifecycle", async () => {
    const { manager, first, clients } = setup();

    await manager.connect(first.id);

    const client = clients.get(first.id);

    client.emit("qr", "fictional-qr");

    assert.equal(
        manager.getStatus(first.id).status,
        "qr_ready"
    );

    assert.equal(
        manager.getQR(first.id),
        "fictional-qr"
    );

    client.emit("authenticated");

    assert.equal(manager.getQR(first.id), null);
    assert.equal(
        manager.getStatus(first.id).connected,
        false
    );

    client.emit("ready");

    assert.equal(
        manager.getStatus(first.id).connected,
        true
    );
});

test("authentication remains account specific", async () => {
    const { manager, first, second, clients } = setup();

    await manager.connect(first.id);
    await manager.connect(second.id);

    clients.get(first.id).emit("ready");

    assert.equal(
        manager.getStatus(first.id).connected,
        true
    );

    assert.equal(
        manager.getStatus(second.id).connected,
        false
    );
});

test("rejects duplicate client connection", async () => {
    const { manager, first } = setup();

    await manager.connect(first.id);

    await assert.rejects(
        manager.connect(first.id),
        /already has a client session/
    );
});

test("clears state after authentication failure", async () => {
    const { manager, first, clients } = setup();

    await manager.connect(first.id);

    const client = clients.get(first.id);

    client.emit("qr", "fictional-qr");
    client.emit("auth_failure");

    const status = manager.getStatus(first.id);

    assert.equal(status.status, "auth_failure");
    assert.equal(status.authenticated, false);
    assert.equal(manager.getQR(first.id), null);
});

test("disconnects only the selected account", async () => {
    const { manager, first, second, clients } = setup();

    await manager.connect(first.id);
    await manager.connect(second.id);

    clients.get(first.id).emit("ready");
    clients.get(second.id).emit("ready");

    await manager.disconnect(first.id);

    assert.equal(clients.get(first.id).destroyed, true);

    assert.equal(
        manager.getStatus(first.id).connected,
        false
    );

    assert.equal(
        manager.getStatus(second.id).connected,
        true
    );
});

test("reconnects with the same session identity", async () => {
    const { manager, first, clients } = setup();

    await manager.connect(first.id);

    const oldClient = clients.get(first.id);

    await manager.reconnect(first.id);

    const newClient = clients.get(first.id);

    assert.equal(oldClient.destroyed, true);
    assert.notEqual(oldClient, newClient);

    assert.equal(
        oldClient.account.clientId,
        newClient.account.clientId
    );
});

test("ignores events from replaced clients", async () => {
    const { manager, first, clients } = setup();

    await manager.connect(first.id);

    const oldClient = clients.get(first.id);

    await manager.reconnect(first.id);

    oldClient.emit("ready");
    oldClient.emit("qr", "stale-qr");

    assert.equal(
        manager.getStatus(first.id).connected,
        false
    );

    assert.equal(manager.getQR(first.id), null);
});

test("rejects unknown account connections", async () => {
    const { manager } = setup();

    await assert.rejects(
        manager.connect("unknown"),
        /Account not found/
    );
});

test("blocks reconnect when client cleanup fails", async () => {
    const { manager, first, clients } = setup();

    await manager.connect(first.id);

    const client = clients.get(first.id);
    client.failDestroy = true;

    await assert.rejects(
        manager.reconnect(first.id),
        /Destroy failed/
    );

    assert.equal(clients.get(first.id), client);

    assert.equal(
        manager.getStatus(first.id).status,
        "error"
    );

    await assert.rejects(
        manager.connect(first.id),
        /already has a client session/
    );
});

test("handles initialization failure safely", async () => {
    const registry = new AccountRegistry();
    const account = registry.create("Primary");

    const manager = new WhatsAppClientManager(
        registry,
        item => {
            const client = new FakeClient(item);
            client.failInitialize = true;
            return client;
        }
    );

    await assert.rejects(
        manager.connect(account.id),
        /Initialization failed/
    );

    assert.equal(
        manager.getStatus(account.id).status,
        "error"
    );

    assert.equal(
        manager.getStatus(account.id).connected,
        false
    );
});

test("rejects invalid initialization timeout", () => {
    const registry = new AccountRegistry();

    assert.throws(
        () => new WhatsAppClientManager(
            registry,
            () => {},
            { initializeTimeoutMs: 0 }
        ),
        /Invalid initialization timeout/
    );
});

test("initialization timeout blocks duplicate sessions", async () => {
    const registry = new AccountRegistry();
    const account = registry.create("Primary");
    const client = new FakeClient(account);

    let finish;

    client.initialize = () => new Promise(resolve => {
        finish = resolve;
    });

    const manager = new WhatsAppClientManager(
        registry,
        () => client,
        { initializeTimeoutMs: 20 }
    );

    await assert.rejects(
        manager.connect(account.id),
        /initialization timed out/
    );

    assert.equal(
        manager.getStatus(account.id).status,
        "error"
    );

    assert.equal(
        manager.getStatus(account.id).initializing,
        true
    );

    await assert.rejects(
        manager.connect(account.id),
        /already has a client session/
    );

    await assert.rejects(
        manager.disconnect(account.id),
        /operation already in progress/
    );

    client.emit("qr", "expired-qr");
    client.emit("ready");

    assert.equal(manager.getQR(account.id), null);
    assert.equal(
        manager.getStatus(account.id).connected,
        false
    );

    finish();

    await new Promise(resolve => setImmediate(resolve));

    assert.equal(
        manager.getStatus(account.id).initializing,
        false
    );

    await manager.disconnect(account.id);

    assert.equal(client.destroyed, true);
});

test("ignores QR events after authentication", async () => {
    const { manager, first, clients } = setup();

    await manager.connect(first.id);

    const client = clients.get(first.id);

    client.emit("authenticated");
    client.emit("qr", "outdated-qr");

    assert.equal(manager.getQR(first.id), null);

    assert.equal(
        manager.getStatus(first.id).authenticated,
        true
    );

    client.emit("ready");
    client.emit("qr", "another-outdated-qr");

    assert.equal(
        manager.getStatus(first.id).connected,
        true
    );
});

test("blocks overlapping initialization operations", async () => {
    const registry = new AccountRegistry();
    const account = registry.create("Primary");
    const client = new FakeClient(account);

    let finish;

    client.initialize = () => new Promise(resolve => {
        finish = resolve;
    });

    const manager = new WhatsAppClientManager(
        registry,
        () => client
    );

    const connecting = manager.connect(account.id);

    await assert.rejects(
        manager.connect(account.id),
        /already has a client session/
    );

    await assert.rejects(
        manager.disconnect(account.id),
        /operation already in progress/
    );

    finish();

    await connecting;
    await manager.disconnect(account.id);
});

test("shutdown closes all initialized clients", async () => {
    const { manager, first, second, clients } = setup();

    await manager.connect(first.id);
    await manager.connect(second.id);

    const result = await manager.shutdown();

    assert.equal(result.completed, true);
    assert.deepEqual(result.failedAccountIds, []);

    assert.equal(clients.get(first.id).destroyed, true);
    assert.equal(clients.get(second.id).destroyed, true);
});

test("shutdown prevents new connections", async () => {
    const { manager, first } = setup();

    await manager.shutdown();

    await assert.rejects(
        manager.connect(first.id),
        /manager is shutting down/
    );

    await assert.rejects(
        manager.reconnect(first.id),
        /manager is shutting down/
    );
});

test("shutdown reports failed client cleanup", async () => {
    const { manager, first, second, clients } = setup();

    await manager.connect(first.id);
    await manager.connect(second.id);

    clients.get(first.id).failDestroy = true;

    const result = await manager.shutdown();

    assert.equal(result.completed, false);
    assert.deepEqual(result.failedAccountIds, [first.id]);
    assert.equal(clients.get(second.id).destroyed, true);

    clients.get(first.id).failDestroy = false;

    const retry = await manager.shutdown();

    assert.equal(retry.completed, true);
});


test("shutdown hides pending QR and ignores late readiness until initialization settles", async () => {
    const registry = new AccountRegistry();
    const account = registry.create("Pending");
    const client = new FakeClient(account);
    let finish;
    client.initialize = () => new Promise(resolve => { finish = resolve; });
    const manager = new WhatsAppClientManager(registry, () => client);
    const connecting = manager.connect(account.id);
    await Promise.resolve();
    client.emit("qr", "pending-qr");
    assert.equal(manager.getQR(account.id), "pending-qr");
    const result = await manager.shutdown();
    assert.equal(result.completed, false);
    assert.deepEqual(result.failedAccountIds, [account.id]);
    assert.equal(manager.getQR(account.id), null);
    client.emit("ready");
    client.emit("qr", "late-qr");
    assert.equal(manager.getStatus(account.id).connected, false);
    assert.equal(manager.getQR(account.id), null);
    assert.equal(client.destroyed, false);
    finish();
    await connecting;
    assert.equal((await manager.shutdown()).completed, true);
    assert.equal(client.destroyed, true);
});

test("group retrieval is account specific and excludes private chat data", async () => {
    const { manager, first, second, clients } = setup();
    await manager.connect(first.id);
    await manager.connect(second.id);
    for (const account of [first, second]) clients.get(account.id).emit("ready");
    clients.get(first.id).getChats = async () => [
        { isGroup: false, id: { _serialized: "123@c.us" }, name: "Private" },
        { isGroup: true, id: { _serialized: "123@g.us" }, name: "Zeta", participants: ["private"] },
        { isGroup: true, id: { _serialized: "456-789@g.us" }, name: "Alpha" }
    ];
    clients.get(second.id).getChats = async () => [
        { isGroup: true, id: { _serialized: "999@g.us" }, name: "Other" }
    ];
    assert.deepEqual(await manager.listGroups(first.id), [
        { id: "456-789@g.us", name: "Alpha" }, { id: "123@g.us", name: "Zeta" }
    ]);
    assert.deepEqual(await manager.listGroups(second.id), [{ id: "999@g.us", name: "Other" }]);
});

test("group retrieval requires a ready account", async () => {
    const { manager, first, clients } = setup();
    await assert.rejects(manager.listGroups(first.id), /not ready/);
    await assert.rejects(manager.listGroups("unknown"), /Account not found/);
    await manager.connect(first.id);
    clients.get(first.id).emit("authenticated");
    await assert.rejects(manager.listGroups(first.id), /not ready/);
});

test("group reads block same-account cleanup but not other accounts", async () => {
    const { manager, first, second, clients } = setup();
    await manager.connect(first.id);
    await manager.connect(second.id);
    clients.get(first.id).emit("ready");
    let finish;
    clients.get(first.id).getChats = () => new Promise(resolve => { finish = resolve; });
    const pending = manager.listGroups(first.id);
    await assert.rejects(manager.listGroups(first.id), /already in progress/);
    await assert.rejects(manager.disconnect(first.id), /already in progress/);
    await assert.rejects(manager.reconnect(first.id), /already in progress/);
    await manager.disconnect(second.id);
    finish([]);
    assert.deepEqual(await pending, []);
    await manager.disconnect(first.id);
});

test("group reads discard results after disconnection or shutdown", async () => {
    for (const shutdown of [false, true]) {
        const { manager, first, clients } = setup();
        await manager.connect(first.id);
        const client = clients.get(first.id);
        client.emit("ready");
        let finish;
        client.getChats = () => new Promise(resolve => { finish = resolve; });
        const pending = manager.listGroups(first.id);
        if (shutdown) assert.equal((await manager.shutdown()).completed, false);
        else client.emit("disconnected");
        finish([{ isGroup: true, id: { _serialized: "123@g.us" }, name: "Old" }]);
        await assert.rejects(pending, /groups unavailable/);
        if (shutdown) assert.equal((await manager.shutdown()).completed, true);
    }
});

test("invalid group lists fail closed and errors do not expose private data", async () => {
    const { manager, first, clients } = setup();
    await manager.connect(first.id);
    const client = clients.get(first.id);
    client.emit("ready");
    const group = { isGroup: true, id: { _serialized: "123@g.us" }, name: "Test" };
    for (const value of [null, [group, group], [{ ...group, id: { _serialized: "private@c.us" } }], [{ ...group, name: "x".repeat(257) }]]) {
        client.getChats = async () => value;
        await assert.rejects(manager.listGroups(first.id), /^Error: Account groups unavailable\.$/);
    }
    client.getChats = async () => { throw new Error("private secret"); };
    await assert.rejects(manager.listGroups(first.id), /^Error: Account groups unavailable\.$/);
    client.getChats = async () => [];
    assert.deepEqual(await manager.listGroups(first.id), []);
});
