import "server-only";
import { getLocalRuntime } from "@/lib/config/local-runtime";
import { NextRequest, NextResponse } from "next/server";
import { z } from "zod";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";
const requestSchema = z.object({
  report_date: z.string().regex(/^\d{4}-\d{2}-\d{2}$/),
  batch_id: z.string().min(1).max(160),
  group_id: z.string().min(5).max(100).endsWith("@g.us"),
  caption: z.string().trim().min(1).max(500),
  approved: z.literal(true),
  source_confirmed: z.literal(true),
}).strict();
const responseSchema = z.object({
  success: z.literal(true), group_id: z.string(), batch_id: z.string(),
  delivery_status: z.enum(["SENT", "ALREADY_SENT", "REVIEW_REQUIRED"]),
  actual_sent: z.boolean(),
}).strict();
const headers = { "Cache-Control": "no-store" };
function fail(error: string, status: number) {
  return NextResponse.json({ success: false, error }, { status, headers });
}
function localRequest(request: NextRequest, post = false) {
  const local = getLocalRuntime();
  return process.env.INFINITE_TRUSTED_WORKSTATION_MODE === "true" &&
    process.env.INFINITE_LOCAL_REPORTING_ENABLED === "true" &&
    request.headers.get("host") === local.frontendHost &&
    request.headers.get("sec-fetch-site") === "same-origin" &&
    request.headers.get("x-import-request") === "1" &&
    (!post || request.headers.get("origin") === local.frontendOrigin);
}
function settings() {
  const test = new Set((process.env.WHATSAPP_ALLOWED_TEST_GROUPS || "").split(",").map(v => v.trim()));
  const ids = [...new Set((process.env.WHATSAPP_ALLOWED_REPORT_GROUPS || "").split(",").map(v => v.trim()).filter(v => v.endsWith("@g.us") && !test.has(v)))];
  const enabled = ["WHATSAPP_REPORT_SEND_ENABLED", "WHATSAPP_GATEWAY_ENABLED", "WHATSAPP_DEV_SEND_ENABLED"].every(k => process.env[k] === "true");
  return { ids, enabled };
}
export async function GET(request: NextRequest) {
  if (!localRequest(request)) return fail("Request rejected.", 403);
  return NextResponse.json({ success: true, ...settings() }, { headers });
}
export async function POST(request: NextRequest) {
  if (!localRequest(request, true)) return fail("Request rejected.", 403);
  if (request.headers.get("content-type")?.split(";")[0] !== "application/json") return fail("JSON required.", 415);
  const parsed = requestSchema.safeParse(await request.json().catch(() => null));
  if (!parsed.success) return fail("Invalid delivery request.", 400);
  const payload = parsed.data;
  const config = settings();
  if (!config.enabled || !config.ids.includes(payload.group_id)) return fail("Report delivery or destination is not authorized.", 403);
  const token = process.env.INFINITE_REPORT_API_TOKEN;
  if (!token || token.length < 32) return fail("API authorization unavailable.", 503);
  try {
    const response = await fetch(`${getLocalRuntime().backendUrl}/api/whatsapp/report-delivery`, {
      method: "POST", headers: { "X-API-Key": token, "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify(payload), cache: "no-store", redirect: "error", signal: AbortSignal.timeout(60000),
    });
    if (!response.ok) {
      const body = await response.json().catch(() => null);
      if ([400, 403, 409, 422].includes(response.status)) return fail(typeof body?.detail === "string" ? body.detail : "Report delivery rejected.", response.status);
      return fail("Delivery outcome not verified. Check WhatsApp and history; do not retry blindly.", 503);
    }
    const result = responseSchema.parse(await response.json());
    if (result.group_id !== payload.group_id || result.batch_id !== payload.batch_id || result.actual_sent !== (result.delivery_status !== "REVIEW_REQUIRED")) throw new Error("Invalid response");
    return NextResponse.json(result, { headers });
  } catch {
    return fail("Delivery outcome not verified. Check WhatsApp and history; do not retry blindly.", 503);
  }
}
