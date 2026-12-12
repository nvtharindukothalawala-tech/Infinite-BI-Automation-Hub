const crypto = require("node:crypto");

function validGroupId(id) {
    return typeof id === "string" && id.length <= 100 &&
        /^[0-9]+(?:-[0-9]+)?@g\.us$/.test(id) && !/\s/.test(id);
}

const MAX_APPROVED_GROUPS = 1000;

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

    setGroupApproval(id, groupId, approved) {
        if (!validGroupId(groupId) || typeof approved !== "boolean") {
            throw new Error("Invalid group approval.");
        }
        const account = this.accounts.get(id);
        if (!account) throw new Error("Account not found.");
        const groups = new Set(account.approvedGroups);
        if (approved) groups.add(groupId);
        else groups.delete(groupId);
        if (groups.size > MAX_APPROVED_GROUPS) throw new Error("Group approval limit exceeded.");
        account.approvedGroups = [...groups].sort();
        return this.get(id);
    }

    getActive() {
        return this.activeAccountId
            ? this.get(this.activeAccountId)
            : null;
    }
}

module.exports = { AccountRegistry, validGroupId, MAX_APPROVED_GROUPS };
