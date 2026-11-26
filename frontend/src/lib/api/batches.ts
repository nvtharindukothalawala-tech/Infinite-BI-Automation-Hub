import "server-only";

import {
  apiGet,
  ApiError,
} from "@/lib/api/client";

import {
  batchReadinessSchema,
  batchRecordSchema,
  batchHistoryDetailSchema,
} from "@/lib/schemas/batches";

import type {
  BatchRecord,
} from "@/lib/schemas/batches";

import { getSnapshot } from "@/lib/api/system";

import {
  getReportMetadata,
} from "@/lib/api/reports";

export function getBatchReadiness() {
  return apiGet(
    "/api/batches/status",
    batchReadinessSchema,
  );
}

export function getBatchHistoryDetail() {
  return apiGet(
    "/api/batches/history",
    batchHistoryDetailSchema,
  );
}

export function getLatestBatch() {
  return apiGet(
    "/api/batches/latest",
    batchRecordSchema,
  );
}

export type AssociationStatus =
  | "MATCHED"
  | "DIFFERENT"
  | "UNAVAILABLE";

export async function verifyBatchSnapshot(
  batch: BatchRecord,
): Promise<AssociationStatus> {

  if (batch.run_id === null) {
    return "UNAVAILABLE";
  }

  try {
    const snapshot = await getSnapshot(
      batch.run_id
    );

    if (snapshot.run_id !== batch.run_id) {
      return "DIFFERENT";
    }

    if (
      batch.sales_rows === null ||
      batch.returns_rows === null
    ) {
      return "UNAVAILABLE";
    }

    return (
      snapshot.sales_row_count === batch.sales_rows &&
      snapshot.returns_row_count === batch.returns_rows
    )
      ? "MATCHED"
      : "DIFFERENT";

  } catch {
    return "UNAVAILABLE";
  }
}

export async function verifyBatchReport(
  batch: BatchRecord,
): Promise<AssociationStatus> {

  if (
    batch.status !== "COMPLETED" ||
    batch.run_id === null
  ) {
    return "UNAVAILABLE";
  }

  try {
    const report = await getReportMetadata(
      batch.report_date
    );

    return (
      report.batch_id === batch.batch_id &&
      report.run_id === batch.run_id &&
      report.integrity_verified === true
    )
      ? "MATCHED"
      : "DIFFERENT";

  } catch {
    return "UNAVAILABLE";
  }
}

export async function getBatchManagementData() {

  const [readinessResult, historyResult, latestResult] =
    await Promise.allSettled([
      getBatchReadiness(),
      getBatchHistoryDetail(),
      getLatestBatch(),
    ]);

  const readiness =
    readinessResult.status === "fulfilled"
      ? readinessResult.value
      : null;

  const history =
    historyResult.status === "fulfilled"
      ? historyResult.value
      : null;

  let latest =
    latestResult.status === "fulfilled"
      ? latestResult.value
      : null;

  let latestIssue: string | null = null;

  if (latestResult.status === "rejected") {

    const error = latestResult.reason;

    if (
      error instanceof ApiError &&
      error.status === 404
    ) {
      latestIssue = "No latest batch is available.";

    } else if (
      error instanceof ApiError &&
      error.status === 409
    ) {
      latestIssue =
        "Latest batch archive requires manual review.";

    } else {
      latestIssue =
        "Latest batch could not be retrieved or validated.";
    }
  }

  if (
    history &&
    history.unreadable_manifest_count > 0
  ) {
    latest = null;

    latestIssue =
      "Unreadable archive manifests require review.";
  }

  if (latest && history) {

    const recorded = history.batches.find(
      (batch) => batch.batch_id === latest?.batch_id
    );

    if (
      !recorded ||
      recorded.run_id !== latest.run_id ||
      recorded.report_date !== latest.report_date ||
      recorded.status !== latest.status ||
      recorded.completed_at_utc !== latest.completed_at_utc ||
      recorded.database_status !== latest.database_status ||
      recorded.report_count !== latest.report_count ||
      recorded.sales_rows !== latest.sales_rows ||
      recorded.returns_rows !== latest.returns_rows
    ) {
      latest = null;

      latestIssue =
        "Batch history changed or does not reconcile. Refresh required.";
    }
  }

  if (latest && !history) {
    latest = null;

    latestIssue =
      "Latest batch cannot be reconciled with archive history.";
  }

  const [snapshotAssociation, reportAssociation] =
    latest
      ? await Promise.all([
          verifyBatchSnapshot(latest),
          verifyBatchReport(latest),
        ])
      : [
          "UNAVAILABLE" as AssociationStatus,
          "UNAVAILABLE" as AssociationStatus,
        ];

  return {
    readiness,
    history,
    latest,
    latestIssue,
    snapshotAssociation,
    reportAssociation,
  };
}
