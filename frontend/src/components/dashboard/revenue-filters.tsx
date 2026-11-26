"use client";

import {
  useRouter,
  usePathname,
} from "next/navigation";

import { useTransition } from "react";

import {
  Database,
  CalendarDays,
  LoaderCircle,
} from "lucide-react";

import type { Snapshot } from "@/lib/schemas/system";

import type {
  ReportingDate,
} from "@/lib/schemas/reporting-dates";

import {
  formatReportDate,
} from "@/lib/formatters";

export function RevenueFilters({
  snapshots,
  dates,
  selectedRun,
  selectedDate,
}: {
  snapshots: Snapshot[];
  dates: ReportingDate[];
  selectedRun: number;
  selectedDate: string;
}) {
  const router = useRouter();
  const pathname = usePathname();

  const [pending, startTransition] =
    useTransition();

  function navigate(
    runId: number,
    reportDate?: string,
  ) {
    const params = new URLSearchParams();

    params.set("run_id", String(runId));

    if (reportDate) {
      params.set("report_date", reportDate);
    }

    startTransition(() => {
      router.push(
        `${pathname}?${params.toString()}`
      );
    });
  }

  return (
    <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">

      <div className="grid gap-4 md:grid-cols-3">

        <div className="space-y-2">

          <label
            htmlFor="snapshot"
            className="flex items-center gap-2 text-xs font-medium text-slate-600"
          >
            <Database className="h-4 w-4" />
            Database Snapshot
          </label>

          <select
            id="snapshot"
            value={selectedRun}
            disabled={pending}
            onChange={(event) =>
              navigate(Number(event.target.value))
            }
            className="h-10 w-full rounded-lg border border-slate-200 bg-white px-3 text-sm text-slate-900 outline-none focus:border-blue-500"
          >
            {snapshots.map((snapshot) => (
              <option
                key={snapshot.run_id}
                value={snapshot.run_id}
              >
                Run {snapshot.run_id}
              </option>
            ))}
          </select>

        </div>

        <div className="space-y-2">

          <label
            htmlFor="report-date"
            className="flex items-center gap-2 text-xs font-medium text-slate-600"
          >
            <CalendarDays className="h-4 w-4" />
            Reporting Date
          </label>

          <select
            id="report-date"
            value={selectedDate}
            disabled={pending || dates.length === 0}
            onChange={(event) =>
              navigate(
                selectedRun,
                event.target.value,
              )
            }
            className="h-10 w-full rounded-lg border border-slate-200 bg-white px-3 text-sm text-slate-900 outline-none focus:border-blue-500"
          >
            {dates.length === 0 && (
              <option value="">
                No reporting dates
              </option>
            )}

            {dates.map((item) => (
              <option
                key={item.report_date}
                value={item.report_date}
              >
                {formatReportDate(item.report_date)}
              </option>
            ))}
          </select>

        </div>

        <div className="flex items-end">

          <button
            type="button"
            disabled={pending}
            onClick={() => {
              startTransition(() => {
                router.refresh();
              });
            }}
            className="flex h-10 w-full items-center justify-center gap-2 rounded-lg bg-blue-700 px-4 text-sm font-medium text-white hover:bg-blue-800 disabled:opacity-50"
          >
            {pending && (
              <LoaderCircle className="h-4 w-4 animate-spin" />
            )}

            {pending
              ? "Loading..."
              : "Refresh Data"}
          </button>

        </div>

      </div>

      <p
        role="status"
        className="mt-3 text-xs text-slate-500"
      >
        {pending
          ? "Retrieving reporting data..."
          : `${dates.length} available reporting dates`}
      </p>

    </section>
  );
}
