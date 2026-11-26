import Link from "next/link";

import {
  Wallet,
  CalendarDays,
  TrendingUp,
  RotateCcw,
  ShieldAlert,
  Database,
  Server,
  ChartColumn,
  AlertCircle,
} from "lucide-react";

import { KpiCard } from "@/components/dashboard/kpi-card";

import { getOverviewRevenue } from "@/lib/api/revenue";

import { getHealth } from "@/lib/api/system";

import {
  formatLKR,
  formatReportDate,
  formatLocalTimestamp,
} from "@/lib/formatters";

export const dynamic = "force-dynamic";

export default async function OverviewPage() {

  const [revenueResult, healthResult] =
    await Promise.allSettled([
      getOverviewRevenue(),
      getHealth(),
    ]);

  const overview =
    revenueResult.status === "fulfilled"
      ? revenueResult.value
      : null;

  const health =
    healthResult.status === "fulfilled"
      ? healthResult.value
      : null;

  const revenue = overview?.revenue;
  const batch = overview?.batch;

  const delta = revenue?.total.delta_cents;

  return (
    <div className="mx-auto max-w-[1800px] space-y-6">

      <section className="flex flex-wrap items-start justify-between gap-4">

        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">
            Management Overview
          </h1>

          <p className="mt-1 text-sm text-slate-500">
            Monitor recorded revenue and reporting operations.
          </p>
        </div>

        <div className="rounded-lg border border-slate-200 bg-white px-4 py-3">

          <p className="text-xs text-slate-500">
            Reporting date
          </p>

          <p className="mt-1 text-sm font-semibold text-slate-900">
            {batch
              ? formatReportDate(batch.report_date)
              : "Unavailable"}
          </p>

          <p className="mt-1 text-xs text-slate-500">
            {batch
              ? `Snapshot Run ${batch.run_id}`
              : "No verified reporting context"}
          </p>

        </div>

      </section>

      <div className="flex items-start gap-3 rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">

        <ShieldAlert className="mt-0.5 h-5 w-5 shrink-0" />

        <div>
          <p className="font-semibold">
            Development Environment
          </p>

          <p className="mt-1 text-xs leading-relaxed">
            Reporting uses stored snapshots, not live SOP data.
            Source completeness is not established by reconciliation.
            Distribution and batch execution remain disabled.
          </p>

          <p className="mt-2 text-xs">
            {revenue?.source_completeness_verified
              ? "Source completeness marked verified by backend."
              : "Source completeness: Unverified"}
          </p>
        </div>

      </div>

      {!revenue && (
        <div className="flex items-center gap-3 rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-800">

          <AlertCircle className="h-5 w-5 shrink-0" />

          Revenue data could not be retrieved or validated.
          Check the backend and latest reporting batch.

        </div>
      )}

      <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">

        <KpiCard
          title="Reporting Day Net Revenue"
          value={revenue
            ? formatLKR(revenue.total.today_cents)
            : "Unavailable"}
          description={revenue
            ? formatReportDate(revenue.today_date)
            : "No verified revenue"}
          icon={Wallet}
        />

        <KpiCard
          title="Previous Day Net Revenue"
          value={revenue
            ? formatLKR(revenue.total.yesterday_cents)
            : "Unavailable"}
          description={revenue
            ? formatReportDate(revenue.yesterday_date)
            : "No verified revenue"}
          icon={CalendarDays}
        />

        <KpiCard
          title="Revenue Difference"
          value={delta !== undefined
            ? formatLKR(delta)
            : "Unavailable"}
          description="Recorded day minus previous day"
          icon={TrendingUp}
          tone={
            delta === undefined || delta === 0
              ? "neutral"
              : delta > 0
                ? "positive"
                : "negative"
          }
        />

        <KpiCard
          title="Reporting Day Returns"
          value={revenue
            ? formatLKR(revenue.today.total.returns_cents)
            : "Unavailable"}
          description="Recorded return amount"
          icon={RotateCcw}
        />

      </section>

      <div className="text-xs leading-relaxed text-slate-500">
        Comparison: available reporting-day records versus
        the full recorded previous day. This is not a
        same-hour comparison or a complete daily performance measure.
      </div>

      <section className="grid gap-5 xl:grid-cols-3">

        <article className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm xl:col-span-2">

          <div className="flex items-center justify-between">
            <h2 className="font-semibold text-slate-900">
              Revenue Breakdown
            </h2>

            <ChartColumn className="h-5 w-5 text-blue-600" />
          </div>

          <div className="mt-5 divide-y divide-slate-100">

            {[
              {
                label: "Gross sales",
                value: revenue?.today.total.gross_sales_cents,
              },
              {
                label: "Recorded returns",
                value: revenue?.today.total.returns_cents,
              },
              {
                label: "Net revenue",
                value: revenue?.today.total.net_revenue_cents,
              },
            ].map((item) => (
              <div
                key={item.label}
                className="flex flex-wrap justify-between gap-2 py-4 text-sm"
              >
                <span className="text-slate-600">
                  {item.label}
                </span>

                <span className="font-semibold tabular-nums text-slate-900">
                  {item.value !== undefined
                    ? formatLKR(item.value)
                    : "Unavailable"}
                </span>
              </div>
            ))}

          </div>

          <div className="mt-4 rounded-lg bg-slate-50 p-4 text-xs text-slate-600">
            {revenue
              ? "Financial reconciliation passed."
              : "Financial reconciliation unavailable."}
            {" "}
            Interactive brand comparison charts will be
            connected in the next analytics stage.
          </div>

        </article>

        <article className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">

          <h2 className="font-semibold text-slate-900">
            System Monitoring
          </h2>

          <div className="mt-5 divide-y divide-slate-100">

            <div className="flex items-center justify-between gap-2 py-4 text-sm">

              <span className="flex items-center gap-2 text-slate-600">
                <Server className="h-4 w-4" />
                FastAPI
              </span>

              <span className={
                health?.status === "healthy"
                  ? "font-medium text-emerald-700"
                  : "text-red-700"
              }>
                {health?.status === "healthy"
                  ? "Healthy"
                  : "Unavailable"}
              </span>

            </div>

            <div className="flex items-center justify-between gap-2 py-4 text-sm">

              <span className="flex items-center gap-2 text-slate-600">
                <Database className="h-4 w-4" />
                Report snapshot
              </span>

              <span className="font-medium text-slate-900">
                {batch
                  ? `Run ${batch.run_id}`
                  : "Unavailable"}
              </span>

            </div>

            <div className="flex justify-between gap-2 py-4 text-sm">
              <span className="text-slate-600">
                Distribution
              </span>

              <span className="font-medium text-amber-700">
                {health
                  ? health.distribution_enabled
                    ? "Review required"
                    : "Disabled"
                  : "Not verified"}
              </span>
            </div>

          </div>

          <Link
            href="/system"
            className="mt-4 inline-block text-sm font-medium text-blue-700 hover:underline"
          >
            View system details
          </Link>

        </article>

      </section>

      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">

        <h2 className="font-semibold text-slate-900">
          Data Freshness and Reporting Context
        </h2>

        <div className="mt-4 divide-y divide-slate-100 text-sm">

          {[
            {
              label: "Latest recorded sale",
              value: formatLocalTimestamp(
                revenue?.metadata.latest_sale_local ?? null
              ),
            },
            {
              label: "Latest recorded return date",
              value: revenue?.metadata.latest_return_date
                ? formatReportDate(
                    revenue.metadata.latest_return_date
                  )
                : "Unknown",
            },
            {
              label: "Snapshot loaded",
              value: formatLocalTimestamp(
                revenue?.metadata.snapshot_loaded_local ?? null
              ),
            },
            {
              label: "Source export captured",
              value: formatLocalTimestamp(
                revenue?.metadata.export_captured_at ?? null
              ),
            },
            {
              label: "Report status",
              value: revenue?.report_status ?? "Unavailable",
            },
            {
              label: "Business approval",
              value: revenue?.approval_status ?? "Unavailable",
            },
          ].map((item) => (
            <div
              key={item.label}
              className="flex flex-wrap justify-between gap-2 py-3"
            >
              <span className="text-slate-600">
                {item.label}
              </span>

              <span className="font-medium text-slate-900">
                {item.value}
              </span>
            </div>
          ))}

        </div>

      </section>

    </div>
  );
}
