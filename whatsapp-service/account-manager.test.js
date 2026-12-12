const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");

const { AccountManager } = require("./account-manager");
const { AccountStore } = require("./account-store");

function setup(t) {
    const directory = fs.mkdtempSync(
        path.join(os.tmpdir(), "ibv-manager-")
    );

    t.after(() => {
        fs.rmSync(directory, {
            recursive: true,
            force: true
        });
    });

    const filePath = path.join(
        directory,
        "accounts.json"
    );

    return {
        filePath,
        manager: new AccountManager(filePath)
    };
}

test("starts with an empty account manager", t => {
    const { manager } = setup(t);

    assert.deepEqual(manager.list(), []);
    assert.equal(manager.getActive(), null);
});

test("automatically saves new accounts", t => {
    const { manager, filePath } = setup(t);

    const account = manager.create("Primary");

    const saved = new AccountStore(filePath).load();

    assert.equal(saved.accounts.length, 1);
    assert.equal(saved.accounts[0].id, account.id);
    assert.equal(saved.accounts[0].label, "Primary");
});

test("restores account identity after restart", t => {
    const { manager, filePath } = setup(t);

    const account = manager.create("Primary");
    const restored = new AccountManager(filePath);

    assert.equal(
        restored.get(account.id).clientId,
        account.clientId
    );

    assert.equal(restored.list().length, 1);
});

test("restores selected account after restart", t => {
    const { manager, filePath } = setup(t);

    manager.create("Primary");
    const second = manager.create("Secondary");

    manager.select(second.id);

    const restored = new AccountManager(filePath);

    assert.equal(
        restored.getActive().id,
        second.id
    );
});

test("restored accounts require authentication", t => {
    const { manager, filePath } = setup(t);

    const account = manager.create("Primary");

    const restored = new AccountManager(
        filePath
    ).get(account.id);

    assert.equal(restored.connected, false);
    assert.equal(restored.authenticated, false);
    assert.equal(restored.status, "disconnected");
    assert.deepEqual(restored.approvedGroups, []);
});

test("rejects invalid selection without changing storage", t => {
    const { manager, filePath } = setup(t);

    const account = manager.create("Primary");

    manager.select(account.id);

    const before = fs.readFileSync(filePath, "utf8");

    assert.throws(
        () => manager.select("unknown"),
        /Account not found/
    );

    assert.equal(manager.getActive().id, account.id);

    assert.equal(
        fs.readFileSync(filePath, "utf8"),
        before
    );
});

test("failed save does not create an account in memory", t => {
    const { manager, filePath } = setup(t);

    manager.create("Primary");

    fs.rmSync(filePath);
    fs.mkdirSync(filePath);

    assert.throws(
        () => manager.create("Secondary")
    );

    assert.equal(manager.list().length, 1);
    assert.equal(manager.list()[0].label, "Primary");
});

test("failed save does not change selected account", t => {
    const { manager, filePath } = setup(t);

    const first = manager.create("Primary");
    const second = manager.create("Secondary");

    manager.select(first.id);

    fs.rmSync(filePath);
    fs.mkdirSync(filePath);

    assert.throws(
        () => manager.select(second.id)
    );

    assert.equal(manager.getActive().id, first.id);
});

test("rejects corrupted account storage on startup", t => {
    const { filePath } = setup(t);

    fs.writeFileSync(filePath, "invalid-json");

    assert.throws(
        () => new AccountManager(filePath)
    );

    assert.equal(
        fs.readFileSync(filePath, "utf8"),
        "invalid-json"
    );
});

test("returned account data cannot change saved records", t => {
    const { manager, filePath } = setup(t);

    const account = manager.create("Primary");
    const originalId = account.id;

    account.label = "Modified";
    account.authenticated = true;

    assert.equal(
        manager.get(originalId).label,
        "Primary"
    );

    const restored = new AccountManager(filePath);

    assert.equal(
        restored.get(originalId).authenticated,
        false
    );
});

test("group approvals persist independently across restart and selection", t => {
    const { manager, filePath } = setup(t);
    const a = manager.create("A"), b = manager.create("B");
    manager.setGroupApproval(a.id, "123@g.us", true);
    manager.setGroupApproval(a.id, "123@g.us", true);
    manager.setGroupApproval(b.id, "456-789@g.us", true);
    manager.select(b.id);
    manager.create("C");
    const restored = new AccountManager(filePath);
    assert.deepEqual(restored.get(a.id).approvedGroups, ["123@g.us"]);
    assert.deepEqual(restored.get(b.id).approvedGroups, ["456-789@g.us"]);
    assert.equal(restored.getActive().id, b.id);
    restored.setGroupApproval(a.id, "123@g.us", false);
    restored.setGroupApproval(a.id, "123@g.us", false);
    const final = new AccountManager(filePath);
    assert.deepEqual(final.get(a.id).approvedGroups, []);
    assert.deepEqual(final.get(b.id).approvedGroups, ["456-789@g.us"]);
});

test("invalid approval mutations preserve disk and memory", t => {
    const { manager, filePath } = setup(t);
    const a = manager.create("A");
    manager.setGroupApproval(a.id, "123@g.us", true);
    const before = fs.readFileSync(filePath, "utf8");
    for (const [id, group, approved] of [[a.id, "123@c.us", true], [a.id, "123@g.us\n", true], [a.id, "123@g.us", "false"], ["unknown", "123@g.us", true]]) {
        assert.throws(() => manager.setGroupApproval(id, group, approved));
    }
    assert.equal(fs.readFileSync(filePath, "utf8"), before);
    assert.deepEqual(manager.get(a.id).approvedGroups, ["123@g.us"]);
});

test("failed permission save preserves previous memory permissions", t => {
    const { manager, filePath } = setup(t);
    const a = manager.create("A");
    manager.setGroupApproval(a.id, "123@g.us", true);
    fs.rmSync(filePath);
    fs.mkdirSync(filePath);
    assert.throws(() => manager.setGroupApproval(a.id, "123@g.us", false));
    assert.throws(() => manager.setGroupApproval(a.id, "456@g.us", true));
    assert.deepEqual(manager.get(a.id).approvedGroups, ["123@g.us"]);
});

test("legacy records default to no approved groups and migrate on save", t => {
    const { manager, filePath } = setup(t);
    const a = manager.create("A");
    const data = JSON.parse(fs.readFileSync(filePath, "utf8"));
    delete data.accounts[0].approvedGroups;
    fs.writeFileSync(filePath, JSON.stringify(data));
    const restored = new AccountManager(filePath);
    assert.deepEqual(restored.get(a.id).approvedGroups, []);
    restored.setGroupApproval(a.id, "123@g.us", true);
    assert.deepEqual(new AccountManager(filePath).get(a.id).approvedGroups, ["123@g.us"]);
});
