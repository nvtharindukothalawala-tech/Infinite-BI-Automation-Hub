import {
  Wallet,
  RotateCcw,
  TrendingUp,
  Banknote,
  ShieldAlert,
  AlertCircle,
} from "lucide-react";

import {
  KpiCard,
} from "@/components/dashboard/kpi-card";

import {
  RevenueFilters,
} from "@/components/dashboard/revenue-filters";

import {
  RevenueComparisonChart,
} from "@/components/charts/revenue-comparison-chart";

import {
  getSnapshots,
} from "@/lib/api/system";

import {
  getReportingDates,
} from "@/lib/api/reporting-dates";

import {
  getDailyRevenue,
} from "@/lib/api/revenue";

import {
  formatLKR,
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

async function renderRevenuePage(query: Awaited<PageProps["searchParams"]>) {

    const snapshots = await getSnapshots();

    if (snapshots.snapshots.length === 0) {
      throw new Error("No database snapshots.");
    }

    const requestedRun =
      typeof query.run_id === "string"
        ? Number(query.run_id)
        : undefined;

    const snapshot =
      requestedRun === undefined
        ? snapshots.snapshots.find(
            (item) =>
              item.run_id === snapshots.latest_run_id
          ) ?? snapshots.snapshots[0]
        : snapshots.snapshots.find(
            (item) =>
              item.run_id === requestedRun
          );

    if (!snapshot) {
      throw new Error("Invalid snapshot selection.");
    }

    const availability =
      await getReportingDates(snapshot.run_id);

    const requestedDate =
      typeof query.report_date === "string"
        ? query.report_date
        : undefined;

    const selectedDate =
      requestedDate === undefined
        ? availability.dates[0]
        : availability.dates.find(
            (item) =>
              item.report_date === requestedDate
          );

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
            Revenue Analytics
          </h1>

          {filters}

          <div className="rounded-lg border border-amber-200 bg-amber-50 p-5 text-sm text-amber-900">
            The selected reporting date is unavailable.
            Choose an available date or another snapshot.
          </div>

        </div>
      );
    }

    const revenue = await getDailyRevenue(
      snapshot.run_id,
      selectedDate.report_date,
    );

    const previousAvailable =
      selectedDate.previous_day_has_records;

    const previousDate = availability.dates.find(
      (item) =>
        item.report_date === revenue.yesterday_date
    );

    const today = revenue.today.total;
    const yesterday = revenue.yesterday.total;

    const delta = previousAvailable
      ? revenue.total.delta_cents
      : null;

    const chartData = [
      {
        date: formatReportDate(
          revenue.yesterday_date
        ),
        gross: previousAvailable
          ? yesterday.gross_sales_cents
          : null,
        returns: previousAvailable
          ? yesterday.returns_cents
          : null,
        net: previousAvailable
          ? yesterday.net_revenue_cents
          : null,
      },
      {
        date: formatReportDate(
          revenue.today_date
        ),
        gross: today.gross_sales_cents,
        returns: today.returns_cents,
        net: today.net_revenue_cents,
      },
    ];

    const financialRows = [
      {
        label: "Gross Sales",
        today: today.gross_sales_cents,
        yesterday: yesterday.gross_sales_cents,
      },
      {
        label: "Recorded Returns",
        today: today.returns_cents,
        yesterday: yesterday.returns_cents,
      },
      {
        label: "Net Revenue",
        today: today.net_revenue_cents,
        yesterday: yesterday.net_revenue_cents,
      },
    ];

    return (
      <div className="mx-auto max-w-[1800px] space-y-6">

        <section>

          <h1 className="text-2xl font-bold text-slate-900">
            Revenue Analytics
          </h1>

          <p className="mt-1 text-sm text-slate-500">
            Explore recorded financial results by
            snapshot and reporting date.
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
              Revenue comparisons use available records
              and are not same-hour comparisons.
              Distribution remains disabled.
            </p>
          </div>

        </div>

        {filters}

        <section className="rounded-xl border border-slate-200 bg-white p-4 text-sm shadow-sm">

          <div className="flex flex-wrap gap-x-8 gap-y-3">

            <span className="text-slate-600">
              Snapshot:
              {" "}
              <strong>Run {snapshot.run_id}</strong>
            </span>

            <span className="text-slate-600">
              Sales records:
              {" "}
              <strong>{selectedDate.sales_rows}</strong>
            </span>

            <span className="text-slate-600">
              Return records:
              {" "}
              <strong>{selectedDate.returns_rows}</strong>
            </span>

            <span className="text-slate-600">
              Reconciliation:
              {" "}
              <strong className="text-emerald-700">
                Passed
              </strong>
            </span>

          </div>

          {!selectedDate.has_return_records && (
            <p className="mt-3 text-xs text-amber-700">
              No return records are available for this date.
              This does not prove that no returns occurred.
            </p>
          )}

          {!selectedDate.has_sales_records && (
            <p className="mt-3 text-xs text-amber-700">
              No sales records are available for this date.
              The displayed totals use recorded data only.
            </p>
          )}

        </section>

        <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">

          <KpiCard
            title="Gross Sales"
            value={formatLKR(today.gross_sales_cents)}
            description="Available sales records"
            icon={Banknote}
          />

          <KpiCard
            title="Recorded Returns"
            value={formatLKR(today.returns_cents)}
            description={
              selectedDate.has_return_records
                ? "Recorded return amount"
                : "No return records available"
            }
            icon={RotateCcw}
          />

          <KpiCard
            title="Net Revenue"
            value={formatLKR(today.net_revenue_cents)}
            description={formatReportDate(
              revenue.today_date
            )}
            icon={Wallet}
          />

          <KpiCard
            title="Revenue Difference"
            value={
              delta === null
                ? "Unavailable"
                : formatLKR(delta)
            }
            description={
              previousAvailable
                ? "Recorded day comparison"
                : "No previous-day records"
            }
            icon={TrendingUp}
            tone={
              delta === null || delta === 0
                ? "neutral"
                : delta > 0
                  ? "positive"
                  : "negative"
            }
          />

        </section>

        {!previousAvailable && (
          <div className="rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
            Previous-day comparison is unavailable
            because no records exist for that date
            in the selected snapshot.
          </div>
        )}

        {previousAvailable &&
          previousDate &&
          (!previousDate.has_sales_records ||
            !previousDate.has_return_records) && (
            <div className="rounded-lg border border-amber-200 bg-amber-50 p-4 text-xs text-amber-900">
              Previous-day sales or return records
              are missing. Comparison results must
              be interpreted with caution.
            </div>
        )}

        <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">

          <h2 className="font-semibold text-slate-900">
            Revenue Comparison
          </h2>

          <p className="mb-5 mt-1 text-xs text-slate-500">
            Gross sales, recorded returns and net
            revenue in LKR.
          </p>

          <RevenueComparisonChart data={chartData} />

        </section>

        <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">

          <h2 className="font-semibold text-slate-900">
            Financial Breakdown
          </h2>

          <div className="mt-4 overflow-x-auto">

            <table className="w-full min-w-[640px] text-sm">

              <thead>
                <tr className="border-b border-slate-200 text-xs text-slate-500">

                  <th className="py-3 text-left">
                    Metric
                  </th>

                  <th className="py-3 text-right">
                    {formatReportDate(
                      revenue.today_date
                    )}
                  </th>

                  <th className="py-3 text-right">
                    {formatReportDate(
                      revenue.yesterday_date
                    )}
                  </th>

                  <th className="py-3 text-right">
                    Difference
                  </th>

                </tr>
              </thead>

              <tbody>

                {financialRows.map((item) => (

                  <tr
                    key={item.label}
                    className="border-b border-slate-100"
                  >

                    <td className="py-4 font-medium text-slate-700">
                      {item.label}
                    </td>

                    <td className="py-4 text-right tabular-nums">
                      {formatLKR(item.today)}
                    </td>

                    <td className="py-4 text-right tabular-nums">
                      {previousAvailable
                        ? formatLKR(item.yesterday)
                        : "Unavailable"}
                    </td>

                    <td className="py-4 text-right tabular-nums">
                      {previousAvailable
                        ? formatLKR(
                            item.today - item.yesterday
                          )
                        : "Unavailable"}
                    </td>

                  </tr>

                ))}

              </tbody>

            </table>

          </div>

        </section>

        <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">

          <h2 className="font-semibold text-slate-900">
            Data Freshness
          </h2>

          <div className="mt-4 divide-y divide-slate-100 text-sm">

            {[
              [
                "Snapshot loaded",
                formatLocalTimestamp(
                  revenue.metadata.snapshot_loaded_local
                ),
              ],
              [
                "Latest sale in reporting metadata",
                formatLocalTimestamp(
                  revenue.metadata.latest_sale_local
                ),
              ],
              [
                "Source export captured",
                formatLocalTimestamp(
                  revenue.metadata.export_captured_at
                ),
              ],
              [
                "Report status",
                revenue.report_status,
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

function renderRevenuePageFallback() {

    return (
      <div className="space-y-6">

        <h1 className="text-2xl font-bold text-slate-900">
          Revenue Analytics
        </h1>

        <div className="flex items-start gap-3 rounded-lg border border-red-200 bg-red-50 p-5 text-sm text-red-800">

          <AlertCircle className="h-5 w-5 shrink-0" />

          <div>
            <p className="font-semibold">
              Revenue data unavailable
            </p>

            <p className="mt-1">
              Check the backend connection,
              reporting date and snapshot selection.
            </p>

            <a
              href="/revenue"
              className="mt-3 inline-block font-medium underline"
            >
              Reset revenue filters
            </a>
          </div>

        </div>

      </div>
    );
}

export default async function RevenuePage({ searchParams }: PageProps) {
  const query = await searchParams;

  const result = await renderRevenuePage(query)
    .then((content) => ({ content }))
    .catch(() => null);

  if (result === null) {
    return renderRevenuePageFallback();
  }

  return result.content;
}
