"use strict";
// The capability exists only inside the handler for a successfully claimed ticket.
function createClaimScope({ readMode, now = () => Date.now() }) {
    const active = new Map();
    const authorize = ({ id, groupId, reservationKey }) => {
        const entry = active.get(reservationKey);
        return readMode() === true && !!entry && entry.id === id &&
            entry.groupId === groupId && now() < entry.deadline;
    };
    async function dispatch(manager, id, input) {
        const key = input.reservationKey;
        if (readMode() !== true || active.has(key)) return { status: "REJECTED", actualSent: false };
        active.set(key, { id, groupId: input.groupId, deadline: now() + 30000 });
        try { return await manager.sendReportImage(id, input); }
        finally { active.delete(key); }
    }
    return { authorize, dispatch };
}
module.exports = { createClaimScope };
