const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");

const {
    AccountRegistry
} = require("./account-registry");

const {
    createWhatsAppClientFactory
} = require("./whatsapp-client-factory");

class FakeLocalAuth {
    constructor(options) {
        this.options = options;
    }
}

class FakeClient {
    constructor(options) {
        this.options = options;
    }
}

function setup(t) {
    const directory = fs.mkdtempSync(
        path.join(os.tmpdir(), "ibv-factory-")
    );

    t.after(() => {
        fs.rmSync(directory, {
            recursive: true,
            force: true
        });
    });

    const chromePath = path.join(
        directory,
        "chrome.exe"
    );

    fs.writeFileSync(chromePath, "");

    const options = {
        authDataPath: path.join(directory, "auth"),
        chromePath,
        headless: true
    };

    const dependencies = {
        Client: FakeClient,
        LocalAuth: FakeLocalAuth
    };

    const registry = new AccountRegistry();

    return {
        options,
        dependencies,
        first: registry.create("Primary"),
        second: registry.create("Secondary"),
        factory: createWhatsAppClientFactory(
            options,
            dependencies
        )
    };
}

test("creates a WhatsApp client", t => {
    const { factory, first } = setup(t);

    assert.ok(factory(first) instanceof FakeClient);
});

test("uses account specific LocalAuth identity", t => {
    const { factory, first } = setup(t);

    const client = factory(first);

    assert.equal(
        client.options.authStrategy.options.clientId,
        first.clientId
    );
});

test("uses configured authentication directory", t => {
    const { factory, first, options } = setup(t);

    assert.equal(
        factory(first).options.authStrategy.options.dataPath,
        path.resolve(options.authDataPath)
    );
});

test("creates independent authentication strategies", t => {
    const { factory, first, second } = setup(t);

    const a = factory(first);
    const b = factory(second);

    assert.notEqual(
        a.options.authStrategy,
        b.options.authStrategy
    );

    assert.notEqual(
        a.options.authStrategy.options.clientId,
        b.options.authStrategy.options.clientId
    );
});

test("uses configured Chrome executable", t => {
    const { factory, first, options } = setup(t);

    assert.equal(
        factory(first).options.puppeteer.executablePath,
        path.resolve(options.chromePath)
    );
});

test("supports visible browser configuration", t => {
    const { options, dependencies, first } = setup(t);

    const factory = createWhatsAppClientFactory(
        { ...options, headless: false },
        dependencies
    );

    assert.equal(
        factory(first).options.puppeteer.headless,
        false
    );
});

test("rejects missing Chrome executable", t => {
    const { options, dependencies } = setup(t);

    assert.throws(
        () => createWhatsAppClientFactory(
            {
                ...options,
                chromePath: options.chromePath + ".missing"
            },
            dependencies
        ),
        /Chrome executable not found/
    );
});

test("rejects unsafe session identifiers", t => {
    const { factory, first } = setup(t);

    assert.throws(
        () => factory({
            ...first,
            clientId: "../unsafe-session"
        }),
        /Invalid account session identity/
    );
});

test("rejects another account session identity", t => {
    const { factory, first, second } = setup(t);

    assert.throws(
        () => factory({
            ...first,
            clientId: second.clientId
        }),
        /Invalid account session identity/
    );
});

test("configures bounded QR retries and disables takeover", t => {
    const { factory, first } = setup(t);

    const config = factory(first).options;

    assert.equal(config.authTimeoutMs, 60000);
    assert.equal(config.qrMaxRetries, 5);
    assert.equal(config.takeoverOnConflict, false);
    assert.equal(config.puppeteer.timeout, 60000);
});

test("rejects missing authentication directory", t => {
    const { options, dependencies } = setup(t);

    assert.throws(
        () => createWhatsAppClientFactory(
            { ...options, authDataPath: "" },
            dependencies
        ),
        /Authentication directory is required/
    );
});

test("rejects invalid browser mode", t => {
    const { options, dependencies } = setup(t);

    assert.throws(
        () => createWhatsAppClientFactory(
            { ...options, headless: "false" },
            dependencies
        ),
        /Invalid headless configuration/
    );
});


test("explicitly uses CDP for V2 accounts", t => {
    const { factory, first } = setup(t);

    assert.equal(
        factory(first).options.puppeteer.protocol,
        "cdp"
    );
});

test("rejects empty Chrome configuration", t => {
    const { options, dependencies } = setup(t);

    assert.throws(
        () => createWhatsAppClientFactory(
            { ...options, chromePath: "" },
            dependencies
        ),
        /Chrome executable path is required/
    );
});

test("rejects relative Chrome executable paths", t => {
    const { options, dependencies } = setup(t);

    assert.throws(
        () => createWhatsAppClientFactory(
            { ...options, chromePath: "chrome.exe" },
            dependencies
        ),
        /Chrome executable must use an absolute local path/
    );
});

test("rejects Chrome directory instead of executable", t => {
    const { options, dependencies } = setup(t);

    assert.throws(
        () => createWhatsAppClientFactory(
            {
                ...options,
                chromePath: path.dirname(options.chromePath)
            },
            dependencies
        ),
        /Chrome executable not found/
    );
});

test("rejects executable removed after factory creation", t => {
    const { factory, first, options } = setup(t);

    fs.unlinkSync(options.chromePath);

    assert.throws(
        () => factory(first),
        /Chrome executable not found/
    );
});

test("preserves V2 browser sandbox arguments", t => {
    const { factory, first } = setup(t);

    const args = factory(first).options.puppeteer.args;

    assert.deepEqual(args, [
        "--disable-dev-shm-usage",
        "--disable-crash-reporter"
    ]);

    assert.ok(!args.includes("--no-sandbox"));
    assert.ok(!args.includes("--disable-setuid-sandbox"));
});

test("project Puppeteer configuration skips downloads", () => {
    const configuration = require("./.puppeteerrc.cjs");

    assert.equal(configuration.skipDownload, true);
});
