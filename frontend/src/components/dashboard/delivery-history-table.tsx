"use client";

import { useMemo, useState } from "react";

import {
  Search,
  ChevronDown,
  ChevronUp,
  History,
} from "lucide-react";

import {
  DeliveryStatusIndicator,
} from "@/components/dashboard/delivery-status";

import type {
  DeliveryRecord,
} from "@/lib/schemas/deliveries";

import {
  formatReportDate,
  formatLocalTimestamp,
} from "@/lib/formatters";

export function DeliveryHistoryTable({
  records,
}: {
  records: DeliveryRecord[];
}) {
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("ALL");
  const [expanded, setExpanded] =
    useState<string | null>(null);

  const visibleRecords = useMemo(() => {
    const term = search.trim().toLowerCase();

    return records
      .filter(
        (record) =>
          status === "ALL" ||
          record.delivery_status === status
      )
      .filter((record) => {
        const searchable = [
          record.report_date,
          record.delivery_key,
          record.batch_id,
          record.filename,
          record.delivery_status,
          `run ${record.run_id}`,
        ].join(" ").toLowerCase();

        return searchable.includes(term);
      })
      .sort(
        (a, b) =>
          Date.parse(b.updated_at_utc) -
          Date.parse(a.updated_at_utc)
      );
  }, [records, search, status]);

  return (
    <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">

      <div className="flex items-center gap-2">

        <History className="h-5 w-5 text-slate-500" />

        <h2 className="font-semibold text-slate-900">
          Delivery History
        </h2>

      </div>

      <p className="mt-1 text-xs text-slate-500">
        Search and review registered delivery records.
      </p>

      <div className="mt-5 grid gap-4 md:grid-cols-2">

        <div className="space-y-2">

          <label
            htmlFor="delivery-search"
            className="text-xs font-medium text-slate-600"
          >
            Search Delivery Records
          </label>

          <div className="relative">

            <Search className="absolute left-3 top-3 h-4 w-4 text-slate-400" />

            <input
              id="delivery-search"
              value={search}
              onChange={(event) =>
                setSearch(event.target.value)
              }
              placeholder="Date, batch, snapshot..."
              className="h-10 w-full rounded-lg border border-slate-200 pl-9 pr-3 text-sm"
            />

          </div>

        </div>

        <div className="space-y-2">

          <label
            htmlFor="delivery-status"
            className="text-xs font-medium text-slate-600"
          >
            Delivery Status
          </label>

          <select
            id="delivery-status"
            value={status}
            onChange={(event) =>
              setStatus(event.target.value)
            }
            className="h-10 w-full rounded-lg border border-slate-200 bg-white px-3 text-sm"
          >
            <option value="ALL">All Statuses</option>
            <option value="BLOCKED">Blocked</option>
            <option value="PENDING">Pending</option>
            <option value="PREPARED">Prepared</option>
            <option value="SENT">Sent</option>
          </select>

        </div>

      </div>

      <p
        role="status"
        className="mt-4 text-xs text-slate-500"
      >
        Showing {visibleRecords.length} of {records.length}
        {" "}delivery records
      </p>

      <div className="mt-4 overflow-x-auto">

        <table className="w-full min-w-[850px] text-sm">

          <thead>
            <tr className="border-b border-slate-200 text-xs text-slate-500">

              {[
                "Reporting Date",
                "Snapshot",
                "Status",
                "Notification",
                "Updated",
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

            {visibleRecords.map((record) => (

              <tr
                key={record.delivery_key}
                className="border-b border-slate-100 hover:bg-slate-50"
              >

                <td className="px-3 py-4 font-medium text-slate-900">
                  {formatReportDate(record.report_date)}
                </td>

                <td className="px-3 py-4">
                  Run {record.run_id}
                </td>

                <td className="px-3 py-4">
                  <DeliveryStatusIndicator
                    status={record.delivery_status}
                  />
                </td>

                <td className="px-3 py-4 text-xs text-slate-600">
                  {record.notification_status ?? "Not recorded"}
                </td>

                <td className="px-3 py-4 text-xs text-slate-600">
                  {formatLocalTimestamp(
                    record.updated_at_utc
                  )}
                </td>

                <td className="px-3 py-4">

                  <button
                    type="button"
                    aria-expanded={
                      expanded === record.delivery_key
                    }
                    onClick={() =>
                      setExpanded(
                        expanded === record.delivery_key
                          ? null
                          : record.delivery_key
                      )
                    }
                    className="inline-flex items-center gap-1 rounded-md border border-slate-200 px-3 py-2 text-xs font-medium hover:bg-slate-100"
                  >
                    Details

                    {expanded === record.delivery_key
                      ? <ChevronUp className="h-3 w-3" />
                      : <ChevronDown className="h-3 w-3" />}

                  </button>

                </td>

              </tr>

            ))}

            {visibleRecords.length === 0 && (
              <tr>
                <td
                  colSpan={6}
                  className="py-12 text-center text-slate-500"
                >
                  No matching delivery records.
                </td>
              </tr>
            )}

          </tbody>

        </table>

      </div>

      {visibleRecords
        .filter(
          (record) => record.delivery_key === expanded
        )
        .map((record) => (

          <article
            key={record.delivery_key}
            className="mt-5 rounded-lg border border-slate-200 bg-slate-50 p-4"
          >

            <h3 className="text-sm font-semibold text-slate-900">
              Delivery Record Details
            </h3>

            <div className="mt-3 grid gap-4 text-xs md:grid-cols-2">

              {[
                ["Delivery key", record.delivery_key],
                ["Batch ID", record.batch_id],
                ["Report file", record.filename],
                ["Report status", record.report_status],
                ["Distribution", "Disabled"],
                [
                  "Created",
                  formatLocalTimestamp(record.created_at_utc),
                ],
                [
                  "Prepared",
                  record.prepared_at_utc
                    ? formatLocalTimestamp(record.prepared_at_utc)
                    : "Not recorded",
                ],
                [
                  "Sent",
                  record.sent_at_utc
                    ? formatLocalTimestamp(record.sent_at_utc)
                    : "Not recorded",
                ],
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

            <div className="mt-4 border-t border-slate-200 pt-4">

              <p className="text-xs text-slate-500">
                Recorded PNG SHA-256
              </p>

              <p className="mt-1 break-all font-mono text-[10px] text-slate-700">
                {record.sha256}
              </p>

            </div>

          </article>

        ))}

      <p className="mt-5 text-xs leading-relaxed text-slate-500">
        Delivery statuses reflect recorded application events.
        A launched notification is not evidence that a message
        was delivered or read.
      </p>

    </section>
  );
}
