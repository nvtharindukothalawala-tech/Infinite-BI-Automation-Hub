import { z } from "zod";

export const healthSchema = z.object({
  timezone: z.string(),
  timestamp: z.string(),

  status: z.string(),
  service: z.string(),
  version: z.string(),
  environment: z.string(),
  distribution_enabled: z.boolean(),
  batch_execution_enabled: z.boolean(),
});

export const snapshotSchema = z.object({
  run_id: z.number().int().positive(),
  loaded_at_utc: z.string(),
  loaded_at_local: z.string(),
  sales_row_count: z.number().int().nonnegative(),
  returns_row_count: z.number().int().nonnegative(),
});

export const snapshotListSchema = z.object({
  total: z.number().int().nonnegative(),
  latest_run_id: z.number().int().positive().nullable(),
  snapshots: z.array(snapshotSchema),
});

export type HealthResponse = z.infer<typeof healthSchema>;

export type Snapshot = z.infer<typeof snapshotSchema>;

export type SnapshotList = z.infer<
  typeof snapshotListSchema
>;
