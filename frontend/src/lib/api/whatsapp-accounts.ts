import "server-only";

import { getLocalRuntime } from "@/lib/config/local-runtime";
import { NextRequest, NextResponse } from "next/server";
import { z } from "zod";
import { reportPrepareInput, reportPrepareResult, reportSendResult } from "@/lib/schemas/account-report-preparation";

const headers = { "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer" };
const identity = z.string().regex(/^[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$/);
const label = z.string().trim().min(1).max(80);
const publicAccount = z.object({ id: identity, label }).strict();
const account = publicAccount.extend({
  status: z.enum(["disconnected", "initializing", "qr_ready", "authenticated", "ready", "auth_failure", "error", "disconnecting"]),
  connected: z.boolean(), authenticated: z.boolean(), qrReady: z.boolean(), initializing: z.boolean(),
}).strict().refine(a => a.connected === (a.status === "ready") && (!a.connected || a.authenticated) && (!a.qrReady || (a.status === "qr_ready" && !a.authenticated)));
const listSchema = z.object({ accounts: z.array(account), activeAccountId: identity.nullable() }).strict().refine(value => {
  const ids = new Set(value.accounts.map(a => a.id));
  return ids.size === value.accounts.length && (value.activeAccountId === null || ids.has(value.activeAccountId));
});
const selectionSchema = z.object({ activeAccount: publicAccount }).strict();
const createSchema = z.object({ account: publicAccount }).strict();
const statusSchema = z.object({ account }).strict();
const qrSchema = z.discriminatedUnion("qrAvailable", [
  z.object({ qrAvailable: z.literal(true), qr: z.string().min(1).max(4096).regex(/^[\x21-\x7e]+$/).refine(value => !/[^\x21-\x7e]/.test(value)) }).strict(),
  z.object({ qrAvailable: z.literal(false), qr: z.null() }).strict(),
]);
const qrImageSchema = z.discriminatedUnion("qrAvailable", [
  z.object({ id: identity, qrAvailable: z.literal(true), image: z.string().max(262144).refine(value => {
    const prefix = "data:image/png;base64,";
    if (!value.startsWith(prefix)) return false;
    const encoded = value.slice(prefix.length);
    const png = Buffer.from(encoded, "base64");
    if (png.toString("base64") !== encoded || png.length < 33 ||
        png.subarray(0, 16).toString("hex") !== "89504e470d0a1a0a0000000d49484452" ||
        png.subarray(-12).toString("hex") !== "0000000049454e44ae426082") return false;
    const width = png.readUInt32BE(16), height = png.readUInt32BE(20);
    return width >= 1 && width === height && width <= 2048;
  }) }).strict(),
  z.object({ id: identity, qrAvailable: z.literal(false), image: z.null() }).strict(),
]);
const createInput = z.object({ label }).strict();
const groupIdentity = z.string().max(100).regex(/^[0-9]+(?:-[0-9]+)?@g\.us$/).refine(value => !/\s/.test(value));
const groupInput = z.object({ groupId: groupIdentity }).strict();
const groupListSchema = z.object({ id: identity, groups: z.array(z.object({ id: groupIdentity, name: z.string().min(1).max(256).refine(name => Boolean(name.trim())), approved: z.boolean() }).strict()).max(1000), approvedGroupIds: z.array(groupIdentity).max(1000) }).strict().refine(value => {
  const approved = new Set(value.approvedGroupIds);
  return approved.size === value.approvedGroupIds.length && new Set(value.groups.map(group => group.id)).size === value.groups.length && value.groups.every(group => group.approved === approved.has(group.id));
});
const groupPermissionSchema = z.object({ id: identity, groupId: groupIdentity, approved: z.boolean() }).strict();
const emptyInput = z.object({}).strict();
const deliveryFlags = ["WHATSAPP_GATEWAY_ENABLED", "WHATSAPP_DEV_SEND_ENABLED", "WHATSAPP_REPORT_SEND_ENABLED", "WHATSAPP_DASHBOARD_TEST_SEND_ENABLED", "INFINITE_FINANCIAL_DISTRIBUTION_ENABLED"];

export type AccountOperation = "list" | "create" | "status" | "qr" | "qr-image" | "connect" | "disconnect" | "reconnect" | "select" | "groups" | "groups/approve" | "groups/revoke" | "report-prepare" | "report-send";
const timeouts: Record<AccountOperation, number> = { list: 15000, create: 20000, status: 15000, qr: 15000, "qr-image": 15000, connect: 210000, disconnect: 75000, reconnect: 270000, select: 20000, groups: 30000, "groups/approve": 35000, "groups/revoke": 20000, "report-prepare": 60000, "report-send": 150000 };

function fail(error: string, status: number) {
  return NextResponse.json({ error }, { status, headers });
}

async function readBounded(body: ReadableStream<Uint8Array> | null, limit: number): Promise<string> {
  if (!body) throw new Error("Missing body");
  const reader = body.getReader();
  const chunks: Uint8Array[] = [];
  let size = 0;
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      size += value.byteLength;
      if (size > limit) {
        await reader.cancel();
        throw new Error("Body too large");
      }
      chunks.push(value);
    }
    return new TextDecoder("utf-8", { fatal: true }).decode(Buffer.concat(chunks));
  } finally {
    reader.releaseLock();
  }
}

