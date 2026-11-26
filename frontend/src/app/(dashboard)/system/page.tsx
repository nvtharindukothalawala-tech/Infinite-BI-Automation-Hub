import Link from "next/link";

import {
  Activity,
  Database,
  Layers,
  Server,
  ShieldCheck,
  ShieldAlert,
  RefreshCw,
  CheckCircle2,
  AlertCircle,
  LockKeyhole,
  FolderOpen,
  FileImage,
  Workflow,
  MessageCircle,
} from "lucide-react";

import {
  KpiCard,
} from "@/components/dashboard/kpi-card";

import {
  SnapshotHistory,
} from "@/components/dashboard/snapshot-history";

import {
  getSystemMonitoringData,
} from "@/lib/api/monitoring";

import {
  formatLocalTimestamp,
  formatReportDate,
} from "@/lib/formatters";

export const dynamic = "force-dynamic";

function ResourceStatus({
  label,
  available,
}: {
  label: string;
  available: boolean | null;
}) {

  return (
    <div className="flex items-center justify-between gap-3 py-3 text-sm">

      <span className="text-slate-600">
        {label}
      </span>

      <span className={`inline-flex items-center gap-2 text-xs font-medium ${
        available === true
          ? "text-emerald-700"
          : available === false
            ? "text-red-700"
            : "text-slate-500"
      }`}>

        {available === true
          ? <CheckCircle2 className="h-4 w-4" />
          : <AlertCircle className="h-4 w-4" />}

        {available === true
          ? "Available"
          : available === false
            ? "Unavailable"
            : "Unknown"}

      </span>

    </div>
  );
}

