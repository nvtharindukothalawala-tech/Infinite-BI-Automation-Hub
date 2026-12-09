const fs = require("fs");
const crypto = require("crypto");
const path = require("path");
const express = require("express");
const QRCode = require("qrcode");
const { Client, LocalAuth, MessageMedia } = require("whatsapp-web.js");

function loadDotEnv(envPath) {
    if (!fs.existsSync(envPath)) return;
    const lines = fs.readFileSync(envPath, "utf8").split(/\r?\n/);
    for (const rawLine of lines) {
        const line = rawLine.trim();
        if (!line || line.startsWith("#")) continue;
        const eqIdx = line.indexOf("=");
        if (eqIdx <= 0) continue;
        const key = line.slice(0, eqIdx).trim();
        const val = line.slice(eqIdx + 1).trim();
        if (!(key in process.env)) {
            process.env[key] = val;
        }
    }
}

loadDotEnv(path.join(__dirname, ".env"));

const deliveryToken =
    String(process.env.WHATSAPP_INTERNAL_API_TOKEN || "");

const deliveryRoot = path.resolve(
    __dirname,
    "..",
    "data",
    "whatsapp-test-delivery"
);

const reportDeliveryRoot = path.resolve(__dirname, "..", "data", "whatsapp-report-delivery");

function authorizeDelivery(req, res, next) {
    const supplied = Buffer.from(
        String(req.get("X-WhatsApp-Token") || ""),
        "utf8"
    );

    const expected = Buffer.from(
        deliveryToken,
        "utf8"
    );

    if (
        expected.length < 32 ||
        supplied.length !== expected.length ||
        !crypto.timingSafeEqual(supplied, expected)
    ) {
        return res.status(401).json({
            success: false,
            message: "Internal authorization required."
        });
    }

    next();
}

const app = express();
const PORT = 3100;
const HOST = "127.0.0.1";

const DEFAULT_CHROME_PATH = "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const chromePath = process.env.CHROME_EXECUTABLE_PATH || DEFAULT_CHROME_PATH;
const authDataPath = path.join(__dirname, ".wwebjs_auth");

const sendingEnabled = String(process.env.WHATSAPP_DEV_SEND_ENABLED || "").toLowerCase() === "true";
const allowedTestGroups = new Set(
    String(process.env.WHATSAPP_ALLOWED_TEST_GROUPS || "")
        .split(",")
        .map((id) => id.trim())
        .filter((id) => id.endsWith("@g.us"))
);

const reportSendingEnabled = process.env.WHATSAPP_REPORT_SEND_ENABLED === "true";
const allowedReportGroups = new Set(
    String(process.env.WHATSAPP_ALLOWED_REPORT_GROUPS || "").split(",")
        .map(id => id.trim()).filter(id => id.endsWith("@g.us") && !allowedTestGroups.has(id))
);

app.disable("x-powered-by");
app.use(express.json({ limit: "64kb" }));

app.use((req, res, next) => {
    res.setHeader("Cache-Control", "no-store");
    next();
});

const state = {
    mode: sendingEnabled ? "dev-test-send" : "dev-auth-only",
    sendingEnabled,
    allowedTestGroupCount: allowedTestGroups.size,
    status: "initializing",
    loadingPercent: null,
    loadingMessage: null,
    connected: false,
    authenticated: false,
    qrReady: false,
    qrDataUrl: null,
    account: null,
    chromePath,
    chromeFound: fs.existsSync(chromePath),
    lastError: null
};

let client = null;
let shuttingDown = false;
let activeDeliveries = 0;

process.on("unhandledRejection", (reason) => {
    const message = reason && reason.message ? reason.message : String(reason);
    if (message.includes("EBUSY")) {
        state.status = "disconnected";
        state.connected = false;
        state.authenticated = false;
        state.qrReady = false;
        state.qrDataUrl = null;
        state.lastError = "Windows file-lock warning during session cleanup.";
        console.warn("[WhatsApp] Ignored Windows file-lock warning during logout cleanup.");
        return;
    }
    console.error("[ERROR] Unhandled rejection:", message);
});

