import { getLocalRuntime } from "@/lib/config/local-runtime";
import "server-only";

import { NextRequest, NextResponse } from "next/server";

import {
  COOKIE_NAME,
  createOperatorSession,
  verifyOperatorSession,
  safeEqual,
} from "@/lib/security/operator-session";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

function reply(data: object, status = 200) {

  return NextResponse.json(data, {
    status,
    headers: {
      "Cache-Control": "no-store",
    },
  });
}

function enabled(): boolean {

  return (
    process.env.INFINITE_IMPORT_DEV_ENABLED === "true" &&
    process.env.INFINITE_IMPORT_UI_EXECUTION_ENABLED === "true"
  );
}

function allowed(request: NextRequest): boolean {

  return (
    request.headers.get("host") === getLocalRuntime().frontendHost &&
    request.headers.get("origin") === getLocalRuntime().frontendOrigin &&
    request.headers.get("x-import-request") === "1" &&
    request.headers.get("sec-fetch-site") !== "cross-site"
  );
}

let failures = 0;
let blockedUntil = 0;

export async function POST(request: NextRequest) {

  if (!enabled() || !allowed(request)) {
    return reply({ error: "Authorization disabled or rejected." }, 403);
  }

  if (
    verifyOperatorSession(
      request.cookies.get(COOKIE_NAME)?.value,
    )
  ) {
    return reply({ authorized: true });
  }

  if (Date.now() < blockedUntil) {
    return reply({ error: "Too many attempts. Try again later." }, 429);
  }

  const expected = process.env.INFINITE_IMPORT_OPERATOR_CODE;

  if (!expected || expected.length < 12) {
    return reply({ error: "Authorization unavailable." }, 503);
  }

  try {

    if (
      !request.headers.get("content-type")
        ?.toLowerCase().startsWith("application/json")
    ) {
      return reply({ error: "JSON required." }, 415);
    }

    if (!request.body) {
      return reply({ error: "Request body required." }, 400);
    }

    const reader = request.body.getReader();
    const chunks: Uint8Array[] = [];
    let size = 0;

    try {

      while (true) {

        const { done, value } = await reader.read();

        if (done) break;

        size += value.byteLength;

        if (size > 1024) {

          await reader.cancel();

          return reply({ error: "Request too large." }, 413);
        }

        chunks.push(value);
      }

    } finally {

      reader.releaseLock();
    }

    const data = JSON.parse(
      Buffer.concat(chunks).toString("utf8"),
    );

    if (
      typeof data.operator_code !== "string" ||
      data.operator_code.length > 128 ||
      !safeEqual(data.operator_code, expected)
    ) {

      failures += 1;

      if (failures >= 5) {

        blockedUntil = Date.now() + 5 * 60 * 1000;

        failures = 0;
      }

      return reply({ error: "Invalid operator code." }, 401);
    }

    const session = createOperatorSession();

    failures = 0;

    const response = reply({ authorized: true });

    response.cookies.set(COOKIE_NAME, session, {
      httpOnly: true,
      sameSite: "strict",
      secure: false,
      path: "/api/imports",
    });

    return response;

  } catch {

    return reply({ error: "Authorization failed." }, 503);
  }
}

export async function GET(request: NextRequest) {

  if (
    !enabled() ||
    request.headers.get("host") !== getLocalRuntime().frontendHost ||
    request.headers.get("x-import-request") !== "1" ||
    request.headers.get("sec-fetch-site") === "cross-site"
  ) {
    return reply({ authorized: false }, 403);
  }

  return reply({
    authorized: verifyOperatorSession(
      request.cookies.get(COOKIE_NAME)?.value,
    ),
  });
}
