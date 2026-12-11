"use client";

import { useCallback, useEffect, useRef, useState } from "react";

type DeliveryRecord = {
  history_id: string;
  destination_label: string;
  status:
    | "SENT"
    | "DRY_RUN"
    | "IN_PROGRESS"
    | "REVIEW_REQUIRED"
    | "BLOCKED"
    | "FAILED"
    | "DUPLICATE_SKIPPED";
  dry_run: boolean;
  actual_sent: boolean;
  attempt_count: number;
  updated_at_utc: string;
};

const statusLabels: Record<DeliveryRecord["status"], string> = {
  SENT: "Sent",
  DRY_RUN: "Dry run",
  IN_PROGRESS: "Outcome pending",
  REVIEW_REQUIRED: "Review required",
  BLOCKED: "Blocked",
  FAILED: "Failed",
  DUPLICATE_SKIPPED: "Duplicate blocked",
};

function formatTime(value: string) {
  const date = new Date(value);

  if (Number.isNaN(date.getTime())) {
    return "Timestamp unavailable";
  }

  return new Intl.DateTimeFormat("en-GB", {
    timeZone: "Asia/Colombo",
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: true,
  }).format(date);
}

function statusColor(status: DeliveryRecord["status"]) {
  if (status === "SENT") {
    return "text-emerald-700";
  }

  if (status === "DRY_RUN") {
    return "text-blue-700";
  }

  if (
    status === "IN_PROGRESS" ||
    status === "REVIEW_REQUIRED"
  ) {
    return "text-amber-700";
  }

  if (status === "FAILED" || status === "BLOCKED") {
    return "text-red-700";
  }

  return "text-slate-600";
}

export function DeliveryHistory({
  refreshKey = 0,
}: {
  refreshKey?: number;
}) {
  const [records, setRecords] =
    useState<DeliveryRecord[]>([]);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const requestRef =
    useRef<AbortController | null>(null);

  const refresh = useCallback(async () => {
    requestRef.current?.abort();

    const controller = new AbortController();
    requestRef.current = controller;

    setLoading(true);
    setError("");

    try {
      const response = await fetch(
        "/api/whatsapp/history",
        {
          method: "GET",
          headers: {
            "X-Import-Request": "1",
          },
          cache: "no-store",
          redirect: "error",
          signal: controller.signal,
        }
      );

      if (!response.ok) {
        throw new Error("History request failed.");
      }

      const data = await response.json();

      if (
        data.success !== true ||
        data.distribution_enabled !== false ||
        !Array.isArray(data.history) ||
        data.count !== data.history.length
      ) {
        throw new Error("Invalid history response.");
      }

      if (!controller.signal.aborted) {
        setRecords(data.history);
      }

    } catch {
      if (!controller.signal.aborted) {
        setRecords([]);
        setError("Delivery history unavailable.");
      }

    } finally {
      if (!controller.signal.aborted) {
        setLoading(false);
      }
    }
  }, []);

  useEffect(() => {
    const timer = window.setTimeout(() => void refresh(), 0);

    return () => {
      window.clearTimeout(timer);
      requestRef.current?.abort();
    };
  }, [refresh, refreshKey]);

  return (
    <div className="space-y-2 border-t border-slate-200 pt-3">
      <div className="flex items-center justify-between gap-2">
        <h4 className="text-xs font-semibold text-slate-700">
          Saved delivery history
        </h4>

        <button
          type="button"
          disabled={loading}
          onClick={() => void refresh()}
          className="text-xs font-medium text-emerald-700 disabled:opacity-50"
        >
          {loading ? "Loading..." : "Refresh history"}
        </button>
      </div>

      {error && (
        <p role="alert" className="text-xs text-red-700">
          {error}
        </p>
      )}

      {!loading && !error && records.length === 0 && (
        <p className="text-xs text-slate-500">
          No saved delivery records.
        </p>
      )}

      {!error && (
        <div className="max-h-64 space-y-2 overflow-y-auto">
          {records.map(item => (
            <div
              key={item.history_id}
              className="rounded-lg border border-slate-200 p-2"
            >
              <div className="flex justify-between gap-2">
                <span className="text-xs font-medium">
                  {item.destination_label}
                </span>

                <span
                  className={
                    "text-xs font-semibold " +
                    statusColor(item.status)
                  }
                >
                  {statusLabels[item.status]}
                </span>
              </div>

              <p className="mt-1 text-xs text-slate-500">
                {formatTime(item.updated_at_utc)}
              </p>

              <p className="text-xs text-slate-500">
                {item.dry_run ? "Dry run" : "Live delivery"}
                {" | "}
                {item.attempt_count} attempt(s)
              </p>
            </div>
          ))}
        </div>
      )}

      <p className="text-xs text-slate-500">
        Saved delivery states from SQLite.
        Sending does not confirm recipient receipt.
      </p>
    </div>
  );
}