function initWhatsAppClient() {
    if (!state.chromeFound) {
        state.status = "error";
        state.lastError = `Chrome executable not found at: ${chromePath}`;
        console.error("[ERROR]", state.lastError);
        return;
    }

    client = new Client({
        authStrategy: new LocalAuth({
            clientId: "ibv-dev-session",
            dataPath: authDataPath
        }),
        puppeteer: {
            executablePath: chromePath,
            headless: process.env.WHATSAPP_VISIBLE_BROWSER !== "true",
            args: [
                "--no-sandbox",
                "--disable-setuid-sandbox",
                "--disable-dev-shm-usage",
                "--disable-crash-reporter"
            ]
        }
    });

    client.on("loading_screen", (percent, message) => {
        state.loadingPercent = percent;
        state.loadingMessage = message;
        console.log(`[WhatsApp] Loading: ${percent}% - ${message}`);
    });

    client.on("change_state", (waState) => {
        console.log(`[WhatsApp] State changed: ${waState}`);
    });

    client.on("qr", async (qr) => {
        try {
            state.status = "qr_ready";
            state.connected = false;
            state.authenticated = false;
            state.qrReady = true;
            state.qrDataUrl = await QRCode.toDataURL(qr);
            state.lastError = null;
            console.log("[WhatsApp] QR code generated -> Open http://127.0.0.1:3100/api/whatsapp/qr");
        } catch (err) {
            state.lastError = `QR encoding failed: ${err.message}`;
            console.error("[ERROR]", state.lastError);
        }
    });

    client.on("authenticated", () => {
        state.status = "authenticated";
        state.authenticated = true;
        state.qrReady = false;
        state.qrDataUrl = null;
        state.lastError = null;
        console.log("[WhatsApp] Session authenticated.");
    });

    client.on("auth_failure", (msg) => {
        state.status = "auth_failure";
        state.connected = false;
        state.authenticated = false;
        state.qrReady = false;
        state.qrDataUrl = null;
        state.lastError = `Authentication failure: ${msg}`;
        console.error("[ERROR]", state.lastError);
    });

    client.on("ready", () => {
        const info = client.info || {};
        state.status = "ready";
        state.loadingPercent = 100;
        state.loadingMessage = "Ready";
        state.connected = true;
        state.authenticated = true;
        state.qrReady = false;
        state.qrDataUrl = null;
        state.account = {
            pushname: info.pushname || null,
            platform: info.platform || null
        };
        state.lastError = null;
        console.log(`[WhatsApp] Client is ready (test sending: ${sendingEnabled ? "ALLOWLISTED ONLY" : "DISABLED"}).`);
    });

    client.on("disconnected", (reason) => {
        state.status = "disconnected";
        state.connected = false;
        state.authenticated = false;
        state.qrReady = false;
        state.qrDataUrl = null;
        state.account = null;
        state.lastError = `Disconnected: ${reason}`;
        console.warn("[WhatsApp] Client disconnected:", reason);
    });

    client.initialize().catch((err) => {
        state.status = "error";
        state.lastError = `Client initialization failed: ${err.message}`;
        console.error("[ERROR]", state.lastError);
    });
}

app.get("/", (req, res) => {
    res.setHeader("Content-Type", "text/html; charset=utf-8");
    res.send(`<!doctype html>
<html>
<head><title>Infinite BI WhatsApp Service</title></head>
<body style="font-family: sans-serif; max-width: 600px; margin: 40px auto; line-height: 1.6;">
  <h2>Infinite BI WhatsApp Service</h2>
  <p><strong>Mode:</strong> ${state.mode} | <strong>Status:</strong> ${state.status} | <strong>Allowed Test Groups:</strong> ${state.allowedTestGroupCount}</p>
  <ul>
    <li><a href="/api/whatsapp/qr">Open QR Scan Page (/api/whatsapp/qr)</a></li>
    <li><a href="/api/whatsapp/status">View JSON Status (/api/whatsapp/status)</a></li>
    <li><a href="/api/whatsapp/groups">List Joined Groups (/api/whatsapp/groups)</a></li>
    <li><a href="/health">Health Check (/health)</a></li>
  </ul>
</body>
</html>`);
});

