"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");

const {
    createAccountApiAuth
} = require("./account-api-auth");

const TOKEN = "0123456789abcdef0123456789abcdef";

function request(header) {
    return {
        get(name) {
            if (name !== "X-WhatsApp-Token") {
                return undefined;
            }
            return header;
        }
    };
}

function response() {
    return {
        statusCode: 200,
        body: null,
        status(code) {
            this.statusCode = code;
            return this;
        },
        json(body) {
            this.body = body;
            return this;
        }
    };
}

function execute(auth, header) {
    const res = response();
    let accepted = false;

    auth(request(header), res, () => {
        accepted = true;
    });

    return { res, accepted };
}

test("rejects missing configured token", () => {
    assert.throws(
        () => createAccountApiAuth(undefined),
        /secure account API token/
    );
});

test("rejects short configured tokens", () => {
    assert.throws(
        () => createAccountApiAuth("short"),
        /secure account API token/
    );
});

test("accepts the exact matching token", () => {
    const result = execute(
        createAccountApiAuth(TOKEN),
        TOKEN
    );

    assert.equal(result.accepted, true);
    assert.equal(result.res.statusCode, 200);
});

test("rejects requests without a token", () => {
    const result = execute(
        createAccountApiAuth(TOKEN),
        undefined
    );

    assert.equal(result.accepted, false);
    assert.equal(result.res.statusCode, 401);
});

test("rejects incorrect tokens", () => {
    const result = execute(
        createAccountApiAuth(TOKEN),
        "abcdef0123456789abcdef0123456789"
    );

    assert.equal(result.accepted, false);
    assert.equal(result.res.statusCode, 401);
});

test("rejects partial tokens", () => {
    const result = execute(
        createAccountApiAuth(TOKEN),
        TOKEN.slice(0, 16)
    );

    assert.equal(result.accepted, false);
    assert.equal(result.res.statusCode, 401);
});

test("rejects tokens with extra characters", () => {
    const result = execute(
        createAccountApiAuth(TOKEN),
        TOKEN + "extra"
    );

    assert.equal(result.accepted, false);
    assert.equal(result.res.statusCode, 401);
});

test("does not expose the secret in errors", () => {
    const result = execute(
        createAccountApiAuth(TOKEN),
        "incorrect"
    );

    assert.deepEqual(result.res.body, {
        error: "Unauthorized"
    });

    assert.equal(
        JSON.stringify(result.res.body).includes(TOKEN),
        false
    );
});
