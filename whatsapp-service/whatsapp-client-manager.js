class WhatsAppClientManager {
    #accounts;
    #factory;
    #sessions = new Map();
    #initializeTimeoutMs;
    #shuttingDown = false;

    constructor(accountManager, clientFactory, options = {}) {
        if (typeof clientFactory !== "function") {
            throw new Error("Client factory is required.");
        }

        const timeout = options.initializeTimeoutMs ?? 180000;

        if (
            !Number.isInteger(timeout) ||
            timeout < 1 ||
            timeout > 2147483647
        ) {
            throw new Error("Invalid initialization timeout.");
        }

        this.#accounts = accountManager;
        this.#factory = clientFactory;
        this.#initializeTimeoutMs = timeout;
    }

    getStatus(id) {
        const account = this.#accounts.get(id);
        const session = this.#sessions.get(id);

        return {
            id: account.id,
            label: account.label,
            status: session?.status ?? "disconnected",
            connected: session?.status === "ready",
            authenticated: session?.authenticated ?? false,
            qrReady: Boolean(session?.qr),
            initializing: session?.initializing ?? false
        };
    }

    list() {
        return this.#accounts.list().map(
            account => this.getStatus(account.id)
        );
    }

    getQR(id) {
        this.#accounts.get(id);

        return this.#sessions.get(id)?.qr ?? null;
    }

    getQRSnapshot(id) {
        this.#accounts.get(id);
        const session = this.#sessions.get(id);
        if (this.#shuttingDown || !session || session.stopping || session.timedOut ||
            session.authenticated || session.status !== "qr_ready" || !session.qr) return null;
        return { value: session.qr, revision: session.qrRevision };
    }

    isCurrentQR(id, snapshot) {
        const current = this.getQRSnapshot(id);
        return Boolean(current && current.revision === snapshot.revision &&
            current.value === snapshot.value);
    }

    async listGroups(id) {
        this.#accounts.get(id);
        const session = this.#sessions.get(id);
        const ready = () => !this.#shuttingDown &&
            this.#sessions.get(id) === session && session &&
            !session.initializing && !session.stopping && !session.timedOut &&
            session.authenticated && session.status === "ready";

        if (!ready()) throw new Error("Account is not ready.");
        if (session.groupRead) throw new Error("Client operation already in progress.");

        // Hold the read lock until the underlying browser call actually settles.
        session.groupRead = true;
        try {
            const chats = await session.client.getChats();
            if (!ready()) throw new Error("Account is not ready.");
            if (!Array.isArray(chats)) throw new Error("Invalid group list.");

            const groups = [];
            const seen = new Set();
            for (const chat of chats) {
                if (chat?.isGroup !== true) continue;
                const groupId = chat.id?._serialized;
                if (typeof groupId !== "string" ||
                    !/^[0-9]+(?:-[0-9]+)?@g\.us$/.test(groupId) ||
                    groupId.length > 100 || seen.has(groupId)) {
                    throw new Error("Invalid group identity.");
                }
                const name = typeof chat.name === "string" ? chat.name.trim() : "";
                if (name.length > 256 || groups.length >= 1000) {
                    throw new Error("Group list exceeds limits.");
                }
                seen.add(groupId);
                groups.push({ id: groupId, name: name || "(Unnamed Group)" });
            }
            return groups.sort((a, b) => a.name.localeCompare(b.name) || a.id.localeCompare(b.id));
        } catch {
            throw new Error("Account groups unavailable.");
        } finally {
            session.groupRead = false;
        }
    }

    async connect(id) {
        const account = this.#accounts.get(id);

        if (this.#shuttingDown) {
            throw new Error("Client manager is shutting down.");
        }

        if (this.#sessions.has(id)) {
            throw new Error(
                "Account already has a client session."
            );
        }

        const client = this.#factory(account);

        const session = {
            client,
            status: "initializing",
            authenticated: false,
            qr: null,
            qrRevision: null,
            initializing: true,
            stopping: false,
            timedOut: false,
            groupRead: false
        };

        this.#sessions.set(id, session);

        const valid = () =>
            this.#sessions.get(id) === session &&
            !this.#shuttingDown &&
            !session.stopping &&
            !session.timedOut;

        const clear = status => {
            session.status = status;
            session.authenticated = false;
            session.qr = null;
        };

        const terminal = () =>
            ["error", "auth_failure", "disconnected"]
                .includes(session.status);

        let timer;

        try {
            client.on("qr", qr => {
                if (!valid() || terminal()) return;

                if (
                    session.authenticated ||
                    session.status === "ready"
                ) return;

                if (
                    typeof qr !== "string" ||
                    !qr.trim()
                ) return;

                session.status = "qr_ready";
                session.authenticated = false;
                session.qr = qr;
                session.qrRevision = Symbol("qr revision");
            });

            client.on("authenticated", () => {
                if (!valid() || terminal()) return;

                if (session.status !== "ready") {
                    session.status = "authenticated";
                }

                session.authenticated = true;
                session.qr = null;
            });

            client.on("ready", () => {
                if (!valid() || terminal()) return;

                session.status = "ready";
                session.authenticated = true;
                session.qr = null;
            });

            client.on("auth_failure", () => {
                if (!valid()) return;

                clear("auth_failure");
            });

            client.on("disconnected", () => {
                if (!valid()) return;

                clear("disconnected");
            });

            const initialization = Promise.resolve()
                .then(() => client.initialize())
                .finally(() => {
                    session.initializing = false;
                });

            const timeout = new Promise((resolve, reject) => {
                timer = setTimeout(() => {
                    session.timedOut = true;
                    clear("error");

                    reject(
                        new Error("Client initialization timed out.")
                    );
                }, this.#initializeTimeoutMs);
            });

            await Promise.race([
                initialization,
                timeout
            ]);

        } catch (error) {
            clear("error");

            if (!timer) {
                session.initializing = false;
            }

            throw error;

        } finally {
            clearTimeout(timer);
        }

        return this.getStatus(id);
    }

    async disconnect(id) {
        this.#accounts.get(id);

        const session = this.#sessions.get(id);

        if (!session) {
            return this.getStatus(id);
        }

        if (session.initializing || session.stopping || session.groupRead) {
            throw new Error(
                "Client operation already in progress."
            );
        }

        session.stopping = true;
        session.status = "disconnecting";
        session.authenticated = false;
        session.qr = null;

        try {
            await session.client.destroy();

            this.#sessions.delete(id);

        } catch (error) {
            session.status = "error";
            throw error;

        } finally {
            session.stopping = false;
        }

        return this.getStatus(id);
    }

    async reconnect(id) {
        if (this.#shuttingDown) {
            throw new Error("Client manager is shutting down.");
        }

        await this.disconnect(id);

        return this.connect(id);
    }

    async shutdown() {
        this.#shuttingDown = true;

        // Hide credentials immediately, including for clients still initializing.
        for (const session of this.#sessions.values()) {
            session.qr = null;
            session.authenticated = false;
            if (!session.stopping) session.status = "disconnecting";
        }

        const ids = Array.from(this.#sessions.keys());

        const results = await Promise.allSettled(
            ids.map(id => this.disconnect(id))
        );

        const failed = results.flatMap((result, index) =>
            result.status === "rejected"
                ? [ids[index]]
                : []
        );

        return {
            completed: failed.length === 0,
            failedAccountIds: failed
        };
    }
}

module.exports = { WhatsAppClientManager };
