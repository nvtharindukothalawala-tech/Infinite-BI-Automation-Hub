
import "server-only";

import { getLocalRuntime } from "@/lib/config/local-runtime";
import { NextRequest, NextResponse } from "next/server";
import { z } from "zod";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const statusSchema = z.object({
  reachable: z.boolean(),
  connected: z.boolean(),
  authenticated: z.boolean(),
  status: z.string(),
  sending_enabled: z.literal(false),
  distribution_enabled: z.literal(false),
});

function fail(message: string, status: number) {
  return NextResponse.json(
    {
      error: message,
      connected: false,
      sending_enabled: false,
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
    process.env.INFINITE_TRUSTED_WORKSTATION_MODE !== "true"
  ) {
    return fail("WhatsApp integration is disabled.", 403);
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
      `${local.backendUrl}/api/whatsapp/status`,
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
        "WhatsApp status request rejected.",
        response.status,
      );
    }

    const result = statusSchema.parse(
      await response.json(),
    );

    return NextResponse.json(result, {
      headers: {
        "Cache-Control": "no-store",
      },
    });
  } catch {
    return fail("WhatsApp status service unavailable.", 503);
  }
}
