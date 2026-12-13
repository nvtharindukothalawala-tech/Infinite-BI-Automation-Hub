"use strict";
const { validGroupId } = require('./account-registry');
const { readV2ReportDeliveryMode } = require('./v2-report-delivery-mode');
const uuid = /^[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$/;
const hex = /^[a-f0-9]{64}$/;
const maxImage = 10 * 1024 * 1024;
const maxResponse = Math.ceil(maxImage / 3) * 4 + 8192;
const tokenValid = value => typeof value === 'string' && value.length >= 32 && /^[\x21-\x7e]+$/.test(value);

// The future internal route must require both the backend key and WhatsApp token.
// Not installed in the production router by this module.
function createClaimProvider({ env = process.env, fetchImpl = fetch } = {}) {
    return async ({ id, groupId, ticket }) => {
        try {
            if (!readV2ReportDeliveryMode(env) || !tokenValid(env.INFINITE_REPORT_API_TOKEN) ||
                !tokenValid(env.WHATSAPP_INTERNAL_API_TOKEN) || typeof id !== 'string' || !uuid.test(id) || id.length !== 36 ||
                !validGroupId(groupId) || typeof ticket !== 'string' || ticket.length !== 64 || !hex.test(ticket)) return null;
            const response = await fetchImpl(`http://127.0.0.1:8000/api/whatsapp/accounts/${id}/delivery-claim`, {
                method: 'POST', redirect: 'error', cache: 'no-store', signal: AbortSignal.timeout(15000),
                headers: { 'X-API-Key': env.INFINITE_REPORT_API_TOKEN, 'X-WhatsApp-Token': env.WHATSAPP_INTERNAL_API_TOKEN,
                    'Content-Type': 'application/json', Accept: 'application/json' },
                body: JSON.stringify({ groupId, ticket })
            });
            if (response.status !== 200 || !response.body) { await response.body?.cancel(); return null; }
            const reader = response.body.getReader();
            const chunks = []; let length = 0;
            try {
                while (true) {
                    const { done, value } = await reader.read();
                    if (done) break;
                    length += value.byteLength;
                    if (length > maxResponse) { await reader.cancel(); return null; }
                    chunks.push(Buffer.from(value));
                }
            } finally { reader.releaseLock(); }
            const claim = JSON.parse(Buffer.concat(chunks).toString('utf8'));
            const keys = ['id','groupId','ticket','reservationKey','caption','png','approved','sourceConfirmed'];
            if (!claim || typeof claim !== 'object' || Array.isArray(claim) || Object.keys(claim).length !== keys.length ||
                !keys.every(key => Object.hasOwn(claim, key)) || claim.id !== id || claim.groupId !== groupId || claim.ticket !== ticket ||
                claim.approved !== true || claim.sourceConfirmed !== true || typeof claim.reservationKey !== 'string' ||
                claim.reservationKey.length > 400 || !claim.reservationKey.endsWith(`:${groupId}`) ||
                !/^report-v1-\d{4}-\d{2}-\d{2}-run-[1-9][0-9]*$/.test(claim.reservationKey.slice(0, -(groupId.length + 1))) ||
                typeof claim.caption !== 'string' || !claim.caption.trim() || claim.caption.length > 500 ||
                typeof claim.png !== 'string' || claim.png.length > Math.ceil(maxImage / 3) * 4) return null;
            const png = Buffer.from(claim.png, 'base64');
            if (png.toString('base64') !== claim.png || png.length <= 8 || png.length > maxImage ||
                !png.subarray(0,8).equals(Buffer.from([137,80,78,71,13,10,26,10])) || !readV2ReportDeliveryMode(env)) return null;
            return { ...claim, png };
        } catch { return null; }
    };
}
module.exports = { createClaimProvider };