app.get("/health", (req, res) => {
    res.json({
        success: true,
        service: "Infinite BI WhatsApp Service",
        mode: state.mode,
        sendingEnabled: state.sendingEnabled,
        allowedTestGroupCount: state.allowedTestGroupCount,
        chromeFound: state.chromeFound,
        status: state.status
    });
});

app.get("/api/whatsapp/status", (req, res) => {
    res.json({
        mode: state.mode,
        sendingEnabled: state.sendingEnabled,
        allowedTestGroupCount: state.allowedTestGroupCount,
        status: state.status,
        loadingPercent: state.loadingPercent,
        loadingMessage: state.loadingMessage,
        connected: state.connected,
        authenticated: state.authenticated,
        qrReady: state.qrReady,
        account: state.account,
        chromePath: state.chromePath,
        chromeFound: state.chromeFound,
        lastError: state.lastError
    });
});

app.get("/api/whatsapp/qr", (req, res) => {
    if (state.authenticated || state.connected) {
        res.setHeader("Content-Type", "text/html; charset=utf-8");
        return res.send(`<!doctype html>
<html>
<head><title>Infinite BI - WhatsApp Authenticated</title></head>
<body style="font-family: sans-serif; text-align: center; padding: 24px;">
  <h2>WhatsApp Test Session Connected</h2>
  <p>Status: <strong>${state.status}</strong> | Mode: <strong>${state.mode}</strong>.</p>
  <p><a href="/">Back to Home</a></p>
</body>
</html>`);
    }

    if (!state.qrReady || !state.qrDataUrl) {
        res.setHeader("Content-Type", "text/html; charset=utf-8");
        return res.status(202).send(`<!doctype html>
<html>
<head>
  <title>Infinite BI - Waiting for QR</title>
  <meta http-equiv="refresh" content="3" />
</head>
<body style="font-family: sans-serif; text-align: center; padding: 24px;">
  <h2>Waiting for QR Code...</h2>
  <p>Current status: <strong>${state.status}</strong>. This page refreshes automatically every 3 seconds.</p>
</body>
</html>`);
    }

    res.setHeader("Content-Type", "text/html; charset=utf-8");
    res.send(`<!doctype html>
<html>
<head>
  <title>Infinite BI - WhatsApp Test QR</title>
  <meta http-equiv="refresh" content="15" />
</head>
<body style="font-family: sans-serif; text-align: center; padding: 24px;">
  <h2>Infinite BI WhatsApp Service (Dev Test Only)</h2>
  <p>Scan with a <strong>personal test account only</strong>.</p>
  <img src="${state.qrDataUrl}" alt="WhatsApp QR Code" style="width: 280px; height: 280px; border: 1px solid #ccc;" />
  <p style="font-size: 12px; color: #666;">Auto-refreshes every 15 seconds while waiting for scan.</p>
</body>
</html>`);
});

app.get("/api/whatsapp/groups", async (req, res) => {
    if (!client || !state.connected) {
        return res.status(503).json({
            success: false,
            status: state.status,
            message: "WhatsApp client is not ready yet."
        });
    }

    try {
        const search = String(req.query.search || "").trim().toLowerCase();
        const chats = await client.getChats();
        const groups = chats
            .filter((chat) => chat.isGroup)
            .map((chat) => {
                const id = chat.id && chat.id._serialized ? chat.id._serialized : null;
                return {
                    id,
                    name: chat.name || "(Unnamed Group)",
                    participantCount: Array.isArray(chat.participants) ? chat.participants.length : null,
                    allowlisted: Boolean(id && (allowedTestGroups.has(id) || allowedReportGroups.has(id)))
                };
            })
            .filter((group) => !search || group.name.toLowerCase().includes(search))
            .sort((a, b) => a.name.localeCompare(b.name));

        res.json({
            success: true,
            mode: state.mode,
            sendingEnabled: state.sendingEnabled,
            count: groups.length,
            groups
        });
    } catch (err) {
        res.status(500).json({
            success: false,
            message: `Failed to fetch groups: ${err.message}`
        });
    }
});

