import { getLocalRuntime } from "@/lib/config/local-runtime";
import "server-only";

import {
  COOKIE_NAME,
  verifyOperatorSession,
} from "@/lib/security/operator-session";
import { NextRequest, NextResponse } from "next/server";
import { z } from "zod";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const identity = z.string().regex(/^[a-f0-9]{32}$/);

const requestSchema = z.object({
  session_id: identity,
  validation_id: identity,
  report_date: z.iso.date(),
  confirmed: z.literal(true),
}).strict();

const confirmationSchema = z.object({
  session_id: identity,
  confirmation: z.object({
    session_id: identity,
    validation_id: identity,
    report_date: z.iso.date(),
    status: z.literal("CONFIRMED"),
    distribution_enabled: z.literal(false),
  }),
});

const executionSchema = z.object({
  session_id: identity,
  distribution_enabled: z.literal(false),
  execution: z.object({
    session_id: identity,
    validation_id: identity,
    report_date: z.iso.date(),
    status: z.literal("COMPLETED"),
    run_id: z.number().int().positive(),
    batch_id: z.string().min(1),
    database_status: z.enum([
      "LOADED",
      "ALREADY_LOADED",
    ]),
    sales_rows: z.number().int().nonnegative(),
    returns_rows: z.number().int().nonnegative(),
    report_count: z.literal(3),
    report_status: z.enum([
      "DEVELOPMENT ONLY",
      "APPROVED FOR INTERNAL DISTRIBUTION",
    ]),
    financial_review_only: z.boolean().optional(),
    financial_distribution_approved: z.boolean().optional(),
    distribution_enabled: z.boolean(),
  }),
});

function fail(message: string, status: number) {
  return NextResponse.json(
    { error: message },
    {
      status,
      headers: {
        "Cache-Control": "no-store",
      },
    },
  );
}

export async function POST(request: NextRequest) {

  if (
    process.env.INFINITE_IMPORT_DEV_ENABLED !== "true" ||
    process.env.INFINITE_IMPORT_UI_EXECUTION_ENABLED !== "true"
  ) {
    return fail("Dashboard execution is disabled.", 403);
  }

  if (
    request.headers.get("origin") !== getLocalRuntime().frontendOrigin ||
    request.headers.get("host") !== getLocalRuntime().frontendHost ||
    request.headers.get("x-import-request") !== "1" ||
    request.headers.get("sec-fetch-site") !== "same-origin"
  ) {
    return fail("Request rejected.", 403);
  }

  const token = process.env.INFINITE_IMPORT_DEV_TOKEN;

  if (
    !token || token.length < 32
  ) {
    return fail("Execution authorization unavailable.", 503);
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

    const text = Buffer.concat(chunks).toString("utf8");

    input = requestSchema.parse(JSON.parse(text));

  } catch {
    return fail("Invalid execution request.", 422);
  }

  const localRuntime = getLocalRuntime();

  const trustedLocalWorkstation =
    process.env.INFINITE_LOCAL_REPORTING_ENABLED === "true" &&
    process.env.INFINITE_TRUSTED_WORKSTATION_MODE === "true" &&
    localRuntime.frontendOrigin === "http://127.0.0.1:3000" &&
    localRuntime.frontendHost === "127.0.0.1:3000" &&
    request.headers.get("origin") === localRuntime.frontendOrigin &&
    request.headers.get("host") === localRuntime.frontendHost &&
    request.headers.get("sec-fetch-site") === "same-origin" &&
    request.headers.get("x-import-request") === "1";

  if (
    !trustedLocalWorkstation &&
    !verifyOperatorSession(
      request.cookies.get(COOKIE_NAME)?.value,
    )
  ) {
    return fail("Operator session expired or unauthorized.", 401);
  }

  const today = new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Colombo",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).formatToParts(new Date());

  const part = (kind: string) =>
    today.find(item => item.type === kind)?.value;

  const currentDate =
    `${part("year")}-${part("month")}-${part("day")}`;

  if (input.report_date > currentDate) {
    return fail("Future reporting dates are not allowed.", 422);
  }

  const baseUrl =
    `${getLocalRuntime().backendUrl}/api/imports/${input.session_id}`;

  const headers = {
    "X-API-Key": token,
    "Content-Type": "application/json",
    Accept: "application/json",
  };

  let executionRequested = false;

  try {

    const confirmationResponse = await fetch(
      `${baseUrl}/confirm`,
      {
        method: "POST",
        headers,
        body: JSON.stringify({
          validation_id: input.validation_id,
          report_date: input.report_date,
          confirmed: true,
        }),
        cache: "no-store",
        redirect: "error",
        signal: AbortSignal.timeout(30000),
      },
    );

    if (!confirmationResponse.ok) {
      return fail(
        `Confirmation rejected (${confirmationResponse.status}).`,
        confirmationResponse.status,
      );
    }

    const confirmed = confirmationSchema.parse(
      await confirmationResponse.json(),
    );

    if (
      confirmed.session_id !== input.session_id ||
      confirmed.confirmation.session_id !== input.session_id ||
      confirmed.confirmation.validation_id !== input.validation_id ||
      confirmed.confirmation.report_date !== input.report_date
    ) {
      return fail("Confirmation identity mismatch.", 502);
    }

    executionRequested = true;

    const executionResponse = await fetch(
      `${baseUrl}/process`,
      {
        method: "POST",
        headers,
        body: JSON.stringify({
          validation_id: input.validation_id,
          report_date: input.report_date,
        }),
        cache: "no-store",
        redirect: "error",
        signal: AbortSignal.timeout(300000),
      },
    );

    if (!executionResponse.ok) {
      return fail(
        `Execution returned ${executionResponse.status}. Review batch history before retrying.`,
        executionResponse.status,
      );
    }

    const result = executionSchema.parse(
      await executionResponse.json(),
    );

    const approvedReport =
      result.execution.financial_distribution_approved === true;

    if (
      approvedReport !== result.execution.distribution_enabled ||
      (approvedReport && (
        result.execution.financial_review_only !== false ||
        result.execution.report_status !== "APPROVED FOR INTERNAL DISTRIBUTION"
      )) ||
      (!approvedReport && (
        result.execution.financial_review_only === false ||
        result.execution.report_status !== "DEVELOPMENT ONLY"
      ))
    ) {
      return fail("Invalid financial distribution status.", 502);
    }


    if (
      result.session_id !== input.session_id ||
      result.execution.session_id !== input.session_id ||
      result.execution.validation_id !== input.validation_id ||
      result.execution.report_date !== input.report_date
    ) {
      return fail(
        "Execution identity mismatch. Review batch history.",
        502,
      );
    }

    return NextResponse.json(result, {
      headers: {
        "Cache-Control": "no-store",
      },
    });

  } catch {

    return fail(
      executionRequested
        ? "Execution outcome unknown. Check batch history before retrying."
        : "Confirmation service unavailable.",
      502,
    );
  }
}
