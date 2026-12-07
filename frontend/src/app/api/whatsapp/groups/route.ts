
import "server-only";

import { getLocalRuntime } from "@/lib/config/local-runtime";
import { NextRequest, NextResponse } from "next/server";
import { z } from "zod";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const groupsSchema = z.object({
  success: z.literal(true),
  count: z.number().int().nonnegative(),
  groups: z.array(
    z.object({
      id: z.string().endsWith("@g.us"),
      name: z.string().min(1),
    }),
  ),
  distribution_enabled: z.literal(false),
});

function fail(message: string, status: number) {
  return NextResponse.json(
    {
      error: message,
      groups: [],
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
      `${local.backendUrl}/api/whatsapp/groups`,
      {
        method: "GET",
        headers: {
          "X-API-Key": token,
          Accept: "application/json",
        },
        cache: "no-store",
        redirect: "error",
        signal: AbortSignal.timeout(15000),
      },
    );

    if (!response.ok) {
      return fail(
        "WhatsApp group retrieval rejected.",
        response.status,
      );
    }

    const result = groupsSchema.parse(
      await response.json(),
    );

    if (result.count !== result.groups.length) {
      return fail("Invalid group response.", 502);
    }

    return NextResponse.json(result, {
      headers: {
        "Cache-Control": "no-store",
      },
    });
  } catch {
    return fail("WhatsApp group service unavailable.", 503);
  }
}