app.post(
    "/api/whatsapp/test-send",
    authorizeDelivery,
    async (req, res) => {
    if (shuttingDown) return res.status(503).json({ success: false, message: "Service is stopping." });
    activeDeliveries += 1;
    try {

    if (req.body?.dryRun !== true && req.body?.dryRun !== false) {
        return res.status(400).json({
            success: false,
            message: "Explicit dryRun boolean is required."
        });
    }

    if (!sendingEnabled && req.body.dryRun === false) {
        return res.status(403).json({
            success: false,
            message: "Sending is disabled (WHATSAPP_DEV_SEND_ENABLED is not true)."
        });
    }

    if (!client || !state.connected) {
        return res.status(503).json({
            success: false,
            status: state.status,
            message: "WhatsApp client is not ready yet."
        });
    }

    const { groupId, message, imagePath, dryRun = true } = req.body || {};

    if (!groupId || typeof groupId !== "string" || !(allowedTestGroups.has(groupId.trim()) || allowedReportGroups.has(groupId.trim()))) {
        return res.status(403).json({
            success: false,
            message: "Target group is not authorized."
        });
    }

    const cleanMessage = typeof message === "string" ? message.trim() : "";
    if (!cleanMessage) {
        return res.status(400).json({
            success: false,
            message: "A non-empty test message is required."
        });
    }

    let verifiedImage = null;
    let isReportImage = false;
    if (!imagePath && !allowedTestGroups.has(groupId.trim())) {
        return res.status(403).json({ success: false, message: "A verified report PNG is required." });
    }

    if (imagePath) {
        try {
            const resolved = fs.realpathSync(path.resolve(String(imagePath)));
            function within(rootPath) {
                if (!fs.existsSync(rootPath)) return null;
                const root = fs.realpathSync(rootPath);
                if (path.relative(rootPath, root) !== "") return null;
                const relative = path.relative(root, resolved);
                return relative && relative !== ".." && !relative.startsWith(".." + path.sep) && !path.isAbsolute(relative) ? root : null;
            }
            const reportRoot = within(reportDeliveryRoot);
            isReportImage = Boolean(reportRoot);
            const root = reportRoot || within(deliveryRoot);
            if (!root) throw new Error("Invalid image location.");
            if (isReportImage) {
                if (!reportSendingEnabled || dryRun !== false || !allowedReportGroups.has(groupId.trim())) {
                    return res.status(403).json({ success: false, message: "Report sending or destination not approved." });
                }
                // Only files staged by the report API, named by their SHA-256.
                const relativeParts = path.relative(root, resolved).split(path.sep);
                if (relativeParts.length !== 2 || !relativeParts[0].startsWith("report-") || !/^[a-f0-9]{64}\.png$/.test(relativeParts[1])) throw new Error("Invalid staged report.");
                // Verify the group still exists and is not named TEST.
                const chat = await client.getChatById(groupId.trim());
                if (!chat || !chat.isGroup || String(chat.name || "").trim().toLowerCase() === "test") return res.status(403).json({ success: false, message: "Test or unavailable destination." });
            } else if (!allowedTestGroups.has(groupId.trim())) {
                return res.status(403).json({ success: false, message: "Test attachment requires a test destination." });
            }
            const relative = path.relative(root, resolved);

            if (
                !relative ||
                relative === ".." ||
                relative.startsWith(".." + path.sep) ||
                path.isAbsolute(relative) ||
                path.extname(resolved).toLowerCase() !== ".png"
            ) {
                throw new Error("Invalid image location.");
            }

            const info = fs.statSync(resolved);

            if (
                !info.isFile() ||
                info.size <= 8 ||
                info.size > 10 * 1024 * 1024
            ) {
                throw new Error("Invalid image size.");
            }

            const bytes = fs.readFileSync(resolved);

            const pngSignature = Buffer.from([
                137, 80, 78, 71, 13, 10, 26, 10
            ]);

            if (!bytes.subarray(0, 8).equals(pngSignature)) {
                throw new Error("Invalid PNG format.");
            }

            if (isReportImage && crypto.createHash("sha256").update(bytes).digest("hex") + ".png" !== path.basename(resolved)) throw new Error("Report integrity mismatch.");
            verifiedImage = bytes;

        } catch {
            return res.status(400).json({
                success: false,
                message: "Only verified PNG files are accepted."
            });
        }
    }

    if (dryRun !== false) {
        return res.json({
            success: true,
            dryRun: true,
            accepted: true,
            sent: false,
            groupId: groupId.trim(),
            messagePreview: cleanMessage,
            imagePath: imagePath ? path.resolve(String(imagePath)) : null
        });
    }

    try {
        let sentMsg;
        if (imagePath) {
            const media = new MessageMedia(
                "image/png",
                verifiedImage.toString("base64"),
                isReportImage ? "daily-revenue-report.png" : "daily-revenue-test.png"
            );
            sentMsg = await client.sendMessage(groupId.trim(), media, { caption: cleanMessage });
        } else {
            sentMsg = await client.sendMessage(groupId.trim(), cleanMessage);
        }

        res.json({
            success: true,
            dryRun: false,
            accepted: true,
            sent: true,
            groupId: groupId.trim(),
            messageId: sentMsg && sentMsg.id ? sentMsg.id._serialized : null,
            timestamp: sentMsg ? sentMsg.timestamp : null
        });
    } catch (err) {
        res.status(500).json({
            success: false,
            sent: false,
            message: `Send failed: ${err.message}`
        });
    }
    } finally {
        activeDeliveries -= 1;
    }
});

