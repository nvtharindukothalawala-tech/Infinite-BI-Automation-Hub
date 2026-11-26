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
  BrandPerformance,
  type BrandRow,
} from "@/components/dashboard/brand-performance";

import {
  getSnapshots,
} from "@/lib/api/system";

import {
  getReportingDates,
} from "@/lib/api/reporting-dates";

import {
  getBrandAnalytics,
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

async function renderBrandsPage(query: Awaited<PageProps["searchParams"]>) {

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
        selectedDate={
          selectedDate?.report_date ?? ""
        }
      />
    );

    if (!selectedDate) {

      return (
        <div className="space-y-6">

          <h1 className="text-2xl font-bold text-slate-900">
            Brand Performance
          </h1>

          {filters}

          <div className="rounded-lg border border-amber-200 bg-amber-50 p-5 text-sm text-amber-900">
            No valid reporting date selected.
            Choose another date or snapshot.
          </div>

        </div>
      );
    }

    const [brands, daily] = await Promise.all([
      getBrandAnalytics(
        snapshot.run_id,
        selectedDate.report_date,
      ),
      getDailyRevenue(
        snapshot.run_id,
        selectedDate.report_date,
      ),
    ]);

    if (
      brands.run_id !== snapshot.run_id ||
      brands.today_date !== selectedDate.report_date ||
      brands.yesterday_date !== daily.yesterday_date ||
      brands.total.today_cents !==
        daily.total.today_cents ||
      brands.total.yesterday_cents !==
        daily.total.yesterday_cents ||
      brands.total.delta_cents !==
        daily.total.delta_cents
    ) {
      throw new Error(
        "Brand revenue reconciliation failed."
      );
    }

    const rows: BrandRow[] = brands.entities.map(
      (item) => {

        if (
          item.today.net_revenue_cents !==
            item.comparison.today_cents ||
          item.yesterday.net_revenue_cents !==
            item.comparison.yesterday_cents
        ) {
          throw new Error(
            "Entity reconciliation failed."
          );
        }

        return {
          name: item.entity_name,
          sector: item.sector,
          segment: item.segment,
          gross: item.today.gross_sales_cents,
          returns: item.today.returns_cents,
          net: item.comparison.today_cents,
          previous: item.comparison.yesterday_cents,
          delta: item.comparison.delta_cents,
          salesRows: item.today.sales_rows,
          returnRows: item.today.returns_rows,
        };
      }
    );

    if (
      new Set(rows.map((row) => row.name)).size !==
        rows.length ||
      rows.reduce(
        (sum, row) => sum + row.gross,
        0,
      ) !== daily.today.total.gross_sales_cents ||
      rows.reduce(
        (sum, row) => sum + row.returns,
        0,
      ) !== daily.today.total.returns_cents
    ) {
      throw new Error(
        "Brand breakdown validation failed."
      );
    }

    return (
      <div className="mx-auto max-w-[1800px] space-y-6">

        <section>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">
            Brand Performance
          </h1>

          <p className="mt-1 text-sm text-slate-500">
            Compare recorded revenue across brands,
            business sectors and reporting entities.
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
              with the full recorded previous day.
              These are not same-hour comparisons.
            </p>

          </div>

        </div>

        {filters}

        <div className="flex flex-wrap items-center gap-x-6 gap-y-2 rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-900">

          <ShieldCheck className="h-5 w-5" />

          <span>
            Financial reconciliation passed
          </span>

          <span>
            Snapshot Run {snapshot.run_id}
          </span>

          <span>
            {formatReportDate(
              selectedDate.report_date
            )}
          </span>

        </div>

        {!selectedDate.previous_day_has_records && (

          <div className="rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
            Previous-day records are unavailable.
            Revenue differences and previous-day chart
            series will not be displayed.
          </div>

        )}

        {(!selectedDate.has_return_records ||
          !selectedDate.has_sales_records) && (

          <div className="rounded-lg border border-amber-200 bg-amber-50 p-4 text-xs text-amber-900">
            Sales or return records are missing for
            the selected date. Recorded totals must
            be interpreted with caution.
          </div>

        )}

        <BrandPerformance
          key={`${snapshot.run_id}:${selectedDate.report_date}`}
          rows={rows}
          totalRevenue={brands.total.today_cents}
          reportDate={brands.today_date}
          previousDate={brands.yesterday_date}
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
                formatReportDate(brands.today_date),
              ],
              [
                "Snapshot loaded",
                formatLocalTimestamp(
                  brands.metadata.snapshot_loaded_local
                ),
              ],
              [
                "Source export captured",
                formatLocalTimestamp(
                  brands.metadata.export_captured_at
                ),
              ],
              [
                "Source completeness",
                brands.source_completeness_verified
                  ? "Marked verified by backend"
                  : "Unverified",
              ],
              [
                "Report status",
                brands.report_status,
              ],
              [
                "Business approval",
                brands.approval_status,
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

function renderBrandsPageFallback() {

    return (
      <div className="space-y-6">

        <h1 className="text-2xl font-bold text-slate-900">
          Brand Performance
        </h1>

        <div className="flex items-start gap-3 rounded-lg border border-red-200 bg-red-50 p-5 text-sm text-red-800">

          <AlertCircle className="h-5 w-5 shrink-0" />

          <div>

            <p className="font-semibold">
              Brand analytics unavailable
            </p>

            <p className="mt-1">
              Check the backend connection, selected
              snapshot and financial validation.
            </p>

            <Link
              href="/brands"
              className="mt-3 inline-block font-medium underline"
            >
              Reset brand filters
            </Link>

          </div>

        </div>

      </div>
    );
}

export default async function BrandsPage({ searchParams }: PageProps) {
  const query = await searchParams;

  const result = await renderBrandsPage(query)
    .then((content) => ({ content }))
    .catch(() => null);

  if (result === null) {
    return renderBrandsPageFallback();
  }

  return result.content;
}
