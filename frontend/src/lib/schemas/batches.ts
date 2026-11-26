import { z } from "zod";

const count = z.number().int().nonnegative();

export const readinessStatusSchema = z.enum([
  "EMPTY",
  "LOCKED",
  "WAITING_UNSTABLE",
  "REVIEW_REQUIRED",
  "WAITING_FOR_PAIR",
  "WAITING_FILE_AGE",
  "WAITING_CONFIRMATION",
  "INVALID_CONFIRMATION",
  "DIRECTORY_UNAVAILABLE",
  "READY",
]);

export const batchReadinessSchema = z.object({
  report_date: z.iso.date(),
  checked_at: z.string(),
  readiness_status: readinessStatusSchema,
  ready: z.boolean(),
  incoming_file_count: count,
  confirmation_present: z.boolean(),
  processing_lock_present: z.boolean(),
  message: z.string(),
  batch_execution_enabled: z.literal(false),
  distribution_enabled: z.literal(false),
}).refine(
  (data) =>
    data.ready === (
      data.readiness_status === "READY"
    ),
  "Pipeline readiness mismatch",
);

export const batchRecordSchema = z.object({
  batch_id: z.string().min(1),
  report_date: z.iso.date(),
  run_id: z.number().int().positive().nullable(),
  status: z.string().min(1),
  report_status: z.string().nullable(),
  started_at_utc: z.string(),
  completed_at_utc: z.string().nullable(),
  database_status: z.string().nullable(),
  source_completeness_verified: z.boolean(),
  sales_rows: count.nullable(),
  returns_rows: count.nullable(),
  report_count: count,
  incoming_cleanup: z.string().nullable(),
  distribution_enabled: z.literal(false),
});

export const batchHistoryDetailSchema = z.object({
  total: count,
  status_counts: z.record(z.string(), count),
  unreadable_manifest_count: count,
  batches: z.array(batchRecordSchema),
  batch_execution_enabled: z.literal(false),
}).refine(
  (data) => {
    if (data.total !== data.batches.length) {
      return false;
    }

    const ids = data.batches.map(
      (batch) => batch.batch_id
    );

    if (new Set(ids).size !== ids.length) {
      return false;
    }

    const statuses = new Set([
      ...Object.keys(data.status_counts),
      ...data.batches.map((batch) => batch.status),
    ]);

    return [...statuses].every(
      (status) =>
        (data.status_counts[status] ?? 0) ===
        data.batches.filter(
          (batch) => batch.status === status
        ).length
    );
  },
  "Batch history reconciliation failed",
);

export type BatchReadiness = z.infer<
  typeof batchReadinessSchema
>;

export type BatchRecord = z.infer<
  typeof batchRecordSchema
>;

export type BatchHistoryDetail = z.infer<
  typeof batchHistoryDetailSchema
>;
