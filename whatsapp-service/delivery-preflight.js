"use strict";

const { validGroupId } = require("./account-registry");

// A point-in-time destination check only. This never reserves, stages or sends a report.
async function checkReportDestination({ accountManager, clientManager, testGroupIds, id, groupId }) {
    const rejected = (status, error) => ({ status, body: { error } });
    const denied = () => rejected(403, "Report destination is not authorized");
    const unavailable = () => rejected(503, "Report destination unavailable");
    const authorized = () => accountManager.getActive()?.id === id &&
        accountManager.get(id).approvedGroups.includes(groupId) && !testGroupIds.has(groupId);
    const ready = () => {
        const status = clientManager.getStatus(id);
        return status.id === id && status.status === "ready" && status.connected === true &&
            status.authenticated === true && status.initializing === false;
    };
    if (!validGroupId(groupId)) return rejected(400, "Invalid group request");
    try {
        if (!authorized()) return denied();
        if (!ready()) return unavailable();
        const groups = await clientManager.listGroups(id);
        // Recheck after the asynchronous read. A selection/permission change cannot
        // turn an earlier snapshot into a successful eligibility result.
        if (!authorized()) return denied();
        if (!ready()) return unavailable();
        const group = groups.find(item => item.id === groupId);
        if (!group || typeof group.name !== "string" || !group.name.trim() ||
            group.name.trim().toLowerCase() === "test") return denied();
        return { status: 200, body: { id, groupId, eligible: true, deliveryEnabled: false } };
    } catch {
        return unavailable();
    }
}

module.exports = { checkReportDestination };
