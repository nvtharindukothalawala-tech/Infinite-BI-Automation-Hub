const { AccountRegistry } = require("./account-registry");
const { AccountStore } = require("./account-store");

class AccountManager {
    #registry;
    #store;

    constructor(filePath) {
        this.#store = new AccountStore(filePath);
        this.#registry = this.#restore(this.#store.load());
    }

    #restore(data) {
        const registry = new AccountRegistry();

        for (const account of data.accounts) {
            registry.accounts.set(account.id, {
                id: account.id,
                label: account.label,
                clientId: account.clientId,
                status: "disconnected",
                connected: false,
                authenticated: false,
                approvedGroups: [...account.approvedGroups]
            });
        }

        if (data.activeAccountId !== null) {
            registry.select(data.activeAccountId);
        }

        return registry;
    }

    #snapshot(registry) {
        return {
            version: 1,
            accounts: registry.list(),
            activeAccountId: registry.getActive()?.id ?? null
        };
    }

    #update(operation) {
        const candidate = this.#restore(
            this.#snapshot(this.#registry)
        );

        const result = operation(candidate);

        this.#store.save(
            this.#snapshot(candidate)
        );

        this.#registry = candidate;

        return result;
    }

    create(label) {
        return this.#update(
            registry => registry.create(label)
        );
    }

    select(id) {
        return this.#update(
            registry => registry.select(id)
        );
    }

    // Internal persistence only. API callers must verify live membership before approval.
    setGroupApproval(id, groupId, approved) {
        return this.#update(
            registry => registry.setGroupApproval(id, groupId, approved)
        );
    }

    get(id) {
        return this.#registry.get(id);
    }

    list() {
        return this.#registry.list();
    }

    getActive() {
        return this.#registry.getActive();
    }
}

module.exports = { AccountManager };
