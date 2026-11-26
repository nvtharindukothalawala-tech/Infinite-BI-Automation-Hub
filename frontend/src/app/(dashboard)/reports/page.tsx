import type { ReportMetadata } from "@/lib/schemas/reports";

import Link from "next/link";

import {
  ShieldAlert,
  ShieldCheck,
  FileSpreadsheet,
  Download,
  AlertCircle,
  CalendarDays,
  LockKeyhole,
} from "lucide-react";

import {
  getArchivedReportDates,
  getReportMetadata,
} from "@/lib/api/reports";

import {
  ReportViewer,
} from "@/components/dashboard/report-viewer";

import {
  formatReportDate,
  formatLocalTimestamp,
} from "@/lib/formatters";

export const dynamic = "force-dynamic";

type PageProps = {
  searchParams: Promise<{
    report_date?: string | string[];
  }>;
};

async function renderReportsPage(query: Awaited<PageProps["searchParams"]>) {

    const archive = await getArchivedReportDates();

    const selectedDate =
      typeof query.report_date === "string"
        ? query.report_date
        : archive.dates[0] ?? "";

    const validDate =
      archive.dates.includes(selectedDate);

    let report: ReportMetadata | null = null;

    if (validDate) {
      try {
        report = await getReportMetadata(
          selectedDate
        );
      } catch {
        report = null;
      }
    }

    function fileUrl(
      kind: "image" | "png" | "formula" | "values"
    ) {
      const params = new URLSearchParams({
        report_date: report?.report_date ?? "",
        batch_id: report?.batch_id ?? "",
        kind,
      });

      return `/api/report-files?${params.toString()}`;
    }

    return (
      <div className="mx-auto max-w-[1800px] space-y-6">

        <section>
          <h1 className="text-2xl font-bold text-slate-900">
            Report Center
          </h1>

          <p className="mt-1 text-sm text-slate-500">
            View archived sales reports and download
            verified Excel workbooks.
          </p>
        </section>

        <div className="flex items-start gap-3 rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">

          <ShieldAlert className="mt-0.5 h-5 w-5 shrink-0" />

          <div>
            <p className="font-semibold">
              Development Only
            </p>

            <p className="mt-1 text-xs leading-relaxed">
              These reports are for internal development
              and verification. Source completeness remains
              unverified. Downloading a report does not
              authorize its distribution.
            </p>
          </div>

        </div>

        <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">

          <form
            action="/reports"
            method="GET"
            className="flex flex-wrap items-end gap-4"
          >

            <div className="min-w-[220px] flex-1 space-y-2">

              <label
                htmlFor="archived-date"
                className="flex items-center gap-2 text-xs font-medium text-slate-600"
              >
                <CalendarDays className="h-4 w-4" />
                Archived Reporting Date
              </label>

              <select
                id="archived-date"
                name="report_date"
                defaultValue={
                  validDate ? selectedDate : ""
                }
                disabled={archive.dates.length === 0}
                className="h-10 w-full rounded-lg border border-slate-200 bg-white px-3 text-sm"
              >

                {!validDate && (
                  <option value="">
                    Select an available date
                  </option>
                )}

                {archive.dates.map((date) => (
                  <option key={date} value={date}>
                    {formatReportDate(date)}
                  </option>
                ))}

              </select>

            </div>

            <button
              type="submit"
              disabled={archive.dates.length === 0}
              className="h-10 rounded-lg bg-blue-700 px-6 text-sm font-medium text-white hover:bg-blue-800 disabled:opacity-50"
            >
              Load Report
            </button>

          </form>

          <p className="mt-3 text-xs text-slate-500">
            {archive.dates.length} archived reporting dates
            {" / "}
            {archive.batchCount} archived batches
          </p>

        </section>

        {!report ? (

          <div className="flex items-start gap-3 rounded-lg border border-amber-200 bg-amber-50 p-5 text-sm text-amber-900">

            <AlertCircle className="h-5 w-5 shrink-0" />

            <div>
              <p className="font-semibold">
                Verified report unavailable
              </p>

              <p className="mt-1 text-xs">
                Select another archived date or review
                the latest batch status. An invalid or
                failed report will not be displayed.
              </p>
            </div>

          </div>

        ) : (

          <>

            <div className="flex flex-wrap items-center gap-x-6 gap-y-2 rounded-lg border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-900">

              <ShieldCheck className="h-5 w-5" />

              <span>Archive integrity verified</span>

              <span>
                Snapshot Run {report.run_id}
              </span>

              <span>
                {formatReportDate(report.report_date)}
              </span>

            </div>

            <section className="grid gap-5 xl:grid-cols-3">

              <div className="min-w-0 xl:col-span-2">

                <ReportViewer
                  key={report.batch_id}
                  previewUrl={fileUrl("image")}
                  downloadUrl={fileUrl("png")}
                  width={report.width}
                  height={report.height}
                />

              </div>

              <div className="min-w-0 space-y-5">

                <article className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">

                  <h2 className="font-semibold text-slate-900">
                    Download Reports
                  </h2>

                  <div className="mt-5 space-y-4">

                    {[
                      {
                        kind: "formula" as const,
                        title: "Excel Formula Workbook",
                        description:
                          "Workbook with Excel formulas.",
                      },
                      {
                        kind: "values" as const,
                        title: "Excel Values Workbook",
                        description:
                          "Calculated values without formulas.",
                      },
                    ].map((item) => (

                      <div
                        key={item.kind}
                        className="rounded-lg border border-slate-200 p-4"
                      >

                        <FileSpreadsheet className="h-7 w-7 text-emerald-700" />

                        <h3 className="mt-3 text-sm font-semibold text-slate-900">
                          {item.title}
                        </h3>

                        <p className="mt-1 text-xs text-slate-500">
                          {item.description}
                        </p>

                        <a
                          href={fileUrl(item.kind)}
                          download
                          className="mt-4 flex items-center justify-center gap-2 rounded-lg bg-blue-700 px-4 py-2.5 text-sm font-medium text-white hover:bg-blue-800"
                        >
                          <Download className="h-4 w-4" />
                          Download XLSX
                        </a>

                      </div>

                    ))}

                  </div>

                </article>

                <article className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">

                  <h2 className="font-semibold text-slate-900">
                    Report Details
                  </h2>

                  <div className="mt-4 divide-y divide-slate-100 text-xs">

                    {[
                      [
                        "Reporting date",
                        formatReportDate(
                          report.report_date
                        ),
                      ],
                      [
                        "Snapshot",
                        `Run ${report.run_id}`,
                      ],
                      [
                        "Batch ID",
                        report.batch_id,
                      ],
                      [
                        "Batch completed",
                        formatLocalTimestamp(
                          report.completed_at_utc
                        ),
                      ],
                      [
                        "PNG size",
                        `${(report.size_bytes / 1024).toFixed(1)} KB`,
                      ],
                      [
                        "Batch confirmed",
                        report.batch_confirmed
                          ? "Yes"
                          : "No",
                      ],
                      [
                        "Source completeness",
                        report.source_completeness_verified
                          ? "Marked verified"
                          : "Unverified",
                      ],
                      [
                        "Source export captured",
                        formatLocalTimestamp(
                          report.export_captured_at
                        ),
                      ],
                      [
                        "Report status",
                        report.report_status,
                      ],
                      [
                        "Distribution",
                        "Disabled",
                      ],
                    ].map(([label, value]) => (

                      <div
                        key={label}
                        className="flex flex-wrap justify-between gap-2 py-3"
                      >
                        <span className="text-slate-500">
                          {label}
                        </span>

                        <span className="max-w-full break-all font-medium text-slate-900">
                          {value}
                        </span>
                      </div>

                    ))}

                  </div>

                  <div className="mt-4 rounded-lg bg-slate-50 p-3">

                    <p className="text-xs font-medium text-slate-600">
                      PNG SHA-256 checksum
                    </p>

                    <p className="mt-2 break-all font-mono text-[10px] text-slate-500">
                      {report.sha256}
                    </p>

                  </div>

                </article>

                <div className="flex items-start gap-2 rounded-lg border border-slate-200 bg-white p-4 text-xs text-slate-600">

                  <LockKeyhole className="h-4 w-4 shrink-0" />

                  <p>
                    Files are retrieved through the local
                    Next.js server and verified against
                    archive integrity metadata.
                  </p>

                </div>

              </div>

            </section>

          </>

        )}

      </div>
    );


}

function renderReportsPageFallback() {

    return (
      <div className="space-y-6">

        <h1 className="text-2xl font-bold text-slate-900">
          Report Center
        </h1>

        <div className="flex items-start gap-3 rounded-lg border border-red-200 bg-red-50 p-5 text-sm text-red-800">

          <AlertCircle className="h-5 w-5 shrink-0" />

          <div>

            <p className="font-semibold">
              Report archive unavailable
            </p>

            <p className="mt-1">
              Check the backend connection and
              archived batch history.
            </p>

            <Link
              href="/reports"
              className="mt-3 inline-block font-medium underline"
            >
              Reload Report Center
            </Link>

          </div>

        </div>

      </div>
    );
}

export default async function ReportsPage({ searchParams }: PageProps) {
  const query = await searchParams;

  const result = await renderReportsPage(query)
    .then((content) => ({ content }))
    .catch(() => null);

  if (result === null) {
    return renderReportsPageFallback();
  }

  return result.content;
}
