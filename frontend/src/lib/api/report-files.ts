import { getLocalRuntime } from "@/lib/config/local-runtime";
import "server-only";

import { createHash } from "node:crypto";

import { ApiError } from "@/lib/api/client";

import {
  getReportMetadata,
} from "@/lib/api/reports";

export type ReportFileKind =
  | "image"
  | "png"
  | "formula"
  | "values";

const MAX_FILE_BYTES = 20 * 1024 * 1024;

const XLSX_TYPE =
  "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet";

export async function getReportFile(
  reportDate: string,
  batchId: string,
  kind: ReportFileKind,
) {
  const baseUrl = process.env.INFINITE_API_BASE_URL;

  const token = process.env.INFINITE_REPORT_API_TOKEN;

  if (
    baseUrl !== getLocalRuntime().backendUrl ||
    !token ||
    token.length < 32
  ) {
    throw new ApiError(
      503,
      "Report service configuration unavailable.",
    );
  }

  const metadata = await getReportMetadata(
    reportDate
  );

  if (metadata.batch_id !== batchId) {
    throw new ApiError(
      409,
      "Report batch changed. Refresh the report page.",
    );
  }

  const isImage =
    kind === "image" || kind === "png";

  const endpoint = isImage
    ? "/api/reports/image"
    : "/api/reports/download";

  const url = new URL(endpoint, baseUrl);

  url.searchParams.set(
    "report_date",
    reportDate,
  );

  url.searchParams.set(
    "batch_id",
    batchId,
  );

  if (!isImage) {
    url.searchParams.set("variant", kind);
  }

  let response: Response;

  try {
    response = await fetch(url, {
      method: "GET",
      headers: {
        "X-API-Key": token,
        Accept: isImage
          ? "image/png"
          : XLSX_TYPE,
      },
      cache: "no-store",
      redirect: "error",
      signal: AbortSignal.timeout(30000),
    });
  } catch {
    throw new ApiError(
      503,
      "Report service unavailable.",
    );
  }

  if (!response.ok) {
    throw new ApiError(
      response.status,
      "Report file unavailable.",
    );
  }

  const contentType = response.headers
    .get("Content-Type")
    ?.split(";")[0]
    .trim()
    .toLowerCase();

  const expectedType = isImage
    ? "image/png"
    : XLSX_TYPE;

  if (contentType !== expectedType) {
    throw new ApiError(
      502,
      "Unexpected report content type.",
    );
  }

  if (
    response.headers.get(
      "X-Distribution-Enabled"
    ) !== "false"
  ) {
    throw new ApiError(
      403,
      "Report safety validation failed.",
    );
  }

  const expectedHash = response.headers.get(
    "X-Report-SHA256"
  );

  if (
    !expectedHash ||
    !/^[a-f0-9]{64}$/i.test(expectedHash)
  ) {
    throw new ApiError(
      502,
      "Report integrity metadata unavailable.",
    );
  }

  const declaredSize = Number(
    response.headers.get("Content-Length")
  );

  if (
    Number.isFinite(declaredSize) &&
    declaredSize > MAX_FILE_BYTES
  ) {
    await response.body?.cancel();

    throw new ApiError(
      413,
      "Report exceeds permitted file size.",
    );
  }

  if (!response.body) {
    throw new ApiError(
      502,
      "Empty report response.",
    );
  }

  const reader = response.body.getReader();

  const chunks: Uint8Array[] = [];

  let receivedBytes = 0;

  try {
    while (true) {

      const { done, value } =
        await reader.read();

      if (done) break;

      receivedBytes += value.byteLength;

      if (receivedBytes > MAX_FILE_BYTES) {
        await reader.cancel();

        throw new ApiError(
          413,
          "Report exceeds permitted file size.",
        );
      }

      chunks.push(value);
    }
  } finally {
    reader.releaseLock();
  }

  if (receivedBytes === 0) {
    throw new ApiError(
      502,
      "Empty report file.",
    );
  }

  const buffer = new ArrayBuffer(receivedBytes);

  const bytes = new Uint8Array(buffer);

  let offset = 0;

  for (const chunk of chunks) {
    bytes.set(chunk, offset);
    offset += chunk.byteLength;
  }

  const actualHash = createHash("sha256")
    .update(bytes)
    .digest("hex");

  if (
    actualHash !== expectedHash.toLowerCase()
  ) {
    throw new ApiError(
      502,
      "Report checksum mismatch.",
    );
  }

  if (
    isImage &&
    (
      actualHash !== metadata.sha256.toLowerCase() ||
      receivedBytes !== metadata.size_bytes
    )
  ) {
    throw new ApiError(
      502,
      "Report image metadata mismatch.",
    );
  }

  const stem =
    `daily_update_${reportDate}_run_${metadata.run_id}`;

  const filename = isImage
    ? `${stem}.png`
    : kind === "values"
      ? `${stem}_values.xlsx`
      : `${stem}.xlsx`;

  return {
    buffer,
    filename,
    contentType: expectedType,
    sha256: actualHash,
    size: receivedBytes,
  };
}
