const crypto = require("node:crypto");

class AccountRegistry {
    constructor() {
        this.accounts = new Map();
        this.activeAccountId = null;
    }

    create(label) {
        if (typeof label !== "string") {
            throw new Error("Account label is required.");
        }

        const name = label.trim();

        if (!name || name.length > 80) {
            throw new Error("Invalid account label.");
        }

        const id = crypto.randomUUID();

        const account = {
            id,
            label: name,
            clientId: `ibv-${id}`,
            status: "disconnected",
            connected: false,
            authenticated: false,
            approvedGroups: []
        };

        this.accounts.set(id, account);

        return this.get(id);
    }

    get(id) {
        const account = this.accounts.get(id);

        if (!account) {
            throw new Error("Account not found.");
        }

        return structuredClone(account);
    }

    list() {
        return Array.from(
            this.accounts.values(),
            account => structuredClone(account)
        );
    }

    select(id) {
        const account = this.get(id);

        this.activeAccountId = id;

        return account;
    }

    getActive() {
        return this.activeAccountId
            ? this.get(this.activeAccountId)
            : null;
    }
}

module.exports = { AccountRegistry };