export async function handleAccountRequest(request: NextRequest, operation: AccountOperation, id?: string) {
  const post = operation !== "list" && operation !== "status" && operation !== "qr" && operation !== "qr-image" && operation !== "groups";
  const preparation = operation === "report-prepare";
  const sending = operation === "report-send";
  const groupMutation = operation === "groups/approve" || operation === "groups/revoke";
  const uncertain = "Account operation outcome unverified. Refresh account status before retrying.";
  try {
    const local = getLocalRuntime();
    const deliveryMode = process.env.WHATSAPP_V2_REPORT_DELIVERY_ENABLED ?? "false";
    if ((deliveryMode !== "true" && deliveryMode !== "false") ||
        (deliveryMode === "true" && process.env.INFINITE_LOCAL_REPORTING_ENABLED !== "true")) {
      return fail("Invalid V2 report delivery configuration.", 403);
    }
    if (process.env.WHATSAPP_V2_ACCOUNT_MODE !== "true" ||
        process.env.INFINITE_TRUSTED_WORKSTATION_MODE !== "true" ||
        (process.env.INFINITE_RUNTIME_PROFILE ?? "local") !== "local" ||
        deliveryFlags.some(key => (process.env[key] ?? "false") !== "false")) {
      return fail("V2 account management is disabled.", 403);
    }
    if (request.method !== (post ? "POST" : "GET") ||
        request.headers.get("host") !== local.frontendHost ||
        request.headers.get("sec-fetch-site") !== "same-origin" ||
        request.headers.get("x-import-request") !== "1" ||
        (post && request.headers.get("origin") !== local.frontendOrigin) ||
        request.nextUrl.search !== "") {
      return fail("Request rejected.", 403);
    }
    if (sending && deliveryMode !== "true") return fail("V2 report delivery is disabled.", 403);
    if ((preparation || sending) && process.env.INFINITE_LOCAL_REPORTING_ENABLED !== "true") return fail("Local reporting is disabled.", 403);
    const token = process.env.INFINITE_REPORT_API_TOKEN;
    if (!token || token.length < 32 || !/^[\x21-\x7e]+$/.test(token)) return fail("API authorization unavailable.", 503);
    const base = operation === "list" || operation === "create";
    if (base ? id !== undefined : !identity.safeParse(id).success) return fail("Invalid account ID.", 400);
    let payload: object | undefined;
    let groupId: string | undefined;
    let batchId: string | undefined;
    if (post) {
      if (request.headers.get("content-type")?.split(";")[0].trim().toLowerCase() !== "application/json") return fail("JSON required.", 415);
      try {
        const data: unknown = JSON.parse(await readBounded(request.body, 4096));
        if (preparation || sending) {
          const parsed = reportPrepareInput.parse(data);
          groupId = parsed.group_id;
          batchId = parsed.batch_id;
          payload = parsed;
        } else if (groupMutation) {
          const parsed = groupInput.parse(data);
          groupId = parsed.groupId;
          payload = parsed;
        } else {
          payload = (operation === "create" ? createInput : emptyInput).parse(data);
        }
      } catch {
        return fail("Invalid account request.", 400);
      }
    }
    const path = "/api/whatsapp/accounts" + (base ? "" : `/${id}/${operation}`);
    const response = await fetch(local.backendUrl + path, {
      method: post ? "POST" : "GET",
      headers: { "X-API-Key": token, Accept: "application/json", ...(post ? { "Content-Type": "application/json" } : {}) },
      body: post ? JSON.stringify(payload) : undefined,
      cache: "no-store", redirect: "error", signal: AbortSignal.timeout(timeouts[operation]),
    });
    if (!response.ok) {
      await response.body?.cancel();
      if (sending) return fail("Delivery outcome unverified. Review history before any further action.", 503);
      if ([400, 403, 404, 409, 422].includes(response.status)) return fail("Account request rejected.", response.status);
      return fail(preparation ? "Report preparation unavailable. Refresh and review the destination." : post ? uncertain : "Account service unavailable.", 503);
    }
    if (response.status !== (operation === "create" ? 201 : 200)) throw new Error("Invalid response status");
    const data: unknown = JSON.parse(await readBounded(response.body, 1024 * 1024));
    if (operation === "list") return NextResponse.json(listSchema.parse(data), { headers });
    if (operation === "create") return NextResponse.json(createSchema.parse(data), { status: 201, headers });
    if (operation === "qr-image") {
      const result = qrImageSchema.parse(data);
      if (result.id !== id) throw new Error("Account identity mismatch");
      return NextResponse.json(result, { headers });
    }
    if (operation === "qr") return NextResponse.json(qrSchema.parse(data), { headers });
    if (operation === "groups") {
      const result = groupListSchema.parse(data);
      if (result.id !== id) throw new Error("Account identity mismatch");
      return NextResponse.json(result, { headers });
    }
    if (sending) {
      const result = reportSendResult.parse(data);
      if (result.id !== id || result.group_id !== groupId || result.batch_id !== batchId) throw new Error("Report delivery identity mismatch");
      return NextResponse.json(result, { headers });
    }
    if (preparation) {
      const result = reportPrepareResult.parse(data);
      if (result.id !== id || result.group_id !== groupId || result.batch_id !== batchId) throw new Error("Report preparation identity mismatch");
      return NextResponse.json(deliveryMode === "true" ? { ...result, delivery_configured: result.preparation_status === "READY_FOR_REVIEW" } : result, { headers });
    }
    if (groupMutation) {
      const result = groupPermissionSchema.parse(data);
      if (result.id !== id || result.groupId !== groupId || result.approved !== (operation === "groups/approve")) throw new Error("Group permission mismatch");
      return NextResponse.json(result, { headers });
    }
    if (operation === "select") {
      const result = selectionSchema.parse(data);
      if (result.activeAccount.id !== id) throw new Error("Account identity mismatch");
      return NextResponse.json(result, { headers });
    }
    const result = statusSchema.parse(data);
    if (result.account.id !== id) throw new Error("Account identity mismatch");
    return NextResponse.json(result, { headers });
  } catch {
    if (sending) return fail("Delivery outcome unverified. Review history before any further action.", 503);
    return fail(preparation ? "Report preparation unavailable. Refresh and review the destination." : post ? uncertain : "Account service unavailable.", 503);
  }
}
