const fs = require("node:fs");
const path = require("node:path");
const crypto = require("node:crypto");

const ID_PATTERN =
    /^[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$/;

class AccountStore {
    constructor(filePath) {
        if (typeof filePath !== "string" || !filePath.trim()) {
            throw new Error("Storage path is required.");
        }

        this.filePath = path.resolve(filePath);
    }

    validate(data) {
        if (
            !data ||
            data.version !== 1 ||
            !Array.isArray(data.accounts)
        ) {
            throw new Error("Invalid account storage format.");
        }

        const ids = new Set();

        const accounts = data.accounts.map(account => {
            if (
                !account ||
                typeof account.id !== "string" ||
                !ID_PATTERN.test(account.id) ||
                typeof account.label !== "string" ||
                !account.label.trim() ||
                account.label.length > 80 ||
                account.clientId !== `ibv-${account.id}` ||
                ids.has(account.id)
            ) {
                throw new Error("Invalid stored account.");
            }

            ids.add(account.id);

            return {
                id: account.id,
                label: account.label.trim(),
                clientId: account.clientId
            };
        });

        if (
            data.activeAccountId !== null &&
            !ids.has(data.activeAccountId)
        ) {
            throw new Error("Invalid active account.");
        }

        return {
            version: 1,
            accounts,
            activeAccountId: data.activeAccountId
        };
    }

    load() {
        let content;

        try {
            content = fs.readFileSync(
                this.filePath,
                "utf8"
            );
        } catch (error) {
            if (error.code === "ENOENT") {
                return {
                    version: 1,
                    accounts: [],
                    activeAccountId: null
                };
            }

            throw error;
        }

        return this.validate(JSON.parse(content));
    }

    save(data) {
        const validated = this.validate(data);

        fs.mkdirSync(
            path.dirname(this.filePath),
            { recursive: true }
        );

        const temporary =
            `${this.filePath}.${crypto.randomUUID()}.tmp`;

        let descriptor;

        try {
            descriptor = fs.openSync(
                temporary,
                "wx",
                0o600
            );

            fs.writeFileSync(
                descriptor,
                JSON.stringify(validated, null, 2) + "\n",
                "utf8"
            );

            fs.fsyncSync(descriptor);
            fs.closeSync(descriptor);
            descriptor = undefined;

            fs.renameSync(temporary, this.filePath);

        } finally {
            if (descriptor !== undefined) {
                fs.closeSync(descriptor);
            }

            fs.rmSync(temporary, { force: true });
        }
    }
}

module.exports = { AccountStore };
