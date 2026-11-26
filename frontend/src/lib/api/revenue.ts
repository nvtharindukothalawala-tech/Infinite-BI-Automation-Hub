import "server-only";

import { apiGet, ApiError } from "@/lib/api/client";

import {
  dailyRevenueSchema,
  brandAnalyticsSchema,
  groupAnalyticsSchema,
  batchContextSchema,
} from "@/lib/schemas/revenue";

export function getLatestReportingBatch() {
  return apiGet(
    "/api/batches/latest",
    batchContextSchema,
  );
}

export async function getDailyRevenue(
  runId: number,
  reportDate: string,
) {
  const data = await apiGet(
    "/api/revenue/daily",
    dailyRevenueSchema,
    {
      run_id: runId,
      report_date: reportDate,
    },
  );

  if (
    data.run_id !== runId ||
    data.today_date !== reportDate
  ) {
    throw new ApiError(
      502,
      "Reporting context mismatch.",
    );
  }

  return data;
}

export function getBrandAnalytics(
  runId: number,
  reportDate: string,
) {
  return apiGet(
    "/api/revenue/brands",
    brandAnalyticsSchema,
    {
      run_id: runId,
      report_date: reportDate,
    },
  );
}

export function getGroupAnalytics(
  runId: number,
  reportDate: string,
) {
  return apiGet(
    "/api/revenue/groups",
    groupAnalyticsSchema,
    {
      run_id: runId,
      report_date: reportDate,
    },
  );
}

export async function getOverviewRevenue() {
  const batch = await getLatestReportingBatch();

  const revenue = await getDailyRevenue(
    batch.run_id,
    batch.report_date,
  );

  return {
    batch,
    revenue,
  };
}
