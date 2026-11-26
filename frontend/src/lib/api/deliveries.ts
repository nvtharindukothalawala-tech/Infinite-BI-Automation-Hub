import "server-only";

import { apiGet, ApiError } from "@/lib/api/client";

import {
  deliveryRecordSchema,
  deliveryHistorySchema,
} from "@/lib/schemas/deliveries";

import {
  getReportMetadata,
} from "@/lib/api/reports";

import type {
  DeliveryRecord,
} from "@/lib/schemas/deliveries";

export function getDeliveryHistory() {
  return apiGet(
    "/api/deliveries",
    deliveryHistorySchema,
  );
}

export function getLatestDelivery() {
  return apiGet(
    "/api/deliveries/latest",
    deliveryRecordSchema,
  );
}

export async function getDeliveryDetail(
  deliveryKey: string,
) {
  if (
    !deliveryKey ||
    deliveryKey.length > 150 ||
    !/^[A-Za-z0-9:_-]+$/.test(deliveryKey)
  ) {
    throw new ApiError(
      400,
      "Invalid delivery identifier.",
    );
  }

  const record = await apiGet(
    `/api/deliveries/${encodeURIComponent(deliveryKey)}`,
    deliveryRecordSchema,
  );

  if (record.delivery_key !== deliveryKey) {
    throw new ApiError(
      502,
      "Delivery identity mismatch.",
    );
  }

  return record;
}

export type ArchiveAssociation =
  | "MATCHED"
  | "DIFFERENT"
  | "UNAVAILABLE";

export async function verifyDeliveryArchive(
  record: DeliveryRecord,
): Promise<ArchiveAssociation> {
  try {
    const report = await getReportMetadata(
      record.report_date
    );

    const matched =
      report.run_id === record.run_id &&
      report.batch_id === record.batch_id &&
      report.sha256.toLowerCase() ===
        record.sha256.toLowerCase();

    return matched
      ? "MATCHED"
      : "DIFFERENT";

  } catch {
    return "UNAVAILABLE";
  }
}

export async function getDeliveryCenterData() {

  const history = await getDeliveryHistory();

  if (history.total === 0) {
    return {
      history,
      latest: null,
      association: "UNAVAILABLE" as ArchiveAssociation,
    };
  }

  const latest = await getLatestDelivery();

  const matchingRecord = history.deliveries.find(
    (record) =>
      record.delivery_key === latest.delivery_key
  );

  if (
    !matchingRecord ||
    matchingRecord.batch_id !== latest.batch_id ||
    matchingRecord.updated_at_utc !== latest.updated_at_utc ||
    matchingRecord.delivery_status !== latest.delivery_status ||
    matchingRecord.sha256 !== latest.sha256
  ) {
    throw new ApiError(
      409,
      "Delivery history changed. Refresh required.",
    );
  }

  const association = await verifyDeliveryArchive(
    latest
  );

  return {
    history,
    latest,
    association,
  };
}