app.post("/api/whatsapp/logout", authorizeDelivery, async (req, res) => {
    if (!client) {
        return res.status(400).json({
            success: false,
            message: "WhatsApp client is not initialized."
        });
    }

    try {
        await client.logout();
        state.status = "logged_out";
        state.connected = false;
        state.authenticated = false;
        state.qrReady = false;
        state.qrDataUrl = null;
        state.account = null;
        res.json({
            success: true,
            status: state.status,
            message: "Logged out of local WhatsApp test session."
        });
    } catch (err) {
        res.status(500).json({
            success: false,
            message: `Logout encountered an error: ${err.message}`
        });
    }
});

const server = app.listen(PORT, HOST, () => {
    console.log("------------------------------------");
    console.log("Infinite BI WhatsApp Service");
    console.log(`Mode: ${state.mode}`);
    console.log(`URL: http://${HOST}:${PORT}`);
    console.log(`Chrome found: ${state.chromeFound}`);
    console.log(`Allowed test groups: ${state.allowedTestGroupCount}`);
    console.log("------------------------------------");
    initWhatsAppClient();
});

async function shutdown() {
    if (shuttingDown) return;
    shuttingDown = true;
    while (activeDeliveries > 0) {
        await new Promise(resolve => setTimeout(resolve, 200));
    }
    state.connected = false;
    state.status = "stopping";
    console.log("\nShutting down WhatsApp service...");
    if (client) {
        try {
            await client.destroy();
        } catch (err) {
            console.error("Error destroying client:", err.message);
        }
    }
    server.close(() => process.exit(0));
}

process.on("SIGINT", shutdown);
process.on("SIGTERM", shutdown);

// One-time shutdown signal from the local desktop launcher. No new HTTP API.
const stopFile = process.env.INFINITE_WHATSAPP_STOP_FILE;
if (stopFile) {
    const runtimeRoot = path.resolve(__dirname, "..", "data", "runtime");
    if (path.dirname(path.resolve(stopFile)) !== runtimeRoot || !/^whatsapp-stop-[a-f0-9]{32}$/.test(path.basename(stopFile))) {
        throw new Error("Invalid desktop launcher shutdown marker.");
    }
    const timer = setInterval(() => {
        if (fs.existsSync(stopFile)) {
            clearInterval(timer);
            void shutdown();
        }
    }, 500);
    timer.unref();
}