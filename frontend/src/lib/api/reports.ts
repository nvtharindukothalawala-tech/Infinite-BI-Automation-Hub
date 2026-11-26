import "server-only";

import { apiGet, ApiError } from "@/lib/api/client";

import {
  reportMetadataSchema,
  batchHistorySchema,
} from "@/lib/schemas/reports";

export async function getReportMetadata(
  reportDate: string,
) {
  const report = await apiGet(
    "/api/reports/latest",
    reportMetadataSchema,
    { report_date: reportDate },
  );

  if (report.report_date !== reportDate) {
    throw new ApiError(
      502,
      "Report date mismatch.",
    );
  }

  const expectedFilename =
    `daily_update_${reportDate}_run_${report.run_id}.png`;

  if (report.filename !== expectedFilename) {
    throw new ApiError(
      502,
      "Invalid report filename.",
    );
  }

  return report;
}

export function getBatchHistory() {
  return apiGet(
    "/api/batches/history",
    batchHistorySchema,
  );
}

export async function getArchivedReportDates() {
  const history = await getBatchHistory();

  if (history.unreadable_manifest_count > 0) {
    throw new ApiError(
      409,
      "Archive history requires review.",
    );
  }

  const dates = [
    ...new Set(
      history.batches.map(
        (batch) => batch.report_date
      )
    ),
  ].sort((a, b) => b.localeCompare(a));

  return {
    dates,
    batchCount: history.total,
  };
}
