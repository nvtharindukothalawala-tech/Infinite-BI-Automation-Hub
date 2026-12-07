import "server-only";

import { getLocalRuntime } from "@/lib/config/local-runtime";
import { NextRequest, NextResponse } from "next/server";
import { z } from "zod";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const requestSchema = z.object({
  group_id: z.string().min(5).max(100).endsWith("@g.us"),
  caption: z.string().trim().min(1).max(500),
  approved: z.literal(true),
  dry_run: z.boolean(),
}).strict();

const responseSchema = z.object({
  success: z.literal(true),
  test_only: z.literal(true),
  group_id: z.string(),
  delivery_status: z.enum([
    "DRY_RUN",
    "SENT",
    "ALREADY_SENT",
    "REVIEW_REQUIRED",
  ]),
  actual_sent: z.boolean(),
  distribution_enabled: z.literal(false),
});

function fail(message: string, status: number) {
  return NextResponse.json(
    {
      success: false,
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

export async function POST(request: NextRequest) {
  const local = getLocalRuntime();

  if (
    process.env.INFINITE_TRUSTED_WORKSTATION_MODE !== "true" ||
    process.env.INFINITE_LOCAL_REPORTING_ENABLED !== "true"
  ) {
    return fail("Local test delivery is disabled.", 403);
  }

  if (
    request.headers.get("host") !== local.frontendHost ||
    request.headers.get("origin") !== local.frontendOrigin ||
    request.headers.get("sec-fetch-site") !== "same-origin" ||
    request.headers.get("x-import-request") !== "1"
  ) {
    return fail("Request rejected.", 403);
  }

  if (
    request.headers.get("content-type")?.split(";")[0] !==
    "application/json"
  ) {
    return fail("JSON request required.", 415);
  }

  const token = process.env.INFINITE_REPORT_API_TOKEN;

  if (!token || token.length < 32) {
    return fail("API authorization unavailable.", 503);
  }

  let payload: z.infer<typeof requestSchema>;

  try {
    payload = requestSchema.parse(await request.json());
  } catch {
    return fail("Invalid test delivery request.", 400);
  }

  if (
    !payload.dry_run &&
    process.env.WHATSAPP_DASHBOARD_TEST_SEND_ENABLED !== "true"
  ) {
    return fail("Live dashboard testing is disabled.", 403);
  }

  try {
    const response = await fetch(
      `${local.backendUrl}/api/whatsapp/test-delivery`,
      {
        method: "POST",
        headers: {
          "X-API-Key": token,
          "Content-Type": "application/json",
          Accept: "application/json",
        },
        body: JSON.stringify(payload),
        cache: "no-store",
        redirect: "error",
        signal: AbortSignal.timeout(30000),
      },
    );

    if (!response.ok) {
      return fail("Test delivery request rejected.", response.status);
    }

    const result = responseSchema.parse(await response.json());

    const validStatus = payload.dry_run
      ? result.delivery_status === "DRY_RUN" &&
        result.actual_sent === false
      : (
          (
            result.delivery_status === "SENT" ||
            result.delivery_status === "ALREADY_SENT"
          ) && result.actual_sent === true
        ) || (
          result.delivery_status === "REVIEW_REQUIRED" &&
          result.actual_sent === false
        );

    if (!validStatus) {
      return fail("Unexpected delivery result.", 502);
    }

    if (result.group_id !== payload.group_id) {
      return fail("Unexpected destination response.", 502);
    }

    return NextResponse.json(result, {
      headers: {
        "Cache-Control": "no-store",
      },
    });

  } catch {
    return fail("Test delivery service unavailable.", 503);
  }
}
