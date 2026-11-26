import "server-only";

import { apiGet } from "@/lib/api/client";

import {
  healthSchema,
  snapshotSchema,
  snapshotListSchema,
} from "@/lib/schemas/system";

export function getHealth() {
  return apiGet(
    "/api/health",
    healthSchema,
  );
}

export function getSnapshots() {
  return apiGet(
    "/api/snapshots",
    snapshotListSchema,
  );
}

export function getLatestSnapshot() {
  return apiGet(
    "/api/snapshots/latest",
    snapshotSchema,
  );
}

export function getSnapshot(runId: number) {
  return apiGet(
    `/api/snapshots/${runId}`,
    snapshotSchema,
  );
}
