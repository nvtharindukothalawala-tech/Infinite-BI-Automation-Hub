import { z } from "zod";

export const reportMetadataSchema = z.object({
  batch_id: z.string().min(1).max(100),
  report_date: z.iso.date(),
  run_id: z.number().int().positive(),
  report_status: z.string(),
  completed_at_utc: z.string(),
  filename: z.string(),
  size_bytes: z.number().int().positive(),
  width: z.number().int().positive(),
  height: z.number().int().positive(),
  sha256: z.string().regex(/^[a-f0-9]{64}$/i),
  integrity_verified: z.literal(true),
  batch_confirmed: z.boolean(),
  source_completeness_verified: z.boolean(),
  export_captured_at: z.string().nullable(),
  distribution_enabled: z.literal(false),
  preview_url: z.string(),
  formula_download_url: z.string(),
  values_download_url: z.string(),
  file_access_requires_token: z.literal(true),
});

export const archivedBatchSchema = z.object({
  batch_id: z.string(),
  report_date: z.iso.date(),
  run_id: z.number().int().positive().nullable(),
  status: z.string(),
  report_status: z.string().nullable(),
  started_at_utc: z.string(),
  completed_at_utc: z.string().nullable(),
  report_count: z.number().int().nonnegative(),
  distribution_enabled: z.literal(false),
});

export const batchHistorySchema = z.object({
  total: z.number().int().nonnegative(),
  status_counts: z.record(
    z.string(),
    z.number().int().nonnegative(),
  ),
  unreadable_manifest_count:
    z.number().int().nonnegative(),
  batches: z.array(archivedBatchSchema),
  batch_execution_enabled: z.literal(false),
}).refine(
  (data) =>
    data.total === data.batches.length,
  "Invalid archive history count",
);

export type ReportMetadata = z.infer<
  typeof reportMetadataSchema
>;

export type ArchivedBatch = z.infer<
  typeof archivedBatchSchema
>;
