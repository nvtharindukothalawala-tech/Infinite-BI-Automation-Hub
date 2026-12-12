const test = require("node:test");
const assert = require("node:assert/strict");

const {
    AccountRegistry
} = require("./account-registry");

test("creates an independent account", () => {
    const registry = new AccountRegistry();
    const account = registry.create("Primary");

    assert.equal(account.label, "Primary");
    assert.equal(account.connected, false);
    assert.equal(account.authenticated, false);
    assert.deepEqual(account.approvedGroups, []);
});

test("accounts have unique session identifiers", () => {
    const registry = new AccountRegistry();

    const first = registry.create("Primary");
    const second = registry.create("Secondary");

    assert.notEqual(first.id, second.id);
    assert.notEqual(first.clientId, second.clientId);
    assert.equal(registry.list().length, 2);
});

test("selects accounts independently", () => {
    const registry = new AccountRegistry();

    const first = registry.create("Primary");
    const second = registry.create("Secondary");

    registry.select(first.id);
    assert.equal(registry.getActive().id, first.id);

    registry.select(second.id);
    assert.equal(registry.getActive().id, second.id);
});

test("rejects unknown accounts", () => {
    const registry = new AccountRegistry();

    assert.throws(
        () => registry.select("unknown"),
        /Account not found/
    );
});

test("rejects invalid account labels", () => {
    const registry = new AccountRegistry();

    assert.throws(() => registry.create(""));
    assert.throws(() => registry.create(null));
    assert.throws(() => registry.create("a".repeat(81)));
});

test("protects internal account state", () => {
    const registry = new AccountRegistry();
    const account = registry.create("Primary");

    account.connected = true;
    account.approvedGroups.push("unauthorized@g.us");

    const stored = registry.get(account.id);

    assert.equal(stored.connected, false);
    assert.deepEqual(stored.approvedGroups, []);
});

test("starts with no active account", () => {
    const registry = new AccountRegistry();

    assert.equal(registry.getActive(), null);
    assert.deepEqual(registry.list(), []);
});

test("group approval is bounded and returned records are independent", () => {
    const registry = new AccountRegistry();
    const a = registry.create("A");
    for (let i = 0; i < 1000; i++) registry.setGroupApproval(a.id, `${i}@g.us`, true);
    assert.throws(() => registry.setGroupApproval(a.id, "1000@g.us", true), /limit/);
    const returned = registry.setGroupApproval(a.id, "0@g.us", true);
    returned.approvedGroups.length = 0;
    assert.equal(registry.get(a.id).approvedGroups.length, 1000);
    registry.setGroupApproval(a.id, "0@g.us", false);
    assert.equal(registry.get(a.id).approvedGroups.length, 999);
});
