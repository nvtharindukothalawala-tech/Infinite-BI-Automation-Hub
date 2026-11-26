import Link from "next/link";

import {
  LockKeyhole,
  Clock,
  ClipboardCheck,
  CheckCircle2,
  ShieldAlert,
  ShieldCheck,
  AlertCircle,
  MessageCircle,
  Bell,
  RefreshCw,
  FileImage,
} from "lucide-react";

import {
  KpiCard,
} from "@/components/dashboard/kpi-card";

import {
  DeliveryStatusIndicator,
} from "@/components/dashboard/delivery-status";

import {
  DeliveryHistoryTable,
} from "@/components/dashboard/delivery-history-table";

import {
  getDeliveryCenterData,
} from "@/lib/api/deliveries";

import {
  formatReportDate,
  formatLocalTimestamp,
} from "@/lib/formatters";

export const dynamic = "force-dynamic";

export default async function DeliveriesPage() {

  const result = await getDeliveryCenterData()
    .then((data) => ({ data }))
    .catch(() => null);

  if (!result) {
    return (
      <div className="space-y-6">

        <h1 className="text-2xl font-bold text-slate-900">
          Delivery Center
        </h1>

        <div className="flex items-start gap-3 rounded-lg border border-red-200 bg-red-50 p-5 text-sm text-red-800">

          <AlertCircle className="h-5 w-5 shrink-0" />

          <div>

            <p className="font-semibold">
              Delivery records unavailable
            </p>

            <p className="mt-1">
              Check the backend connection and delivery
              history validation.
            </p>

            <a
              href="/deliveries"
              className="mt-3 inline-block font-medium underline"
            >
              Reload Delivery Center
            </a>

          </div>

        </div>

      </div>
    );
  }

  const { history, latest, association } =
    result.data;

  const summary = history.summary;

  return (
    <div className="mx-auto max-w-[1800px] space-y-6">

      <section className="flex flex-wrap items-center justify-between gap-4">

        <div>

          <h1 className="text-2xl font-bold tracking-tight text-slate-900">
            Delivery Center
          </h1>

          <p className="mt-1 text-sm text-slate-500">
            Monitor report delivery records and
            local notification activity.
          </p>

        </div>

        <a
          href="/deliveries"
          className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-4 py-2.5 text-sm font-medium text-slate-700 hover:bg-slate-50"
        >
          <RefreshCw className="h-4 w-4" />
          Refresh Status
        </a>

      </section>

      <div className="flex items-start gap-3 rounded-lg border border-amber-200 bg-amber-50 p-5 text-sm text-amber-900">

        <ShieldAlert className="mt-0.5 h-5 w-5 shrink-0" />

        <div>

          <p className="font-semibold">
            Distribution Disabled
          </p>

          <p className="mt-1 text-xs leading-relaxed">
            This is a read-only development environment.
            WhatsApp preparation, manual confirmation
            and automatic sending are disabled.
            No delivery actions can be executed here.
          </p>

        </div>

      </div>

      <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">

        <KpiCard
          title="Blocked Deliveries"
          value={String(summary.blocked)}
          description="Distribution not permitted"
          icon={LockKeyhole}
          tone={summary.blocked > 0 ? "negative" : "neutral"}
        />

        <KpiCard
          title="Pending Deliveries"
          value={String(summary.pending)}
          description="Awaiting preparation"
          icon={Clock}
        />

        <KpiCard
          title="Prepared Deliveries"
          value={String(summary.prepared)}
          description="Recorded preparation"
          icon={ClipboardCheck}
        />

        <KpiCard
          title="Recorded Sent"
          value={String(summary.sent)}
          description="Recorded confirmations"
          icon={CheckCircle2}
        />

      </section>

      <div className="flex flex-wrap items-center gap-x-6 gap-y-2 rounded-lg border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-900">

        <ShieldCheck className="h-5 w-5" />

        <span>Delivery status reconciliation passed</span>

        <span>
          {history.total} registered delivery records
        </span>

      </div>

      <section className="grid gap-5 xl:grid-cols-3">

        <article className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm xl:col-span-2">

          <div className="flex flex-wrap items-center justify-between gap-3">

            <h2 className="font-semibold text-slate-900">
              Latest Registered Delivery
            </h2>

            {latest && (
              <DeliveryStatusIndicator
                status={latest.delivery_status}
              />
            )}

          </div>

          {latest ? (

            <>

              <div className="mt-5 grid gap-5 sm:grid-cols-2">

                {[
                  [
                    "Reporting date",
                    formatReportDate(latest.report_date),
                  ],
                  ["Snapshot", `Run ${latest.run_id}`],
                  ["Report status", latest.report_status],
                  [
                    "Notification",
                    latest.notification_status ?? "Not recorded",
                  ],
                  [
                    "Registered",
                    formatLocalTimestamp(latest.created_at_utc),
                  ],
                  [
                    "Last updated",
                    formatLocalTimestamp(latest.updated_at_utc),
                  ],
                  [
                    "Prepared",
                    latest.prepared_at_utc
                      ? formatLocalTimestamp(latest.prepared_at_utc)
                      : "Not recorded",
                  ],
                  [
                    "Sent",
                    latest.sent_at_utc
                      ? formatLocalTimestamp(latest.sent_at_utc)
                      : "Not recorded",
                  ],
                ].map(([label, value]) => (

                  <div key={label}>

                    <p className="text-xs text-slate-500">
                      {label}
                    </p>

                    <p className="mt-1 text-sm font-medium text-slate-900">
                      {value}
                    </p>

                  </div>

                ))}

              </div>

              <div className="mt-5 rounded-lg border border-slate-200 bg-slate-50 p-4">

                <div className="flex items-center gap-2">

                  <FileImage className="h-5 w-5 text-slate-500" />

                  <p className="text-sm font-medium text-slate-900">
                    Associated Archived Report
                  </p>

                </div>

                <p className="mt-2 break-all text-xs text-slate-600">
                  {latest.filename}
                </p>

                {association === "MATCHED" ? (

                  <>

                    <p className="mt-3 text-xs font-medium text-emerald-700">
                      Snapshot, batch and checksum match
                      the latest report archive for this date.
                    </p>

                    <Link
                      href={`/reports?report_date=${encodeURIComponent(latest.report_date)}`}
                      className="mt-3 inline-block text-sm font-medium text-blue-700 underline"
                    >
                      Open Report Center
                    </Link>

                  </>

                ) : (

                  <p className="mt-3 text-xs text-amber-800">
                    {association === "DIFFERENT"
                      ? "The latest archive differs from this delivery record. Historical report identity must not be assumed."
                      : "The associated report archive could not be verified."}
                  </p>

                )}

              </div>

            </>

          ) : (

            <p className="py-10 text-center text-sm text-slate-500">
              No delivery records have been registered.
            </p>

          )}

        </article>

        <div className="space-y-5">

          <article className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">

            <MessageCircle className="h-8 w-8 text-emerald-700" />

            <h2 className="mt-3 font-semibold text-slate-900">
              WhatsApp Delivery
            </h2>

            <p className="mt-2 text-xs leading-relaxed text-slate-500">
              Operational delivery requires company
              authorization and verified reporting data.
            </p>

            <div className="mt-5 space-y-3">

              <button
                type="button"
                disabled
                className="flex w-full cursor-not-allowed items-center justify-center gap-2 rounded-lg bg-slate-100 px-4 py-3 text-sm font-medium text-slate-400"
              >
                <LockKeyhole className="h-4 w-4" />
                Prepare Delivery
              </button>

              <button
                type="button"
                disabled
                className="flex w-full cursor-not-allowed items-center justify-center gap-2 rounded-lg bg-slate-100 px-4 py-3 text-sm font-medium text-slate-400"
              >
                <LockKeyhole className="h-4 w-4" />
                Confirm Delivery
              </button>

            </div>

            <p className="mt-4 text-xs font-medium text-amber-700">
              Delivery actions are disabled.
            </p>

          </article>

          <article className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">

            <div className="flex items-center gap-2">

              <Bell className="h-5 w-5 text-slate-500" />

              <h2 className="font-semibold text-slate-900">
                Notification Status
              </h2>

            </div>

            <p className="mt-4 text-xl font-bold text-slate-900">
              {latest?.notification_status ?? "Not recorded"}
            </p>

            <p className="mt-2 text-xs leading-relaxed text-slate-500">
              This is the recorded local notification
              status. LAUNCHED does not confirm that
              a notification was seen or that a WhatsApp
              message was sent.
            </p>

          </article>

        </div>

      </section>

      <DeliveryHistoryTable
        records={history.deliveries}
      />

      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">

        <h2 className="font-semibold text-slate-900">
          Operational Safety Controls
        </h2>

        <div className="mt-4 divide-y divide-slate-100">

          {[
            "Report distribution",
            "Delivery preparation",
            "Delivery confirmation",
            "Automatic WhatsApp sending",
          ].map((label) => (

            <div
              key={label}
              className="flex items-center justify-between gap-3 py-3 text-sm"
            >

              <span className="text-slate-600">
                {label}
              </span>

              <span className="inline-flex items-center gap-2 font-medium text-amber-700">

                <LockKeyhole className="h-4 w-4" />

                Disabled

              </span>

            </div>

          ))}

        </div>

      </section>

    </div>
  );
}
