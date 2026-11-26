import { z } from "zod";

export const reportingDateSchema = z.object({
  report_date: z.iso.date(),
  sales_rows: z.number().int().nonnegative(),
  returns_rows: z.number().int().nonnegative(),
  has_sales_records: z.boolean(),
  has_return_records: z.boolean(),
  previous_day_has_records: z.boolean(),
  source_completeness_verified: z.boolean(),
}).refine(
  (data) =>
    data.has_sales_records === (data.sales_rows > 0) &&
    data.has_return_records === (data.returns_rows > 0),
  "Record availability mismatch",
);

export const reportingDateListSchema = z.object({
  run_id: z.number().int().positive(),
  total: z.number().int().nonnegative(),
  first_date: z.iso.date().nullable(),
  latest_date: z.iso.date().nullable(),
  dates: z.array(reportingDateSchema),
  source_completeness_verified: z.boolean(),
}).refine(
  (data) => data.total === data.dates.length,
  "Reporting date count mismatch",
).refine(
  (data) => {
    const dates = data.dates.map(
      (item) => item.report_date
    );

    return (
      new Set(dates).size === dates.length &&
      dates.every(
        (value, index) =>
          index === 0 || dates[index - 1] > value
      ) &&
      data.latest_date === (dates[0] ?? null) &&
      data.first_date === (
        dates[dates.length - 1] ?? null
      )
    );
  },
  "Invalid reporting date range",
);

export type ReportingDate = z.infer<
  typeof reportingDateSchema
>;

export type ReportingDateList = z.infer<
  typeof reportingDateListSchema
>;
