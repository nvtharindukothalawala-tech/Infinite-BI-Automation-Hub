import { getLocalRuntime } from "@/lib/config/local-runtime";
import "server-only";

import { NextRequest, NextResponse } from "next/server";
import { z } from "zod";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

const MAX_REQUEST_BYTES = 41 * 1024 * 1024;

const sessionSchema = z.object({
  session_id: z.string().regex(/^[a-f0-9]{32}$/),
  status: z.literal("UPLOADED"),
  processing_enabled: z.literal(false),
  distribution_enabled: z.literal(false),
});

const periodSchema = z.object({
  rows: z.number().int().nonnegative(),
  first_date: z.iso.date().nullable(),
  last_date: z.iso.date().nullable(),
  report_day_rows: z.number().int().nonnegative(),
});

const dailyHistorySchema = z.object({
  import_mode: z.enum(["ONE_DAY", "TWO_DAY"]),
  report_date: z.iso.date(),
  comparison_date: z.iso.date(),
  sales_dates: z.array(z.iso.date()),
  returns_dates: z.array(z.iso.date()),
  historical_snapshot_required: z.boolean(),
  historical_validation_passed: z.literal(true),
  source_completeness_verified: z.literal(false),
  historical_snapshot: z.object({
    run_id: z.number().int().positive(),
    business_date: z.iso.date(),
    sales_rows: z.number().int().positive(),
    returns_rows: z.number().int().nonnegative(),
    revenue_cents: z.number().int(),
    archive_integrity_verified: z.literal(true),
    transaction_replay_verified: z.literal(true),
    source_completeness_verified: z.literal(false),
  }).nullable(),
  historical_returns_check: z.object({
    checked: z.boolean(),
    returns_rows: z.number().int().nonnegative().optional(),
    returns_cents: z.number().int().optional(),
    source_completeness_verified: z.literal(false),
  }).nullable(),
});

const validationSchema = z.object({
  session_id: z.string().regex(/^[a-f0-9]{32}$/),
  validation_id: z.string().regex(/^[a-f0-9]{32}$/),
  validated_at_utc: z.string().min(1),
  processing_enabled: z.literal(false),
  validation: z.object({
    report_date: z.iso.date(),
    status: z.enum(["VALIDATED", "REVIEW_REQUIRED"]),
    sales: periodSchema,
    returns: periodSchema,
    summary_rows_removed: z.number().int().nonnegative(),
    excluded_sales_columns: z.array(z.string()),
    mapping_issues: z.array(z.object({
      dataset: z.string(),
      location: z.string(),
      transaction_count: z.number().int().positive(),
      status: z.enum(["BLOCKED", "UNMAPPED"]),
    })),
    daily_history: dailyHistorySchema.nullable().optional(),
    financial_reconciliation: z.boolean(),
    mapping_approval: z.string(),
    warnings: z.array(z.string()),
    source_completeness_verified: z.literal(false),
    confirmation_required: z.literal(true),
    distribution_enabled: z.literal(false),
  }),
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

  if (process.env.INFINITE_IMPORT_DEV_ENABLED !== "true") {
    return fail("Development imports are disabled.", 403);
  }

  const allowedOrigin = getLocalRuntime().frontendOrigin;

  if (
    request.headers.get("origin") !== allowedOrigin ||
    request.headers.get("host") !== getLocalRuntime().frontendHost ||
    request.headers.get("x-import-request") !== "1" ||
    request.headers.get("sec-fetch-site") === "cross-site"
  ) {
    return fail("Import request rejected.", 403);
  }

  const token = process.env.INFINITE_IMPORT_DEV_TOKEN;

  if (!token || token.length < 32) {
    return fail("Development API configuration unavailable.", 503);
  }

  const reportDate = request.nextUrl.searchParams.get("report_date");

  if (!z.iso.date().safeParse(reportDate).success) {
    return fail("Invalid reporting date.", 422);
  }

  const contentType = request.headers.get("content-type") ?? "";

  if (!contentType.toLowerCase().startsWith("multipart/form-data;")) {
    return fail("Excel upload form required.", 415);
  }

  const declaredSize = Number(
    request.headers.get("content-length")
  );

  if (declaredSize > MAX_REQUEST_BYTES) {
    return fail("Upload exceeds the request size limit.", 413);
  }

  if (!request.body) {
    return fail("Upload is empty.", 400);
  }

  try {
    const reader = request.body.getReader();
    const chunks: Uint8Array[] = [];
    let size = 0;

    try {
      while (true) {
        const { done, value } = await reader.read();

        if (done) break;

        size += value.byteLength;

        if (size > MAX_REQUEST_BYTES) {
          await reader.cancel();
          return fail("Upload exceeds the request size limit.", 413);
        }

        chunks.push(value);
      }
    } finally {
      reader.releaseLock();
    }

    const buffer = new ArrayBuffer(size);
    const bytes = new Uint8Array(buffer);

    let offset = 0;

    for (const chunk of chunks) {
      bytes.set(chunk, offset);
      offset += chunk.byteLength;
    }

    const baseUrl = getLocalRuntime().backendUrl;

    const uploadResponse = await fetch(
      `${baseUrl}/api/imports/upload`,
      {
        method: "POST",
        headers: {
          "X-API-Key": token,
          "Content-Type": contentType,
          Accept: "application/json",
        },
        body: buffer,
        cache: "no-store",
        redirect: "error",
        signal: AbortSignal.timeout(60000),
      }
    );

    if (!uploadResponse.ok) {
      return fail(
        `Upload rejected by backend (${uploadResponse.status}).`,
        uploadResponse.status,
      );
    }

    const session = sessionSchema.parse(
      await uploadResponse.json()
    );

    const validationResponse = await fetch(
      `${baseUrl}/api/imports/${session.session_id}/validate`,
      {
        method: "POST",
        headers: {
          "X-API-Key": token,
          "Content-Type": "application/json",
          Accept: "application/json",
        },
        body: JSON.stringify({
          report_date: reportDate,
        }),
        cache: "no-store",
        redirect: "error",
        signal: AbortSignal.timeout(120000),
      }
    );

    if (!validationResponse.ok) {
      return fail(
        `Source validation failed (${validationResponse.status}).`,
        validationResponse.status,
      );
    }

    const result = validationSchema.parse(
      await validationResponse.json()
    );

    if (
      result.session_id !== session.session_id ||
      result.validation.report_date !== reportDate
    ) {
      return fail("Import identity mismatch.", 502);
    }

    return NextResponse.json(result, {
      headers: {
        "Cache-Control": "no-store",
      },
    });

  } catch {
    return fail(
      "Import service unavailable or response validation failed.",
      502,
    );
  }
}
