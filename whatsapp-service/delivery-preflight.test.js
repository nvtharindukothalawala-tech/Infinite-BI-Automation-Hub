"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const { checkReportDestination } = require("./delivery-preflight");

function fixture() {
    const state = { active: "a", approvals: ["123@g.us"], connected: true,
        groups: [{ id: "123@g.us", name: "Sales" }], reads: 0 };
    const args = {
        id: "a", groupId: "123@g.us", testGroupIds: new Set(),
        accountManager: { getActive: () => ({ id: state.active }), get: () => ({ approvedGroups: state.approvals }) },
        clientManager: {
            getStatus: id => ({ id, status: state.connected ? "ready" : "disconnected",
                connected: state.connected, authenticated: state.connected, initializing: false }),
            listGroups: async id => { assert.equal(id, "a"); state.reads++; return state.groups; }
        }
    };
    return { state, args, run: () => checkReportDestination(args) };
}

test("delivery preflight returns account-specific eligibility without enabling delivery", async () => {
    const { state, run } = fixture();
    assert.deepEqual(await run(), { status: 200, body: { id: "a", groupId: "123@g.us", eligible: true, deliveryEnabled: false } });
    assert.deepEqual(state.approvals, ["123@g.us"]);
    assert.equal(state.reads, 1);
});

test("delivery preflight rejects invalid, inactive, unapproved and configured test destinations before reading", async () => {
    for (const change of ["invalid", "inactive", "unapproved", "test"]) {
        const { args, state, run } = fixture();
        if (change === "invalid") args.groupId = "123@c.us";
        if (change === "inactive") state.active = "b";
        if (change === "unapproved") state.approvals = [];
        if (change === "test") args.testGroupIds.add(args.groupId);
        assert.equal((await run()).status, change === "invalid" ? 400 : 403);
        assert.equal(state.reads, 0);
    }
});

test("delivery preflight rejects missing membership and TEST group names", async () => {
    const { state, run } = fixture();
    state.groups = [];
    assert.equal((await run()).status, 403);
    state.groups = [{ id: "123@g.us", name: " TeSt " }];
    assert.equal((await run()).status, 403);
});

test("delivery preflight rechecks selection, permissions and readiness after membership read", async () => {
    for (const change of ["active", "approval", "ready"]) {
        const { args, state, run } = fixture();
        args.clientManager.listGroups = async () => {
            if (change === "active") state.active = "b";
            if (change === "approval") state.approvals = [];
            if (change === "ready") state.connected = false;
            return state.groups;
        };
        assert.equal((await run()).status, change === "ready" ? 503 : 403);
    }
});

test("delivery preflight rejects disconnected accounts and sanitizes browser errors", async () => {
    const { args, state, run } = fixture();
    state.connected = false;
    assert.equal((await run()).status, 503);
    assert.equal(state.reads, 0);
    state.connected = true;
    args.clientManager.listGroups = async () => { throw new Error("private browser details"); };
    assert.deepEqual(await run(), { status: 503, body: { error: "Report destination unavailable" } });
});
