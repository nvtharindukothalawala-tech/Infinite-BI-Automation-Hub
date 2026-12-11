"use strict";

const crypto = require("node:crypto");

const TOKEN_HEADER = "X-WhatsApp-Token";

function createAccountApiAuth(secret) {
    if (
        typeof secret !== "string" ||
        Buffer.byteLength(secret, "utf8") < 32
    ) {
        throw new Error(
            "A secure account API token is required."
        );
    }

    const expected = Buffer.from(secret, "utf8");

    return function authorizeAccountApi(req, res, next) {
        const supplied = req.get(TOKEN_HEADER);

        if (
            typeof supplied !== "string" ||
            !supplied
        ) {
            return res.status(401).json({
                error: "Unauthorized"
            });
        }

        const received = Buffer.from(supplied, "utf8");

        if (
            received.length !== expected.length ||
            !crypto.timingSafeEqual(received, expected)
        ) {
            return res.status(401).json({
                error: "Unauthorized"
            });
        }

        return next();
    };
}

module.exports = {
    createAccountApiAuth
};
