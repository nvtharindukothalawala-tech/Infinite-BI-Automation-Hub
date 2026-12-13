"use strict";

const FLAG = "WHATSAPP_V2_REPORT_DELIVERY_ENABLED";
const LEGACY_FLAGS = ["WHATSAPP_GATEWAY_ENABLED", "WHATSAPP_DEV_SEND_ENABLED",
    "WHATSAPP_REPORT_SEND_ENABLED", "WHATSAPP_DASHBOARD_TEST_SEND_ENABLED",
    "INFINITE_FINANCIAL_DISTRIBUTION_ENABLED"];

// An opt-in request is not authorization to deliver a report.
function readV2ReportDeliveryMode(env = process.env) {
    const value = env[FLAG] ?? "false";
    if (value !== "true" && value !== "false") {
        throw new Error("Invalid V2 report delivery configuration.");
    }
    if (value === "false") return false;
    if (env.WHATSAPP_V2_ACCOUNT_MODE !== "true" ||
        env.INFINITE_TRUSTED_WORKSTATION_MODE !== "true" ||
        (env.INFINITE_RUNTIME_PROFILE ?? "local") !== "local" ||
        env.INFINITE_LOCAL_REPORTING_ENABLED !== "true" ||
        LEGACY_FLAGS.some(key => (env[key] ?? "false") !== "false")) {
        throw new Error("Unsafe V2 report delivery configuration.");
    }
    return true;
}

module.exports = { readV2ReportDeliveryMode };
