"use strict";

const express = require("express");
const QRCode = require("qrcode");
const { createAccountApiAuth } = require("./account-api-auth");

const { validGroupId } = require("./account-registry");
const { checkReportDestination } = require("./delivery-preflight");
const { createDeliveryHandler } = require("./account-delivery-endpoint");

const UUID_PATTERN =
    /^[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$/;

function createAccountApiRouter({
    accountManager,
    clientManager,
    token,
    claimDelivery,
    dispatchClaim,
    renderQR = value => QRCode.toDataURL(value, {
        errorCorrectionLevel: "M", margin: 4, scale: 4, type: "image/png"
    })
}) {
    if (
        !accountManager ||
        !clientManager
    ) {
        throw new Error("Account and client managers are required.");
    }

    const router = express.Router();

    // Every account route, including QR, requires authorization.
    router.use(createAccountApiAuth(token));

    router.use((req, res, next) => {
        res.setHeader("Cache-Control", "no-store");
        next();
    });

    function publicAccount(account) {
        return {
            id: account.id,
            label: account.label
        };
    }

    function requireAccount(req, res, next) {
        const { id } = req.params;

        if (!UUID_PATTERN.test(id)) {
            return res.status(400).json({
                error: "Invalid account ID"
            });
        }

        try {
            accountManager.get(id);
            next();
        } catch {
            return res.status(404).json({
                error: "Account not found"
            });
        }
    }

    function handleOperation(operation) {
        return async (req, res) => {
            try {
                const result = await operation(req);

                return res.status(200).json(result);
            } catch (error) {
                if (
                    /already has a client session|operation already in progress|shutting down/i
                        .test(error.message)
                ) {
                    return res.status(409).json({
                        error: "Account operation conflict"
                    });
                }

                return res.status(503).json({
                    error: "Account operation failed"
                });
            }
        };
    }

    router.get("/", (req, res) => {
        res.json({
            accounts: clientManager.list(),
            activeAccountId:
                accountManager.getActive()?.id ?? null
        });
    });

    router.post("/", (req, res) => {
        const label = req.body?.label;

        if (
            typeof label !== "string" ||
            !label.trim() ||
            label.trim().length > 80
        ) {
            return res.status(400).json({
                error: "Invalid account label"
            });
        }

        try {
            const account = accountManager.create(label);

            return res.status(201).json({
                account: publicAccount(account)
            });
        } catch {
            return res.status(500).json({
                error: "Account creation failed"
            });
        }
    });

    router.post("/:id/select", requireAccount, (req, res) => {
        try {
            const account = accountManager.select(req.params.id);

            return res.json({
                activeAccount: publicAccount(account)
            });
        } catch {
            return res.status(500).json({
                error: "Account selection failed"
            });
        }
    });

    router.get("/:id/status", requireAccount, (req, res) => {
        res.json({
            account: clientManager.getStatus(req.params.id)
        });
    });

    router.get("/:id/qr", requireAccount, (req, res) => {
        const qr = clientManager.getQR(req.params.id);

        res.json({
            qrAvailable: Boolean(qr),
            qr: qr ?? null
        });
    });

    // Separate image contract preserves the existing internal raw QR endpoint.
    router.get("/:id/qr-image", requireAccount, async (req, res) => {
        const id = req.params.id;
        const unavailable = () => res.json({ id, qrAvailable: false, image: null });
        try {
            const snapshot = clientManager.getQRSnapshot(id);
            if (!snapshot) return unavailable();
            if (!/^[\x21-\x7e]{1,4096}$/.test(snapshot.value)) {
                throw new Error("Invalid QR value");
            }
            const image = await renderQR(snapshot.value);
            // Reject rotation, authentication, replacement and shutdown during encoding.
            if (!clientManager.isCurrentQR(id, snapshot)) return unavailable();
            if (typeof image !== "string" || image.length > 262144 ||
                !/^data:image\/png;base64,iVBORw0KGgo[A-Za-z0-9+/]*={0,2}$/.test(image)) {
                throw new Error("Invalid QR image");
            }
            return res.json({ id, qrAvailable: true, image });
        } catch {
            return res.status(503).json({ error: "QR image unavailable" });
        }
    });

    // Serialize permission mutations per account, including approval membership reads.
    const permissionOperations = new Set();
    function groupPayload(req, res, next) {
        const body = req.body;
        if (!body || typeof body !== "object" || Array.isArray(body) ||
            Object.keys(body).length !== 1 || !validGroupId(body.groupId)) {
            return res.status(400).json({ error: "Invalid group request" });
        }
        next();
    }

    router.get("/:id/groups", requireAccount, async (req, res) => {
        const { id } = req.params;
        try {
            const groups = await clientManager.listGroups(id);
            const approvedGroupIds = accountManager.get(id).approvedGroups;
            const approved = new Set(approvedGroupIds);
            return res.json({ id, groups: groups.map(group => ({
                id: group.id, name: group.name, approved: approved.has(group.id)
            })), approvedGroupIds });
        } catch {
            return res.status(503).json({ error: "Account groups unavailable" });
        }
    });

    function changeGroupApproval(approved) {
        return async (req, res) => {
            const { id } = req.params;
            const { groupId } = req.body;
            if (permissionOperations.has(id)) {
                return res.status(409).json({ error: "Account operation conflict" });
            }
            permissionOperations.add(id);
            try {
                if (approved) {
                    const groups = await clientManager.listGroups(id);
                    if (!groups.some(group => group.id === groupId)) {
                        return res.status(403).json({ error: "Group membership not verified" });
                    }
                    // No asynchronous work between verified membership and persistence.
                    const status = clientManager.getStatus(id);
                    if (!status.connected || !status.authenticated || status.initializing) {
                        return res.status(503).json({ error: "Account groups unavailable" });
                    }
                }
                const account = accountManager.setGroupApproval(id, groupId, approved);
                return res.json({ id, groupId, approved: account.approvedGroups.includes(groupId) });
            } catch {
                return res.status(503).json({ error: "Group permission outcome unverified" });
            } finally {
                permissionOperations.delete(id);
            }
        };
    }

    router.post("/:id/groups/approve", requireAccount, groupPayload, changeGroupApproval(true));
    router.post("/:id/groups/revoke", requireAccount, groupPayload, changeGroupApproval(false));

    // Preflight only: delivery remains disabled in V2 mode.
    const testGroupIds = new Set(String(process.env.WHATSAPP_ALLOWED_TEST_GROUPS || "")
        .split(",").map(value => value.trim()).filter(validGroupId));
    router.post("/:id/delivery/prepare", requireAccount, groupPayload, async (req, res) => {
        const { id } = req.params;
        if (permissionOperations.has(id)) {
            return res.status(409).json({ error: "Account operation conflict" });
        }
        permissionOperations.add(id);
        try {
            const result = await checkReportDestination({ accountManager, clientManager,
                testGroupIds, id, groupId: req.body.groupId });
            return res.status(result.status).json(result.body);
        } finally {
            permissionOperations.delete(id);
        }
    });

    router.post("/:id/delivery/send", requireAccount, createDeliveryHandler({ clientManager, claimDelivery, dispatchClaim }));

    router.post(
        "/:id/connect",
        requireAccount,
        handleOperation(async req => ({
            account: await clientManager.connect(req.params.id)
        }))
    );

    router.post(
        "/:id/disconnect",
        requireAccount,
        handleOperation(async req => ({
            account: await clientManager.disconnect(req.params.id)
        }))
    );

    router.post(
        "/:id/reconnect",
        requireAccount,
        handleOperation(async req => ({
            account: await clientManager.reconnect(req.params.id)
        }))
    );

    return router;
}

module.exports = { createAccountApiRouter };
