import Link from "next/link";

import {
  ShieldAlert,
  ShieldCheck,
  AlertCircle,
} from "lucide-react";

import {
  RevenueFilters,
} from "@/components/dashboard/revenue-filters";

import {
  GroupAnalytics,
  type GroupRow,
} from "@/components/dashboard/group-analytics";

import { getSnapshots } from "@/lib/api/system";

import {
  getReportingDates,
} from "@/lib/api/reporting-dates";

import {
  getGroupAnalytics,
  getDailyRevenue,
} from "@/lib/api/revenue";

import {
  formatReportDate,
  formatLocalTimestamp,
} from "@/lib/formatters";

export const dynamic = "force-dynamic";

type PageProps = {
  searchParams: Promise<{
    run_id?: string | string[];
    report_date?: string | string[];
  }>;
};

async function renderGroupsPage(query: Awaited<PageProps["searchParams"]>) {

    const snapshots = await getSnapshots();

    const requestedRun =
      typeof query.run_id === "string"
        ? Number(query.run_id)
        : snapshots.latest_run_id;

    const snapshot = snapshots.snapshots.find(
      (item) => item.run_id === requestedRun
    );

    if (!snapshot) {
      throw new Error("Snapshot unavailable.");
    }

    const availability = await getReportingDates(
      snapshot.run_id
    );

    const selectedDate =
      typeof query.report_date === "string"
        ? availability.dates.find(
            (item) =>
              item.report_date === query.report_date
          )
        : availability.dates[0];

    const filters = (
      <RevenueFilters
        snapshots={snapshots.snapshots}
        dates={availability.dates}
        selectedRun={snapshot.run_id}
        selectedDate={selectedDate?.report_date ?? ""}
      />
    );

    if (!selectedDate) {
      return (
        <div className="space-y-6">

          <h1 className="text-2xl font-bold text-slate-900">
            Business Group Analytics
          </h1>

          {filters}

          <div className="rounded-lg border border-amber-200 bg-amber-50 p-5 text-sm text-amber-900">
            No valid reporting date selected.
            Choose another date or snapshot.
          </div>

        </div>
      );
    }

    const [groups, daily] = await Promise.all([
      getGroupAnalytics(
        snapshot.run_id,
        selectedDate.report_date,
      ),
      getDailyRevenue(
        snapshot.run_id,
        selectedDate.report_date,
      ),
    ]);

    if (
      groups.run_id !== snapshot.run_id ||
      groups.today_date !== selectedDate.report_date ||
      groups.yesterday_date !== daily.yesterday_date ||
      groups.groups_overlap !== true ||
      groups.total.today_cents !== daily.total.today_cents ||
      groups.total.yesterday_cents !== daily.total.yesterday_cents ||
      groups.total.delta_cents !== daily.total.delta_cents
    ) {
      throw new Error("Group reporting context mismatch.");
    }

    const rows: GroupRow[] = groups.groups.map((item) => {

      const expected = daily.groups[item.group_name];

      if (
        !expected ||
        item.comparison.today_cents !== expected.today_cents ||
        item.comparison.yesterday_cents !== expected.yesterday_cents ||
        item.comparison.delta_cents !== expected.delta_cents ||
        item.today.net_revenue_cents !== item.comparison.today_cents ||
        item.yesterday.net_revenue_cents !== item.comparison.yesterday_cents
      ) {
        throw new Error("Group reconciliation failed.");
      }

      return {
        name: item.group_name,
        gross: item.today.gross_sales_cents,
        returns: item.today.returns_cents,
        net: item.comparison.today_cents,
        previous: item.comparison.yesterday_cents,
        delta: item.comparison.delta_cents,
      };
    });

    if (
      new Set(rows.map((row) => row.name)).size !== rows.length ||
      rows.length !== Object.keys(daily.groups).length
    ) {
      throw new Error("Group coverage validation failed.");
    }

    const grandTotal = rows.find(
      (row) => row.name === "GRAND TOTAL"
    );

    if (
      !grandTotal ||
      grandTotal.net !== daily.total.today_cents ||
      grandTotal.previous !== daily.total.yesterday_cents ||
      grandTotal.delta !== daily.total.delta_cents ||
      grandTotal.gross !== daily.today.total.gross_sales_cents ||
      grandTotal.returns !== daily.today.total.returns_cents
    ) {
      throw new Error("Grand total reconciliation failed.");
    }

    const previousDate = availability.dates.find(
      (item) => item.report_date === groups.yesterday_date
    );

    return (
      <div className="mx-auto max-w-[1800px] space-y-6">

        <section>

          <h1 className="text-2xl font-bold tracking-tight text-slate-900">
            Business Group Analytics
          </h1>

          <p className="mt-1 text-sm text-slate-500">
            Monitor consolidated revenue across business
            sectors and reporting groups.
          </p>

        </section>

        <div className="flex items-start gap-3 rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">

          <ShieldAlert className="mt-0.5 h-5 w-5 shrink-0" />

          <div>
            <p className="font-semibold">
              Development Only
            </p>

            <p className="mt-1 text-xs leading-relaxed">
              Source completeness remains unverified.
              Available reporting-day records are compared
              against the full recorded previous day.
              Distribution remains disabled.
            </p>
          </div>

        </div>

        {filters}

        <div className="flex flex-wrap items-center gap-x-6 gap-y-2 rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-900">

          <ShieldCheck className="h-5 w-5" />

          <span>Group reconciliation passed</span>

          <span>Snapshot Run {snapshot.run_id}</span>

          <span>
            {formatReportDate(selectedDate.report_date)}
          </span>

        </div>

        {!selectedDate.previous_day_has_records && (
          <div className="rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
            Previous-day records are unavailable.
            Previous-day values and differences are excluded.
          </div>
        )}

        {(!selectedDate.has_return_records ||
          !selectedDate.has_sales_records) && (
          <div className="rounded-lg border border-amber-200 bg-amber-50 p-4 text-xs text-amber-900">
            Sales or return records are missing for the
            selected date. Zero recorded amounts do not
            prove zero business activity.
          </div>
        )}

        {previousDate &&
          (!previousDate.has_sales_records ||
            !previousDate.has_return_records) && (
          <div className="rounded-lg border border-amber-200 bg-amber-50 p-4 text-xs text-amber-900">
            Previous-day sales or return records are missing.
            Interpret comparisons with caution.
          </div>
        )}

        <GroupAnalytics
          key={`${snapshot.run_id}:${selectedDate.report_date}`}
          rows={rows}
          reportDate={groups.today_date}
          previousDate={groups.yesterday_date}
          previousAvailable={
            selectedDate.previous_day_has_records
          }
        />

        <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">

          <h2 className="font-semibold text-slate-900">
            Reporting Context
          </h2>

          <div className="mt-4 divide-y divide-slate-100 text-sm">

            {[
              [
                "Reporting date",
                formatReportDate(groups.today_date),
              ],
              [
                "Snapshot loaded",
                formatLocalTimestamp(
                  groups.metadata.snapshot_loaded_local
                ),
              ],
              [
                "Source export captured",
                formatLocalTimestamp(
                  groups.metadata.export_captured_at
                ),
              ],
              [
                "Source completeness",
                groups.source_completeness_verified
                  ? "Marked verified by backend"
                  : "Unverified",
              ],
              [
                "Group overlap",
                "Yes - totals are not additive",
              ],
              [
                "Report status",
                groups.report_status,
              ],
              [
                "Business approval",
                groups.approval_status,
              ],
            ].map(([label, value]) => (
              <div
                key={label}
                className="flex flex-wrap justify-between gap-2 py-3"
              >
                <span className="text-slate-600">
                  {label}
                </span>

                <span className="font-medium text-slate-900">
                  {value}
                </span>
              </div>
            ))}

          </div>

        </section>

      </div>
    );


}

function renderGroupsPageFallback() {

    return (
      <div className="space-y-6">

        <h1 className="text-2xl font-bold text-slate-900">
          Business Group Analytics
        </h1>

        <div className="flex items-start gap-3 rounded-lg border border-red-200 bg-red-50 p-5 text-sm text-red-800">

          <AlertCircle className="h-5 w-5 shrink-0" />

          <div>
            <p className="font-semibold">
              Business group analytics unavailable
            </p>

            <p className="mt-1">
              Check the backend connection, reporting
              context and financial reconciliation.
            </p>

            <Link
              href="/groups"
              className="mt-3 inline-block font-medium underline"
            >
              Reset group filters
            </Link>
          </div>

        </div>

      </div>
    );
}

export default async function GroupsPage({ searchParams }: PageProps) {
  const query = await searchParams;

  const result = await renderGroupsPage(query)
    .then((content) => ({ content }))
    .catch(() => null);

  if (result === null) {
    return renderGroupsPageFallback();
  }

  return result.content;
}
