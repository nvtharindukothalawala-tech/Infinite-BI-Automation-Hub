import "server-only";

import { getLocalRuntime } from "@/lib/config/local-runtime";
import {
  COOKIE_NAME,
  verifyOperatorSession,
} from "@/lib/security/operator-session";

import { NextRequest, NextResponse } from "next/server";
import { z } from "zod";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const requestSchema = z.discriminatedUnion("action", [
  z.object({
    action: z.literal("candidates"),
    business_date: z.iso.date(),
  }).strict(),
  z.object({
    action: z.literal("verify"),
    business_date: z.iso.date(),
    run_id: z.number().int().positive(),
  }).strict(),
  z.object({
    action: z.literal("confirm"),
    business_date: z.iso.date(),
    run_id: z.number().int().positive(),
    source_confirmed: z.literal(true),
  }).strict(),
]);

const snapshotSchema = z.object({
  business_date: z.iso.date(),
  run_id: z.number().int().positive(),
  mapping_sha256: z.string().regex(/^[a-f0-9]{64}$/),
  sales_rows: z.number().int().positive(),
  returns_rows: z.number().int().nonnegative(),
  sales_cents: z.number().int(),
  returns_cents: z.number().int(),
  revenue_cents: z.number().int(),
  latest_transaction: z.string().nullable(),
  source_completeness_verified: z.literal(false),
});

const candidatesSchema = z.object({
  business_date: z.iso.date(),
  registry_initialized: z.boolean(),
  confirmed_run_id: z.number().int().positive().nullable(),
  total: z.number().int().nonnegative(),
  candidates: z.array(snapshotSchema.extend({
    status: z.enum([
      "UNCONFIRMED",
      "PROVISIONAL",
      "CONFIRMED_CLOSING",
    ]),
  })),
  source_completeness_verified: z.literal(false),
  distribution_enabled: z.literal(false),
});

const verificationSchema = snapshotSchema.extend({
  batch_id: z.string().min(1),
  archive_integrity_verified: z.literal(true),
  transaction_replay_verified: z.literal(true),
  distribution_enabled: z.literal(false),
});

const confirmationSchema = verificationSchema.extend({
  status: z.literal("CONFIRMED_CLOSING"),
  user_source_confirmed: z.literal(true),
  confirmed_at_utc: z.string().min(1),
});

function fail(message: string, status: number) {
  return NextResponse.json(
    { error: message },
    {
      status,
      headers: { "Cache-Control": "no-store" },
    },
  );
}

export async function POST(request: NextRequest) {

  if (
    process.env.INFINITE_IMPORT_DEV_ENABLED !== "true" ||
    process.env.INFINITE_IMPORT_UI_EXECUTION_ENABLED !== "true"
  ) {
    return fail("Historical management is disabled.", 403);
  }

  const local = getLocalRuntime();

  if (
    request.headers.get("origin") !== local.frontendOrigin ||
    request.headers.get("host") !== local.frontendHost ||
    request.headers.get("x-import-request") !== "1" ||
    request.headers.get("sec-fetch-site") !== "same-origin"
  ) {
    return fail("Request rejected.", 403);
  }

  const trustedWorkstation =
    process.env.INFINITE_LOCAL_REPORTING_ENABLED === "true" &&
    process.env.INFINITE_TRUSTED_WORKSTATION_MODE === "true" &&
    local.frontendOrigin === "http://127.0.0.1:3000" &&
    local.frontendHost === "127.0.0.1:3000";

  if (
    !trustedWorkstation &&
    !verifyOperatorSession(
      request.cookies.get(COOKIE_NAME)?.value,
    )
  ) {
    return fail("Operator authorization required.", 401);
  }

  const token = process.env.INFINITE_IMPORT_DEV_TOKEN;

  if (!token || token.length < 32) {
    return fail("Historical API unavailable.", 503);
  }

  if (
    !request.headers.get("content-type")
      ?.toLowerCase().startsWith("application/json")
  ) {
    return fail("JSON request required.", 415);
  }

  let input: z.infer<typeof requestSchema>;

  try {

    if (!request.body) {
      return fail("Request body required.", 400);
    }

    const reader = request.body.getReader();
    const chunks: Uint8Array[] = [];
    let size = 0;

    try {
      while (true) {

        const { done, value } = await reader.read();

        if (done) break;

        size += value.byteLength;

        if (size > 4096) {
          await reader.cancel();
          return fail("Request too large.", 413);
        }

        chunks.push(value);
      }
    } finally {
      reader.releaseLock();
    }

    input = requestSchema.parse(
      JSON.parse(Buffer.concat(chunks).toString("utf8"))
    );

  } catch {
    return fail("Invalid historical request.", 422);
  }

  const base =
    `${local.backendUrl}/api/snapshots/daily/${input.business_date}`;

  const headers = {
    "X-API-Key": token,
    "Content-Type": "application/json",
    Accept: "application/json",
  };

  try {

    let response: Response;

    if (input.action === "candidates") {

      response = await fetch(`${base}/candidates`, {
        headers,
        cache: "no-store",
        redirect: "error",
        signal: AbortSignal.timeout(30000),
      });

    } else if (input.action === "verify") {

      response = await fetch(
        `${base}/${input.run_id}/verify`,
        {
          headers,
          cache: "no-store",
          redirect: "error",
          signal: AbortSignal.timeout(120000),
        },
      );

    } else {

      response = await fetch(`${base}/confirm`, {
        method: "POST",
        headers,
        body: JSON.stringify({
          run_id: input.run_id,
          source_confirmed: true,
        }),
        cache: "no-store",
        redirect: "error",
        signal: AbortSignal.timeout(120000),
      });

    }

    if (!response.ok) {
      return fail(
        `Historical request rejected (${response.status}).`,
        response.status,
      );
    }

    const data = await response.json();

    const result =
      input.action === "candidates"
        ? candidatesSchema.parse(data)
        : input.action === "verify"
          ? verificationSchema.parse(data)
          : confirmationSchema.parse(data);

    if (result.business_date !== input.business_date) {
      return fail("Historical date mismatch.", 502);
    }

    if (
      input.action !== "candidates" &&
      (!("run_id" in result) || result.run_id !== input.run_id)
    ) {
      return fail("Historical snapshot mismatch.", 502);
    }

    return NextResponse.json(result, {
      headers: { "Cache-Control": "no-store" },
    });

  } catch {

    return fail(
      input.action === "confirm"
        ? "Confirmation outcome unknown. Reload historical candidates before retrying."
        : "Historical service unavailable.",
      502,
    );
  }
}
