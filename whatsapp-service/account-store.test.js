const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");

const { AccountStore } = require("./account-store");
const { AccountRegistry } = require("./account-registry");

function setup(t) {
    const directory = fs.mkdtempSync(
        path.join(os.tmpdir(), "ibv-accounts-")
    );

    t.after(() => {
        fs.rmSync(directory, {
            recursive: true,
            force: true
        });
    });

    return new AccountStore(
        path.join(directory, "accounts.json")
    );
}

test("loads empty storage on first use", t => {
    const store = setup(t);

    assert.deepEqual(store.load(), {
        version: 1,
        accounts: [],
        activeAccountId: null
    });
});

test("preserves accounts after restart", t => {
    const store = setup(t);
    const registry = new AccountRegistry();

    const first = registry.create("Primary");
    const second = registry.create("Secondary");

    store.save({
        version: 1,
        accounts: [first, second],
        activeAccountId: second.id
    });

    const restored = new AccountStore(
        store.filePath
    ).load();

    assert.equal(restored.accounts.length, 2);
    assert.equal(restored.accounts[0].id, first.id);
    assert.equal(
        restored.accounts[1].clientId,
        second.clientId
    );
    assert.equal(restored.activeAccountId, second.id);
});

test("does not persist authentication state", t => {
    const store = setup(t);
    const registry = new AccountRegistry();
    const account = registry.create("Primary");

    account.connected = true;
    account.authenticated = true;
    account.qrDataUrl = "temporary-value";

    store.save({
        version: 1,
        accounts: [account],
        activeAccountId: account.id
    });

    const saved = store.load().accounts[0];

    assert.equal(saved.connected, undefined);
    assert.equal(saved.authenticated, undefined);
    assert.equal(saved.qrDataUrl, undefined);
});

test("rejects duplicate account identifiers", t => {
    const store = setup(t);
    const registry = new AccountRegistry();
    const account = registry.create("Primary");

    assert.throws(() => store.save({
        version: 1,
        accounts: [account, account],
        activeAccountId: null
    }));
});

test("rejects unknown active account", t => {
    const store = setup(t);

    assert.throws(() => store.save({
        version: 1,
        accounts: [],
        activeAccountId: "unknown"
    }));
});

test("rejects unsafe session identifiers", t => {
    const store = setup(t);
    const registry = new AccountRegistry();
    const account = registry.create("Primary");

    account.clientId = "../../invalid";

    assert.throws(() => store.save({
        version: 1,
        accounts: [account],
        activeAccountId: null
    }));
});

test("rejects corrupted storage", t => {
    const store = setup(t);

    fs.writeFileSync(store.filePath, "invalid-json");

    assert.throws(() => store.load());

    assert.equal(
        fs.readFileSync(store.filePath, "utf8"),
        "invalid-json"
    );
});

test("updates saved account selection", t => {
    const store = setup(t);
    const registry = new AccountRegistry();

    const first = registry.create("Primary");
    const second = registry.create("Secondary");

    const accounts = [first, second];

    store.save({
        version: 1,
        accounts,
        activeAccountId: first.id
    });

    store.save({
        version: 1,
        accounts,
        activeAccountId: second.id
    });

    assert.equal(
        store.load().activeAccountId,
        second.id
    );
});

test("rejects malformed or duplicate stored permissions without replacing file", t => {
    const store = setup(t);
    const account = new AccountRegistry().create("A");
    for (const groups of [null, {}, "123@g.us", ["123@c.us"], ["123@g.us", "123@g.us"], ["123@g.us\n"], Array.from({length: 1001}, (_, i) => `${i}@g.us`)]) {
        const data = { version: 1, accounts: [{ ...account, approvedGroups: groups }], activeAccountId: null };
        const raw = JSON.stringify(data);
        fs.writeFileSync(store.filePath, raw);
        assert.throws(() => store.load(), /Invalid stored group permissions/);
        assert.throws(() => store.save(data), /Invalid stored group permissions/);
        assert.equal(fs.readFileSync(store.filePath, "utf8"), raw);
    }
});
