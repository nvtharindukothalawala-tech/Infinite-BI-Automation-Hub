"use client";

import { useState } from "react";

import {
  History,
  Search,
  ChevronDown,
  ChevronUp,
} from "lucide-react";

import type {
  BatchRecord,
} from "@/lib/schemas/batches";

import {
  formatReportDate,
  formatLocalTimestamp,
} from "@/lib/formatters";

export function BatchStatusIndicator({
  status,
}: {
  status: string;
}) {

  const style =
    status === "COMPLETED"
      ? "border-emerald-200 bg-emerald-50 text-emerald-700"
      : status === "FAILED"
        ? "border-red-200 bg-red-50 text-red-700"
        : "border-amber-200 bg-amber-50 text-amber-700";

  return (
    <span
      className={`inline-flex rounded-md border px-2.5 py-1 text-[10px] font-semibold ${style}`}
    >
      {status}
    </span>
  );
}

export function BatchHistoryTable({
  records,
}: {
  records: BatchRecord[];
}) {

  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("ALL");

  const [expanded, setExpanded] =
    useState<string | null>(null);

  const statuses = [
    ...new Set(records.map((batch) => batch.status)),
  ].sort();

  const visibleRecords = (() => {

    const term = search.trim().toLowerCase();

    return records
      .filter(
        (batch) =>
          status === "ALL" ||
          batch.status === status
      )
      .filter((batch) =>
        [
          batch.batch_id,
          batch.report_date,
          batch.status,
          batch.database_status ?? "",
          `run ${batch.run_id ?? ""}`,
        ].join(" ").toLowerCase().includes(term)
      )
      .sort(
        (a, b) =>
          Date.parse(b.started_at_utc) -
          Date.parse(a.started_at_utc)
      );

  })();

  return (
    <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">

      <div className="flex items-center gap-2">
        <History className="h-5 w-5 text-slate-500" />

        <h2 className="font-semibold text-slate-900">
          Batch Processing History
        </h2>
      </div>

      <p className="mt-1 text-xs text-slate-500">
        Search archived processing events and inspect
        their associated database snapshots.
      </p>

      <div className="mt-5 grid gap-4 md:grid-cols-2">

        <div className="space-y-2">

          <label
            htmlFor="batch-search"
            className="text-xs font-medium text-slate-600"
          >
            Search Batch Records
          </label>

          <div className="relative">

            <Search className="absolute left-3 top-3 h-4 w-4 text-slate-400" />

            <input
              id="batch-search"
              value={search}
              onChange={(event) =>
                setSearch(event.target.value)
              }
              placeholder="Date, batch ID, snapshot..."
              className="h-10 w-full rounded-lg border border-slate-200 pl-9 pr-3 text-sm"
            />

          </div>

        </div>

        <div className="space-y-2">

          <label
            htmlFor="batch-status"
            className="text-xs font-medium text-slate-600"
          >
            Batch Status
          </label>

          <select
            id="batch-status"
            value={status}
            onChange={(event) =>
              setStatus(event.target.value)
            }
            className="h-10 w-full rounded-lg border border-slate-200 bg-white px-3 text-sm"
          >

            <option value="ALL">
              All Statuses
            </option>

            {statuses.map((value) => (
              <option key={value} value={value}>
                {value}
              </option>
            ))}

          </select>

        </div>

      </div>

      <p
        role="status"
        className="mt-4 text-xs text-slate-500"
      >
        Showing {visibleRecords.length} of {records.length}
        {" "}batch records
      </p>

      <div className="mt-4 overflow-x-auto">

        <table className="w-full min-w-[1050px] text-sm">

          <thead>
            <tr className="border-b border-slate-200 text-xs text-slate-500">

              {[
                "Reporting Date",
                "Snapshot",
                "Status",
                "Database",
                "Reports",
                "Started",
                "Details",
              ].map((heading) => (

                <th
                  key={heading}
                  scope="col"
                  className="whitespace-nowrap px-3 py-3 text-left"
                >
                  {heading}
                </th>

              ))}

            </tr>
          </thead>

          <tbody>

            {visibleRecords.map((batch) => (

              <tr
                key={batch.batch_id}
                className="border-b border-slate-100 hover:bg-slate-50"
              >

                <td className="px-3 py-4 font-medium">
                  {formatReportDate(batch.report_date)}
                </td>

                <td className="px-3 py-4">
                  {batch.run_id === null
                    ? "Unavailable"
                    : `Run ${batch.run_id}`}
                </td>

                <td className="px-3 py-4">
                  <BatchStatusIndicator
                    status={batch.status}
                  />
                </td>

                <td className="px-3 py-4 text-xs">
                  {batch.database_status ?? "Unavailable"}
                </td>

                <td className="px-3 py-4 tabular-nums">
                  {batch.report_count}
                </td>

                <td className="px-3 py-4 text-xs">
                  {formatLocalTimestamp(
                    batch.started_at_utc
                  )}
                </td>

                <td className="px-3 py-4">

                  <button
                    type="button"
                    aria-expanded={
                      expanded === batch.batch_id
                    }
                    onClick={() =>
                      setExpanded(
                        expanded === batch.batch_id
                          ? null
                          : batch.batch_id
                      )
                    }
                    className="inline-flex items-center gap-1 rounded-md border border-slate-200 px-3 py-2 text-xs hover:bg-slate-100"
                  >
                    Details

                    {expanded === batch.batch_id
                      ? <ChevronUp className="h-3 w-3" />
                      : <ChevronDown className="h-3 w-3" />}

                  </button>

                </td>

              </tr>

            ))}

            {visibleRecords.length === 0 && (
              <tr>
                <td
                  colSpan={7}
                  className="py-12 text-center text-slate-500"
                >
                  No matching batch records.
                </td>
              </tr>
            )}

          </tbody>

        </table>

      </div>

      {visibleRecords
        .filter(
          (batch) => batch.batch_id === expanded
        )
        .map((batch) => (

          <article
            key={batch.batch_id}
            className="mt-5 rounded-lg border border-slate-200 bg-slate-50 p-4"
          >

            <h3 className="text-sm font-semibold">
              Batch Processing Details
            </h3>

            <div className="mt-4 grid gap-4 text-xs md:grid-cols-2 xl:grid-cols-3">

              {[
                ["Batch ID", batch.batch_id],
                ["Report status", batch.report_status ?? "Unavailable"],
                ["Sales rows", batch.sales_rows?.toLocaleString("en-US") ?? "Unavailable"],
                ["Return rows", batch.returns_rows?.toLocaleString("en-US") ?? "Unavailable"],
                ["Incoming cleanup", batch.incoming_cleanup ?? "Unavailable"],
                [
                  "Completed",
                  formatLocalTimestamp(batch.completed_at_utc),
                ],
                [
                  "Source completeness",
                  batch.source_completeness_verified
                    ? "Marked verified"
                    : "Unverified",
                ],
                ["Distribution", "Disabled"],
                ["Generated reports", String(batch.report_count)],
              ].map(([label, value]) => (

                <div key={label} className="min-w-0">

                  <p className="text-slate-500">
                    {label}
                  </p>

                  <p className="mt-1 break-all font-medium text-slate-900">
                    {value}
                  </p>

                </div>

              ))}

            </div>

          </article>

        ))}

      <p className="mt-5 text-xs leading-relaxed text-slate-500">
        Multiple batches may reuse the same database snapshot.
        Transaction counts must not be summed across batch history.
      </p>

    </section>
  );
}
