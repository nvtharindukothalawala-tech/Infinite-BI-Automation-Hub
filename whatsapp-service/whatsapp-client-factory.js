const fs = require("node:fs");
const path = require("node:path");

const CLIENT_ID_PATTERN =
    /^ibv-[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$/;

function createWhatsAppClientFactory(options, dependencies) {
    const {
        authDataPath,
        chromePath,
        headless = true
    } = options;

    if (
        typeof authDataPath !== "string" ||
        !authDataPath.trim()
    ) {
        throw new Error("Authentication directory is required.");
    }

    if (
        typeof chromePath !== "string" ||
        !chromePath.trim()
    ) {
        throw new Error("Chrome executable path is required.");
    }

    if (typeof headless !== "boolean") {
        throw new Error("Invalid headless configuration.");
    }

    const resolvedAuthPath = path.resolve(authDataPath);
    if (
        !path.isAbsolute(chromePath) ||
        (
            process.platform === "win32" &&
            !/^[A-Za-z]:[\\/]/.test(chromePath)
        )
    ) {
        throw new Error("Chrome executable must use an absolute local path.");
    }

    const resolvedChromePath = path.resolve(chromePath);

    if (
        !fs.existsSync(resolvedChromePath) ||
        !fs.statSync(resolvedChromePath).isFile()
    ) {
        throw new Error("Chrome executable not found.");
    }

    const {
        Client,
        LocalAuth
    } = dependencies ?? require("whatsapp-web.js");

    return function createClient(account) {
        if (
            !account ||
            typeof account.id !== "string" ||
            typeof account.clientId !== "string" ||
            !CLIENT_ID_PATTERN.test(account.clientId) ||
            account.clientId !== `ibv-${account.id}`
        ) {
            throw new Error("Invalid account session identity.");
        }

        if (
            !fs.existsSync(resolvedChromePath) ||
            !fs.statSync(resolvedChromePath).isFile()
        ) {
            throw new Error("Chrome executable not found.");
        }

        return new Client({
            authStrategy: new LocalAuth({
                clientId: account.clientId,
                dataPath: resolvedAuthPath
            }),

            puppeteer: {
                executablePath: resolvedChromePath,
                protocol: "cdp",
                headless,
                timeout: 60000,
                args: [
                    "--disable-dev-shm-usage",
                    "--disable-crash-reporter"
                ]
            },

            authTimeoutMs: 60000,
            qrMaxRetries: 5,
            takeoverOnConflict: false
        });
    };
}

module.exports = {
    createWhatsAppClientFactory
};
