class WhatsAppClientManager {
    #accounts;
    #factory;
    #sessions = new Map();

    constructor(accountManager, clientFactory) {
        if (typeof clientFactory !== "function") {
            throw new Error("Client factory is required.");
        }

        this.#accounts = accountManager;
        this.#factory = clientFactory;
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

    async connect(id) {
        const account = this.#accounts.get(id);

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
            initializing: true,
            stopping: false
        };

        this.#sessions.set(id, session);

        const valid = () =>
            this.#sessions.get(id) === session &&
            !session.stopping;

        const clear = status => {
            session.status = status;
            session.authenticated = false;
            session.qr = null;
        };

        const terminal = () =>
            ["error", "auth_failure", "disconnected"]
                .includes(session.status);

        try {
            client.on("qr", qr => {
                if (!valid() || terminal()) return;

                if (
                    typeof qr !== "string" ||
                    !qr.trim()
                ) return;

                session.status = "qr_ready";
                session.authenticated = false;
                session.qr = qr;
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

            await client.initialize();

        } catch (error) {
            clear("error");
            throw error;

        } finally {
            session.initializing = false;
        }

        return this.getStatus(id);
    }

    async disconnect(id) {
        this.#accounts.get(id);

        const session = this.#sessions.get(id);

        if (!session) {
            return this.getStatus(id);
        }

        if (session.initializing || session.stopping) {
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
        await this.disconnect(id);

        return this.connect(id);
    }
}

module.exports = { WhatsAppClientManager };
