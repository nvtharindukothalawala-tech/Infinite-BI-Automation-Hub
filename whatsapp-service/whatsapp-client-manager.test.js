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
