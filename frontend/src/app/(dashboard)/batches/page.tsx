import Link from "next/link";

import {
  Layers,
  CheckCircle2,
  FolderInput,
  Activity,
  ShieldAlert,
  ShieldCheck,
  AlertCircle,
  LockKeyhole,
  RefreshCw,
  Database,
  FileCheck,
} from "lucide-react";

import {
  KpiCard,
} from "@/components/dashboard/kpi-card";

import {
  BatchHistoryTable,
  BatchStatusIndicator,
} from "@/components/dashboard/batch-history-table";

import {
  getBatchManagementData,
} from "@/lib/api/batches";

import {
  formatReportDate,
  formatLocalTimestamp,
} from "@/lib/formatters";

export const dynamic = "force-dynamic";

export default async function BatchesPage() {

  const result = await getBatchManagementData()
    .then((data) => ({ data }))
    .catch(() => null);

  if (!result) {
    return (
      <div className="space-y-6">

        <h1 className="text-2xl font-bold text-slate-900">
          Batch Management
        </h1>

        <div className="rounded-lg border border-red-200 bg-red-50 p-5 text-sm text-red-800">

          <p className="font-semibold">
            Batch monitoring unavailable
          </p>

          <p className="mt-2">
            Check the backend connection and archive validation.
          </p>

          <Link
            href="/batches"
            className="mt-3 inline-block font-medium underline"
          >
            Reload Batch Management
          </Link>

        </div>

      </div>
    );
  }

  const {
    readiness,
    history,
    latest,
    latestIssue,
    snapshotAssociation,
    reportAssociation,
  } = result.data;

  const completed =
    history?.status_counts.COMPLETED ?? 0;

  return (
    <div className="mx-auto max-w-[1800px] space-y-6">

      <section className="flex flex-wrap items-center justify-between gap-4">

        <div>

          <h1 className="text-2xl font-bold tracking-tight text-slate-900">
            Batch Management
          </h1>

          <p className="mt-1 text-sm text-slate-500">
            Monitor reporting pipeline readiness,
            database snapshots and archived processing events.
          </p>

        </div>

        <a
          href="/batches"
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
            Batch Execution Disabled
          </p>

          <p className="mt-1 text-xs leading-relaxed">
            This dashboard provides read-only monitoring.
            Incoming files cannot be processed, moved,
            confirmed or distributed from this interface.
            Source completeness remains unverified.
          </p>

        </div>

      </div>

      <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">

        <KpiCard
          title="Archived Batches"
          value={history
            ? String(history.total)
            : "Unavailable"}
          description="Readable processing records"
          icon={Layers}
        />

        <KpiCard
          title="Completed Batches"
          value={history
            ? String(completed)
            : "Unavailable"}
          description="Recorded completion status"
          icon={CheckCircle2}
          tone="neutral"
        />

        <KpiCard
          title="Incoming Files"
          value={readiness
            ? String(readiness.incoming_file_count)
            : "Unavailable"}
          description="Files detected by readiness check"
          icon={FolderInput}
        />

        <KpiCard
          title="Pipeline Readiness"
          value={readiness?.readiness_status ?? "Unavailable"}
          description={readiness?.ready
            ? "Readiness requirements satisfied"
            : "Pipeline not confirmed ready"}
          icon={Activity}
          tone={readiness?.ready ? "positive" : "neutral"}
        />

      </section>

      <section className="grid gap-5 xl:grid-cols-3">

        <article className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm xl:col-span-2">

          <h2 className="font-semibold text-slate-900">
            Current Pipeline Readiness
          </h2>

          {readiness ? (

            <>

              <div className="mt-4 flex flex-wrap gap-x-6 gap-y-2 text-xs text-slate-500">

                <span>
                  Readiness date:
                  {" "}
                  {formatReportDate(readiness.report_date)}
                </span>

                <span>
                  Checked:
                  {" "}
                  {formatLocalTimestamp(readiness.checked_at)}
                </span>

              </div>

              <div className="mt-5 rounded-lg border border-slate-200 bg-slate-50 p-4">

                <p className="text-sm font-semibold">
                  {readiness.readiness_status}
                </p>

                <p className="mt-1 text-xs text-slate-600">
                  {readiness.message}
                </p>

              </div>

              <div className="mt-4 divide-y divide-slate-100 text-sm">

                {[
                  [
                    "Incoming files",
                    String(readiness.incoming_file_count),
                  ],
                  [
                    "Confirmation present",
                    readiness.confirmation_present
                      ? "Yes"
                      : "No",
                  ],
                  [
                    "Processing lock present",
                    readiness.processing_lock_present
                      ? "Yes"
                      : "No",
                  ],
                  [
                    "Ready for processing",
                    readiness.ready
                      ? "Yes"
                      : "No",
                  ],
                  ["Batch execution", "Disabled"],
                  ["Report distribution", "Disabled"],
                ].map(([label, value]) => (

                  <div
                    key={label}
                    className="flex items-center justify-between gap-3 py-3"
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

            </>

          ) : (

            <div className="mt-4 rounded-lg bg-amber-50 p-4 text-sm text-amber-800">
              Pipeline readiness information is unavailable.
              Do not assume incoming files are absent or ready.
            </div>

          )}

        </article>

        <article className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">

          <LockKeyhole className="h-8 w-8 text-slate-500" />

          <h2 className="mt-3 font-semibold text-slate-900">
            Batch Execution Controls
          </h2>

          <p className="mt-2 text-xs leading-relaxed text-slate-500">
            Processing must remain within the approved
            local workflow. Dashboard execution is disabled
            even when incoming data is ready.
          </p>

          <button
            type="button"
            disabled
            className="mt-5 flex w-full cursor-not-allowed items-center justify-center gap-2 rounded-lg bg-slate-100 px-4 py-3 text-sm font-medium text-slate-400"
          >
            <LockKeyhole className="h-4 w-4" />
            Run Batch
          </button>

          <p className="mt-4 text-xs text-amber-700">
            No processing actions are available.
          </p>

        </article>

      </section>

      {history && history.unreadable_manifest_count > 0 && (

        <div className="flex items-start gap-3 rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">

          <AlertCircle className="h-5 w-5 shrink-0" />

          <p>
            {history.unreadable_manifest_count}
            {" "}unreadable archive manifests require review.
            Batch history may be incomplete.
          </p>

        </div>

      )}

      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">

        <div className="flex flex-wrap items-center justify-between gap-3">

          <h2 className="font-semibold text-slate-900">
            Latest Recorded Batch
          </h2>

          {latest && (
            <BatchStatusIndicator status={latest.status} />
          )}

        </div>

        {latest ? (

          <>

            <div className="mt-5 grid gap-4 sm:grid-cols-2 xl:grid-cols-3">

              {[
                [
                  "Sales records",
                  latest.sales_rows?.toLocaleString("en-US") ?? "Unavailable",
                ],
                [
                  "Return records",
                  latest.returns_rows?.toLocaleString("en-US") ?? "Unavailable",
                ],
                [
                  "Generated reports",
                  String(latest.report_count),
                ],
              ].map(([label, value]) => (

                <div
                  key={label}
                  className="rounded-lg border border-slate-200 bg-slate-50 p-4"
                >

                  <p className="text-xs text-slate-500">
                    {label}
                  </p>

                  <p className="mt-2 text-2xl font-bold text-slate-900 tabular-nums">
                    {value}
                  </p>

                </div>

              ))}

            </div>

            <div className="mt-5 grid gap-5 sm:grid-cols-2 xl:grid-cols-3">

              {[
                ["Batch ID", latest.batch_id],
                [
                  "Reporting date",
                  formatReportDate(latest.report_date),
                ],
                [
                  "Snapshot",
                  latest.run_id === null
                    ? "Unavailable"
                    : `Run ${latest.run_id}`,
                ],
                [
                  "Database status",
                  latest.database_status ?? "Unavailable",
                ],
                [
                  "Started",
                  formatLocalTimestamp(latest.started_at_utc),
                ],
                [
                  "Completed",
                  formatLocalTimestamp(latest.completed_at_utc),
                ],
                [
                  "Incoming cleanup",
                  latest.incoming_cleanup ?? "Unavailable",
                ],
                [
                  "Report status",
                  latest.report_status ?? "Unavailable",
                ],
                [
                  "Source completeness",
                  latest.source_completeness_verified
                    ? "Marked verified"
                    : "Unverified",
                ],
              ].map(([label, value]) => (

                <div key={label} className="min-w-0">

                  <p className="text-xs text-slate-500">
                    {label}
                  </p>

                  <p className="mt-1 break-all text-sm font-medium text-slate-900">
                    {value}
                  </p>

                </div>

              ))}

            </div>

          </>

        ) : (

          <div className="mt-4 rounded-lg bg-amber-50 p-4 text-sm text-amber-800">
            {latestIssue ?? "No verified latest batch available."}
          </div>

        )}

      </section>

      {latest && (

        <section className="grid gap-5 md:grid-cols-2">

          <article className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">

            <Database className="h-7 w-7 text-slate-500" />

            <h2 className="mt-3 font-semibold">
              Database Snapshot Association
            </h2>

            <p className={`mt-3 text-sm font-semibold ${
              snapshotAssociation === "MATCHED"
                ? "text-emerald-700"
                : "text-amber-700"
            }`}>
              {snapshotAssociation}
            </p>

            <p className="mt-2 text-xs text-slate-500">
              {snapshotAssociation === "MATCHED"
                ? "Snapshot identity and both transaction row counts match."
                : "Snapshot identity or row counts could not be fully reconciled."}
            </p>

          </article>

          <article className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">

            <FileCheck className="h-7 w-7 text-slate-500" />

            <h2 className="mt-3 font-semibold">
              Report Archive Association
            </h2>

            <p className={`mt-3 text-sm font-semibold ${
              reportAssociation === "MATCHED"
                ? "text-emerald-700"
                : "text-amber-700"
            }`}>
              {reportAssociation}
            </p>

            <p className="mt-2 text-xs text-slate-500">
              {reportAssociation === "MATCHED"
                ? "Latest report archive matches the batch and snapshot."
                : "The latest report archive could not be matched to this batch."}
            </p>

            {reportAssociation === "MATCHED" && (

              <Link
                href={`/reports?report_date=${encodeURIComponent(latest.report_date)}`}
                className="mt-4 inline-block text-sm font-medium text-blue-700 underline"
              >
                Open Report Center
              </Link>

            )}

          </article>

        </section>

      )}

      {history ? (

        <>

          <div className="flex flex-wrap items-center gap-x-6 gap-y-2 rounded-lg border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-900">

            <ShieldCheck className="h-5 w-5" />

            <span>Readable batch records reconciled</span>

            <span>
              {history.total} archived records
            </span>

            <span>
              {history.unreadable_manifest_count}
              {" "}unreadable manifests
            </span>

          </div>

          <BatchHistoryTable
            records={history.batches}
          />

        </>

      ) : (

        <div className="rounded-lg border border-amber-200 bg-amber-50 p-5 text-sm text-amber-900">
          Batch history unavailable. Historical counts
          cannot be confirmed.
        </div>

      )}

    </div>
  );
}