export default async function SystemPage() {

  const result = await getSystemMonitoringData()
    .then((data) => ({ data }))
    .catch(() => null);

  if (!result) {

    return (
      <div className="space-y-5">

        <h1 className="text-2xl font-bold">
          System Monitoring
        </h1>

        <div className="rounded-lg border border-red-200 bg-red-50 p-5 text-sm text-red-800">

          System monitoring information is unavailable.

          <p className="mt-2">
            Check the backend connection and retry.
          </p>

          <a
            href="/system"
            className="mt-3 inline-block font-medium underline"
          >
            Reload System Monitoring
          </a>

        </div>

      </div>
    );
  }

  const {
    health,
    infrastructure,
    snapshots,
    latest,
    snapshotIssue,
    readiness,
    batches,
    deliveries,
    safetyVerified,
    availableSections,
  } = result.data;

  const backendHealthy =
    health?.status === "healthy";

  const databaseAvailable =
    infrastructure?.database.available ?? null;

  return (
    <div className="mx-auto max-w-[1800px] space-y-6">

      <section className="flex flex-wrap items-center justify-between gap-4">

        <div>

          <h1 className="text-2xl font-bold tracking-tight text-slate-900">
            System Monitoring
          </h1>

          <p className="mt-1 text-sm text-slate-500">
            Backend health, infrastructure diagnostics
            and operational safety monitoring.
          </p>

        </div>

        <a
          href="/system"
          className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-4 py-2.5 text-sm font-medium text-slate-700 hover:bg-slate-50"
        >
          <RefreshCw className="h-4 w-4" />
          Refresh Status
        </a>

      </section>

      <div className="flex items-start gap-3 rounded-lg border border-amber-200 bg-amber-50 p-5 text-sm text-amber-900">

        <ShieldAlert className="h-5 w-5 shrink-0" />

        <div>

          <p className="font-semibold">
            Development Environment
          </p>

          <p className="mt-1 text-xs leading-relaxed">
            System monitoring is read-only.
            Batch execution and report distribution
            are not authorized.
            Infrastructure availability does not establish
            source completeness or production readiness.
          </p>

        </div>

      </div>

      {(
        availableSections < 6 ||
        !backendHealthy ||
        snapshotIssue !== null ||
        !safetyVerified
      ) && (

        <div className="flex items-start gap-3 rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">

          <AlertCircle className="h-5 w-5 shrink-0" />

          <p>
            Some system checks require attention.
            {availableSections} of 6 monitoring sections
            {" "}returned validated information.
            Unavailable information must not be
            interpreted as a successful health check.
          </p>

        </div>

      )}

      <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">

        <KpiCard
          title="Backend Health"
          value={
            health
              ? backendHealthy
                ? "Healthy"
                : "Needs Review"
              : "Unavailable"
          }
          description={
            health
              ? `API version ${health.version}`
              : "Health endpoint unavailable"
          }
          icon={Activity}
          tone={backendHealthy ? "positive" : "neutral"}
        />

        <KpiCard
          title="Analytics Database"
          value={
            databaseAvailable === null
              ? "Unknown"
              : databaseAvailable
                ? "Available"
                : "Unavailable"
          }
          description="Infrastructure availability"
          icon={Database}
          tone={
            databaseAvailable === true
              ? "positive"
              : databaseAvailable === false
                ? "negative"
                : "neutral"
          }
        />

        <KpiCard
          title="Database Snapshots"
          value={
            snapshots
              ? String(snapshots.total)
              : "Unavailable"
          }
          description="Recorded data snapshots"
          icon={Layers}
        />

        <KpiCard
          title="Environment"
          value={health?.environment ?? "Unknown"}
          description={health?.timezone ?? "Timezone unavailable"}
          icon={Server}
        />

      </section>

      <section className="grid gap-5 xl:grid-cols-2">

        <article className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">

          <div className="flex items-center gap-2">

            <Server className="h-5 w-5 text-slate-500" />

            <h2 className="font-semibold text-slate-900">
              Infrastructure Diagnostics
            </h2>

          </div>

          <p className="mt-1 text-xs text-slate-500">
            Availability reported by the backend.
          </p>

          <div className="mt-4 divide-y divide-slate-100">

            <ResourceStatus
              label="Analytics database"
              available={infrastructure?.database.available ?? null}
            />

            <ResourceStatus
              label="Delivery database"
              available={infrastructure?.delivery_database.available ?? null}
            />

            <ResourceStatus
              label="Incoming directory"
              available={infrastructure?.directories.incoming ?? null}
            />

            <ResourceStatus
              label="Archive directory"
              available={infrastructure?.directories.archive ?? null}
            />

            <ResourceStatus
              label="Report output directory"
              available={infrastructure?.directories.reports ?? null}
            />

            <ResourceStatus
              label="Image output directory"
              available={infrastructure?.directories.images ?? null}
            />

            <ResourceStatus
              label="Logs directory"
              available={infrastructure?.directories.logs ?? null}
            />

          </div>

          <p className="mt-4 text-xs text-slate-500">
            Last infrastructure check:
            {" "}
            {formatLocalTimestamp(
              infrastructure?.timestamp ?? null
            )}
          </p>

        </article>

        <article className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">

          <div className="flex items-center gap-2">

            <Database className="h-5 w-5 text-slate-500" />

            <h2 className="font-semibold text-slate-900">
              Latest Database Snapshot
            </h2>

          </div>

          {latest ? (

            <>

              <p className="mt-4 text-lg font-bold">
                Run {latest.run_id}
              </p>

              <div className="mt-4 grid grid-cols-2 gap-4">

                <div className="rounded-lg bg-slate-50 p-4">

                  <p className="text-xs text-slate-500">
                    Sales records
                  </p>

                  <p className="mt-2 text-2xl font-bold tabular-nums">
                    {latest.sales_row_count.toLocaleString("en-US")}
                  </p>

                </div>

                <div className="rounded-lg bg-slate-50 p-4">

                  <p className="text-xs text-slate-500">
                    Return records
                  </p>

                  <p className="mt-2 text-2xl font-bold tabular-nums">
                    {latest.returns_row_count.toLocaleString("en-US")}
                  </p>

                </div>

              </div>

              <div className="mt-5 space-y-2 text-sm">

                <p className="text-slate-500">
                  Snapshot loaded
                </p>

                <p className="font-medium">
                  {formatLocalTimestamp(latest.loaded_at_utc)}
                </p>

                <p className="mt-3 text-xs font-medium text-emerald-700">
                  Latest snapshot matches recorded history.
                </p>

              </div>

              <Link
                href={`/revenue?run_id=${latest.run_id}`}
                className="mt-5 inline-block text-sm font-medium text-blue-700 underline"
              >
                Open Revenue Analytics
              </Link>

            </>

          ) : (

            <p className="mt-5 rounded-lg bg-amber-50 p-4 text-sm text-amber-800">
              {snapshotIssue ?? "Latest snapshot unavailable."}
            </p>

          )}

          <p className="mt-5 text-xs leading-relaxed text-amber-700">
            Snapshot availability does not establish
            source completeness.
          </p>

        </article>

      </section>

      <section className="grid gap-5 md:grid-cols-2 xl:grid-cols-4">

        <article className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">

          <FolderOpen className="h-6 w-6 text-slate-500" />

          <h2 className="mt-3 text-sm font-semibold">
            Incoming Files
          </h2>

          <p className="mt-3 text-2xl font-bold">
            {infrastructure?.directories.incoming
              ? infrastructure.incoming.file_count
              : "Unknown"}
          </p>

          <p className="mt-2 text-xs text-slate-500">
            Count reported by infrastructure check
          </p>

        </article>

        <article className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">

          <FileImage className="h-6 w-6 text-slate-500" />

          <h2 className="mt-3 text-sm font-semibold">
            Output Report Images
          </h2>

          <p className="mt-3 text-2xl font-bold">
            {infrastructure?.directories.images
              ? infrastructure.reports.image_count
              : "Unknown"}
          </p>

          <Link
            href="/reports"
            className="mt-3 inline-block text-xs font-medium text-blue-700 underline"
          >
            Open Report Center
          </Link>

        </article>

        <article className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">

          <Workflow className="h-6 w-6 text-slate-500" />

          <h2 className="mt-3 text-sm font-semibold">
            Pipeline Readiness
          </h2>

          <p className="mt-3 break-words text-lg font-bold">
            {readiness?.readiness_status ?? "Unknown"}
          </p>

          <p className="mt-2 text-xs text-slate-500">
            {readiness
              ? formatReportDate(readiness.report_date)
              : "Readiness date unavailable"}
          </p>

          <Link
            href="/batches"
            className="mt-3 inline-block text-xs font-medium text-blue-700 underline"
          >
            Open Batch Management
          </Link>

        </article>

        <article className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">

          <MessageCircle className="h-6 w-6 text-slate-500" />

          <h2 className="mt-3 text-sm font-semibold">
            Blocked Deliveries
          </h2>

          <p className="mt-3 text-2xl font-bold">
            {deliveries?.summary.blocked ?? "Unknown"}
          </p>

          <Link
            href="/deliveries"
            className="mt-3 inline-block text-xs font-medium text-blue-700 underline"
          >
            Open Delivery Center
          </Link>

        </article>

      </section>

      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">

        <h2 className="font-semibold text-slate-900">
          Processing Archive Diagnostics
        </h2>

        <div className="mt-4 grid gap-4 sm:grid-cols-3">

          {[
            ["Readable batches", batches?.total ?? "Unknown"],
            [
              "Completed batches",
              batches
                ? batches.status_counts.COMPLETED ?? 0
                : "Unknown",
            ],
            [
              "Unreadable manifests",
              batches?.unreadable_manifest_count ?? "Unknown",
            ],
          ].map(([label, value]) => (

            <div
              key={label}
              className="rounded-lg border border-slate-200 bg-slate-50 p-4"
            >

              <p className="text-xs text-slate-500">
                {label}
              </p>

              <p className="mt-2 text-xl font-bold tabular-nums">
                {value}
              </p>

            </div>

          ))}

        </div>

        {batches && batches.unreadable_manifest_count > 0 && (

          <p className="mt-4 text-sm text-amber-700">
            Archive history may be incomplete.
            Manual manifest review is required.
          </p>

        )}

      </section>

      {snapshots ? (

        <SnapshotHistory
          records={snapshots.snapshots}
        />

      ) : (

        <div className="rounded-lg border border-amber-200 bg-amber-50 p-5 text-sm text-amber-900">
          Snapshot history is unavailable.
        </div>

      )}

      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">

        <div className="flex items-center gap-2">

          <ShieldCheck className="h-5 w-5 text-slate-500" />

          <h2 className="font-semibold text-slate-900">
            Operational Safety Controls
          </h2>

        </div>

        <div className="mt-4 divide-y divide-slate-100">

          {[
            "Batch execution",
            "Report distribution",
            "WhatsApp delivery preparation",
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

                Disabled in dashboard

              </span>

            </div>

          ))}

        </div>

        <p className={`mt-4 text-xs font-medium ${
          safetyVerified
            ? "text-emerald-700"
            : "text-amber-700"
        }`}>
          {safetyVerified
            ? "Backend safety flags reconciled successfully."
            : "Backend safety flags could not be fully verified. All dashboard actions remain disabled."}
        </p>

      </section>

      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">

        <h2 className="font-semibold text-slate-900">
          Backend Information
        </h2>

        <div className="mt-4 divide-y divide-slate-100 text-sm">

          {[
            ["Service", health?.service ?? "Unknown"],
            ["API version", health?.version ?? "Unknown"],
            ["Environment", health?.environment ?? "Unknown"],
            ["Timezone", health?.timezone ?? "Unknown"],
            [
              "Last health response",
              formatLocalTimestamp(health?.timestamp ?? null),
            ],
          ].map(([label, value]) => (

            <div
              key={label}
              className="flex flex-wrap justify-between gap-3 py-3"
            >

              <span className="text-slate-500">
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
