import "server-only";

import { getLocalRuntime } from "@/lib/config/local-runtime";
import { NextRequest, NextResponse } from "next/server";
import { z } from "zod";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const historyItemSchema = z.object({
  history_id: z.string().regex(/^[a-f0-9]{64}$/),
  destination_label: z.string(),
  status: z.enum([
    "SENT",
    "DRY_RUN",
    "IN_PROGRESS",
    "REVIEW_REQUIRED",
    "BLOCKED",
    "FAILED",
    "DUPLICATE_SKIPPED",
  ]),
  dry_run: z.boolean(),
  actual_sent: z.boolean(),
  attempt_count: z.number().int().nonnegative(),
  updated_at_utc: z.string(),
}).strict();

const historySchema = z.object({
  success: z.literal(true),
  count: z.number().int().nonnegative(),
  history: z.array(historyItemSchema).max(50),
  distribution_enabled: z.literal(false),
}).strict();

function fail(message: string, status: number) {
  return NextResponse.json(
    {
      error: message,
      distribution_enabled: false,
    },
    {
      status,
      headers: {
        "Cache-Control": "no-store",
      },
    },
  );
}

export async function GET(request: NextRequest) {
  const local = getLocalRuntime();

  if (
    process.env.INFINITE_TRUSTED_WORKSTATION_MODE !== "true" ||
    process.env.INFINITE_LOCAL_REPORTING_ENABLED !== "true"
  ) {
    return fail("Delivery history is disabled.", 403);
  }

  if (
    request.headers.get("host") !== local.frontendHost ||
    request.headers.get("sec-fetch-site") !== "same-origin" ||
    request.headers.get("x-import-request") !== "1"
  ) {
    return fail("Request rejected.", 403);
  }

  const token = process.env.INFINITE_REPORT_API_TOKEN;

  if (!token || token.length < 32) {
    return fail("API authorization unavailable.", 503);
  }

  try {
    const response = await fetch(
      `${local.backendUrl}/api/whatsapp/history`,
      {
        method: "GET",
        headers: {
          "X-API-Key": token,
          Accept: "application/json",
        },
        cache: "no-store",
        redirect: "error",
        signal: AbortSignal.timeout(10000),
      },
    );

    if (!response.ok) {
      return fail(
        "Delivery history request rejected.",
        response.status,
      );
    }

    const result = historySchema.parse(
      await response.json(),
    );

    if (result.count !== result.history.length) {
      return fail("Invalid delivery history.", 502);
    }

    return NextResponse.json(result, {
      headers: {
        "Cache-Control": "no-store",
      },
    });
  } catch {
    return fail("Delivery history unavailable.", 503);
  }
}
