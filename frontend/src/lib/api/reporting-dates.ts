import "server-only";

import { apiGet, ApiError } from "@/lib/api/client";

import {
  reportingDateListSchema,
} from "@/lib/schemas/reporting-dates";

export async function getReportingDates(runId: number) {

  if (!Number.isSafeInteger(runId) || runId < 1) {
    throw new ApiError(400, "Invalid snapshot ID.");
  }

  const result = await apiGet(
    `/api/snapshots/${runId}/dates`,
    reportingDateListSchema,
  );

  if (result.run_id !== runId) {
    throw new ApiError(
      502,
      "Reporting snapshot mismatch.",
    );
  }

  return result;
}
