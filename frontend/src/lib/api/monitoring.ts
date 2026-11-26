import "server-only";

import { apiGet } from "@/lib/api/client";

import {
  infrastructureSchema,
} from "@/lib/schemas/infrastructure";

import {
  getHealth,
  getSnapshots,
  getLatestSnapshot,
} from "@/lib/api/system";

import {
  getBatchReadiness,
  getBatchHistoryDetail,
} from "@/lib/api/batches";

import {
  getDeliveryHistory,
} from "@/lib/api/deliveries";

export function getInfrastructureStatus() {
  return apiGet(
    "/api/system/status",
    infrastructureSchema,
  );
}

function available<T>(
  result: PromiseSettledResult<T>,
): T | null {
  return result.status === "fulfilled"
    ? result.value
    : null;
}

export async function getSystemMonitoringData() {

  const [
    healthResult,
    infrastructureResult,
    snapshotsResult,
    latestResult,
    readinessResult,
    batchesResult,
    deliveriesResult,
  ] = await Promise.allSettled([
    getHealth(),
    getInfrastructureStatus(),
    getSnapshots(),
    getLatestSnapshot(),
    getBatchReadiness(),
    getBatchHistoryDetail(),
    getDeliveryHistory(),
  ]);

  const health = available(healthResult);

  const infrastructure =
    available(infrastructureResult);

  let snapshots = available(snapshotsResult);

  let latest = available(latestResult);

  const readiness = available(readinessResult);

  const batches = available(batchesResult);

  const deliveries = available(deliveriesResult);

  let snapshotIssue: string | null = null;

  if (snapshots) {

    const records = snapshots.snapshots;

    const ids = records.map(
      (record) => record.run_id
    );

    const validHistory =
      snapshots.total === records.length &&
      new Set(ids).size === ids.length &&
      (
        records.length === 0
          ? snapshots.latest_run_id === null
          : ids.includes(
              snapshots.latest_run_id ?? -1
            )
      );

    if (!validHistory) {

      snapshots = null;

      latest = null;

      snapshotIssue =
        "Snapshot history could not be reconciled.";

    } else if (records.length === 0) {

      if (latest !== null) {

        latest = null;

        snapshotIssue =
          "Snapshot endpoints returned inconsistent results.";

      } else {

        snapshotIssue =
          "No database snapshots have been recorded.";
      }

    } else if (latest) {

      const matching = records.find(
        (record) =>
          record.run_id === latest?.run_id
      );

      if (
        !matching ||
        latest.run_id !== snapshots.latest_run_id ||
        matching.loaded_at_utc !== latest.loaded_at_utc ||
        matching.loaded_at_local !== latest.loaded_at_local ||
        matching.sales_row_count !== latest.sales_row_count ||
        matching.returns_row_count !== latest.returns_row_count
      ) {

        latest = null;

        snapshotIssue =
          "Latest snapshot does not reconcile with history. Refresh required.";
      }

    } else {

      snapshotIssue =
        "Latest snapshot is unavailable.";
    }

  } else {

    latest = null;

    snapshotIssue =
      "Snapshot history is unavailable.";
  }

  const safetyVerified = Boolean(
    health &&
    infrastructure &&
    readiness &&
    batches &&
    deliveries &&
    health.distribution_enabled === false &&
    health.batch_execution_enabled === false &&
    infrastructure.safety.distribution_enabled === false &&
    infrastructure.safety.batch_execution_enabled === false &&
    infrastructure.safety.automatic_whatsapp_sending === false &&
    readiness.batch_execution_enabled === false &&
    readiness.distribution_enabled === false &&
    batches.batch_execution_enabled === false &&
    deliveries.delivery_actions_enabled === false &&
    deliveries.automatic_whatsapp_sending === false
  );

  const availableSections = [
    health,
    infrastructure,
    snapshots,
    readiness,
    batches,
    deliveries,
  ].filter(
    (item) => item !== null
  ).length;

  return {
    health,
    infrastructure,
    snapshots,
    latest,
    snapshotIssue,
    readiness,
    batches,
    deliveries,
    safetyVerified,
    availableSections,
  };
}
