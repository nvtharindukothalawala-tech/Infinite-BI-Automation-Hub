import { z } from "zod";

const cents = z.number().int().safe();

export const revenueMetricsSchema = z.object({
  sales_rows: z.number().int().nonnegative(),
  returns_rows: z.number().int().nonnegative(),
  gross_sales_cents: cents,
  returns_cents: cents,
  sales_cost_cents: cents,
  returns_cost_cents: cents,
  sold_qty: z.number(),
  return_qty: z.number(),
  net_revenue_cents: cents,
}).refine(
  (data) =>
    data.net_revenue_cents ===
    data.gross_sales_cents - data.returns_cents,
  "Revenue reconciliation failed",
);

export const comparisonSchema = z.object({
  today_cents: cents,
  yesterday_cents: cents,
  delta_cents: cents,
}).refine(
  (data) =>
    data.delta_cents ===
    data.today_cents - data.yesterday_cents,
  "Revenue comparison reconciliation failed",
);

export const revenueMetadataSchema = z.object({
  timezone: z.string(),
  generated_utc: z.string(),
  generated_local: z.string(),
  latest_sale: z.string().nullable(),
  latest_sale_local: z.string().nullable(),
  latest_return_date: z.string().nullable(),
  snapshot_loaded_local: z.string(),
  export_captured_at: z.string().nullable(),
  source_completeness_verified: z.boolean(),
});

const entityMetricsSchema = z.object({
  sector: z.string(),
  segment: z.string(),
  metrics: revenueMetricsSchema,
});

const dailyPeriodSchema = z.object({
  date: z.iso.date(),
  entities: z.record(
    z.string(),
    entityMetricsSchema,
  ),
  groups: z.record(
    z.string(),
    revenueMetricsSchema,
  ),
  total: revenueMetricsSchema,
  reconciled: z.boolean(),
});

const revenueBaseSchema = z.object({
  run_id: z.number().int().positive(),
  today_date: z.iso.date(),
  yesterday_date: z.iso.date(),
  metadata: revenueMetadataSchema,
  comparison_mode: z.literal(
    "AVAILABLE_TODAY_VS_FULL_RECORDED_YESTERDAY"
  ),
  source_completeness_verified: z.boolean(),
  approval_status: z.string(),
  report_status: z.string(),
  reconciled: z.literal(true),
  total: comparisonSchema,
});

export const dailyRevenueSchema =
  revenueBaseSchema.extend({
    today: dailyPeriodSchema,
    yesterday: dailyPeriodSchema,
    entities: z.record(
      z.string(),
      comparisonSchema,
    ),
    groups: z.record(
      z.string(),
      comparisonSchema,
    ),
  }).refine(
    (data) =>
      data.today.reconciled &&
      data.yesterday.reconciled &&
      data.today.date === data.today_date &&
      data.yesterday.date === data.yesterday_date &&
      data.today.total.net_revenue_cents ===
        data.total.today_cents &&
      data.yesterday.total.net_revenue_cents ===
        data.total.yesterday_cents,
    "Daily revenue reconciliation failed",
  );

const analyticsBaseSchema =
  revenueBaseSchema.extend({
    currency: z.literal("LKR"),
    monetary_unit: z.literal("cents"),
  });

export const brandAnalyticsSchema =
  analyticsBaseSchema.extend({
    entity_count: z.number().int().nonnegative(),
    entities: z.array(z.object({
      entity_name: z.string(),
      sector: z.string(),
      segment: z.string(),
      today: revenueMetricsSchema,
      yesterday: revenueMetricsSchema,
      comparison: comparisonSchema,
    })),
  }).refine(
    (data) =>
      data.entity_count === data.entities.length &&
      data.entities.reduce(
        (sum, item) =>
          sum + item.comparison.today_cents,
        0,
      ) === data.total.today_cents &&
      data.entities.reduce(
        (sum, item) =>
          sum + item.comparison.yesterday_cents,
        0,
      ) === data.total.yesterday_cents,
    "Brand analytics reconciliation failed",
  );

export const groupAnalyticsSchema =
  analyticsBaseSchema.extend({
    group_count: z.number().int().nonnegative(),
    groups_overlap: z.literal(true),
    groups: z.array(z.object({
      group_name: z.string(),
      today: revenueMetricsSchema,
      yesterday: revenueMetricsSchema,
      comparison: comparisonSchema,
    })),
  }).refine(
    (data) =>
      data.group_count === data.groups.length,
    "Invalid group count",
  );

export const batchContextSchema = z.object({
  batch_id: z.string(),
  report_date: z.iso.date(),
  run_id: z.number().int().positive(),
  status: z.literal("COMPLETED"),
  report_status: z.string(),
  source_completeness_verified: z.boolean(),
});

export type DailyRevenue = z.infer<
  typeof dailyRevenueSchema
>;

export type BrandAnalytics = z.infer<
  typeof brandAnalyticsSchema
>;

export type GroupAnalytics = z.infer<
  typeof groupAnalyticsSchema
>;
