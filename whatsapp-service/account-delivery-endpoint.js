"use strict";

const { validGroupId } = require("./account-registry");
const { readV2ReportDeliveryMode } = require("./v2-report-delivery-mode");

// Only a trusted, atomic claim provider may supply the archived image and approvals.
// No provider is installed in production until the backend reservation bridge exists.
function createDeliveryHandler({ clientManager, claimDelivery, dispatchClaim, readMode = readV2ReportDeliveryMode }) {
    return async (req, res) => {
        const fail = (status, error) => res.status(status).json({ error });
        try {
            if (readMode() !== true || typeof claimDelivery !== "function")
                return fail(403, "Account delivery disabled");
        } catch { return fail(403, "Account delivery disabled"); }
        const { id } = req.params;
        const body = req.body;
        if (!req.is("application/json") || !body || typeof body !== "object" || Array.isArray(body) ||
            Object.keys(body).length !== 2 || !validGroupId(body.groupId) ||
            typeof body.ticket !== "string" || !/^[a-f0-9]{64}$/.test(body.ticket))
            return fail(400, "Invalid delivery request");
        const { groupId, ticket } = body;
        const uncertain = () => res.status(200).json({ id, groupId, status: "REVIEW_REQUIRED", actualSent: false });
        try {
            // Provider contract: durable one-time claim, bound to account, group and archive.
            const claim = await claimDelivery({ id, groupId, ticket });
            if (!claim) return fail(409, "Delivery authorization unavailable");
            if (claim.id !== id || claim.groupId !== groupId || claim.ticket !== ticket ||
                claim.approved !== true || claim.sourceConfirmed !== true ||
                typeof claim.reservationKey !== "string" || !claim.reservationKey.endsWith(`:${groupId}`))
                return uncertain();
            if (readMode() !== true) return uncertain();
            const input = {
                groupId, png: claim.png, caption: claim.caption, reservationKey: claim.reservationKey,
                approved: claim.approved, sourceConfirmed: claim.sourceConfirmed
            };
            const result = typeof dispatchClaim === "function"
                ? await dispatchClaim(id, input) : await clientManager.sendReportImage(id, input);
            if (result?.status === "SENT" && result.actualSent === true &&
                typeof result.messageId === "string" && result.messageId.trim() && result.messageId.length <= 512)
                return res.status(200).json({ id, groupId, status: "SENT", actualSent: true, messageId: result.messageId });
            // Once claimed, never advertise a retryable failure, even for a transport rejection.
            return uncertain();
        } catch { return uncertain(); }
    };
}
module.exports = { createDeliveryHandler };
