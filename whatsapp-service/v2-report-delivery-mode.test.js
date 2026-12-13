"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const { readV2ReportDeliveryMode } = require("./v2-report-delivery-mode");
const flag = "WHATSAPP_V2_REPORT_DELIVERY_ENABLED";
const valid = { [flag]: "true", WHATSAPP_V2_ACCOUNT_MODE: "true",
    INFINITE_TRUSTED_WORKSTATION_MODE: "true", INFINITE_RUNTIME_PROFILE: "local",
    INFINITE_LOCAL_REPORTING_ENABLED: "true" };
test("V2 delivery opt-in defaults to false", () => {
    assert.equal(readV2ReportDeliveryMode({}), false);
    assert.equal(readV2ReportDeliveryMode({ ...valid, [flag]: "false" }), false);
});
test("V2 delivery opt-in recognizes only a safe local configuration", () => {
    assert.equal(readV2ReportDeliveryMode(valid), true);
});
for (const value of ["", "TRUE", "1", " true "]) {
    test(`reject invalid V2 delivery value ${JSON.stringify(value)}`, () => {
        assert.throws(() => readV2ReportDeliveryMode({ ...valid, [flag]: value }));
    });
}
for (const key of ["WHATSAPP_V2_ACCOUNT_MODE", "INFINITE_TRUSTED_WORKSTATION_MODE",
    "INFINITE_LOCAL_REPORTING_ENABLED", "INFINITE_RUNTIME_PROFILE"]) {
    test(`reject unsafe ${key}`, () => {
        assert.throws(() => readV2ReportDeliveryMode({ ...valid, [key]: "false" }));
    });
}
for (const key of ["WHATSAPP_GATEWAY_ENABLED", "WHATSAPP_DEV_SEND_ENABLED",
    "WHATSAPP_REPORT_SEND_ENABLED", "WHATSAPP_DASHBOARD_TEST_SEND_ENABLED",
    "INFINITE_FINANCIAL_DISTRIBUTION_ENABLED"]) {
    test(`reject conflicting ${key}`, () => {
        assert.throws(() => readV2ReportDeliveryMode({ ...valid, [key]: "true" }));
        assert.throws(() => readV2ReportDeliveryMode({ ...valid, [key]: "FALSE" }));
    });
}
