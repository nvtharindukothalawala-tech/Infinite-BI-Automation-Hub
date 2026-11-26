"use client";

import { useState } from "react";

import {
  ImportExecutionPanel,
} from "./import-execution-panel";

import {
  UploadCloud,
  FileSpreadsheet,
  ShieldCheck,
  AlertTriangle,
  CheckCircle2,
  LoaderCircle,
} from "lucide-react";

const MAX_FILE_BYTES = 20 * 1024 * 1024;

type SourceKind = "sales" | "returns";

type ValidationResult = {
  report_date: string;
  status: "VALIDATED" | "REVIEW_REQUIRED";
  sales: { rows: number; report_day_rows: number };
  returns: { rows: number; report_day_rows: number };
  summary_rows_removed: number;
  excluded_sales_columns: string[];
  mapping_issues: {
    dataset: string;
    location: string;
    transaction_count: number;
    status: string;
  }[];
  financial_reconciliation: boolean;
  mapping_approval: string;
  warnings: string[];
};

export function ImportWorkspace({
  initialDate,
}: {
  initialDate: string;
}) {

  const [reportDate, setReportDate] = useState(initialDate);

  const [files, setFiles] = useState<{
    sales: File | null;
    returns: File | null;
  }>({
    sales: null,
    returns: null,
  });

  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [sessionId, setSessionId] = useState("");
  const [validationId, setValidationId] = useState("");
  const [executing, setExecuting] = useState(false);

  const [result, setResult] =
    useState<ValidationResult | null>(null);

  function resetValidation() {
    setResult(null);
    setSessionId("");
    setValidationId("");
    setError("");
  }

  function selectFile(
    kind: SourceKind,
    file: File | null,
  ) {

    if (busy || executing) return;

    resetValidation();

    if (
      file &&
      (
        !file.name.toLowerCase().endsWith(".xlsx") ||
        file.size === 0 ||
        file.size > MAX_FILE_BYTES
      )
    ) {
      setError("Select a valid .xlsx file up to 20 MB.");

      setFiles(previous => ({
        ...previous,
        [kind]: null,
      }));

      return;
    }

    setFiles(previous => ({
      ...previous,
      [kind]: file,
    }));
  }

  async function uploadAndValidate() {

    if (busy || executing || !files.sales || !files.returns) return;

    if (!reportDate || reportDate > initialDate) {
      setError("Select a valid reporting date.");
      return;
    }

    resetValidation();
    setBusy(true);

    try {

      const form = new FormData();

      form.append("sales", files.sales);
      form.append("returns", files.returns);

      const response = await fetch(
        `/api/imports/upload?report_date=${encodeURIComponent(reportDate)}`,
        {
          method: "POST",
          headers: {
            "X-Import-Request": "1",
          },
          body: form,
          cache: "no-store",
        }
      );

      const data = await response.json();

      if (!response.ok) {
        throw new Error(
          data.error || "Import validation failed."
        );
      }

      setSessionId(data.session_id);
      setValidationId(data.validation_id);
      setResult(data.validation);

    } catch (failure) {

      setError(
        failure instanceof Error
          ? failure.message
          : "Import service unavailable."
      );

    } finally {

      setBusy(false);
    }
  }

  const ready = Boolean(
    files.sales &&
    files.returns &&
    reportDate &&
    reportDate <= initialDate
  );

  const stats = result ? [
    ["Sales Records", result.sales.rows],
    ["Returns Records", result.returns.rows],
    ["Report-Day Sales", result.sales.report_day_rows],
    ["Report-Day Returns", result.returns.report_day_rows],
    ["Summary Rows Removed", result.summary_rows_removed],
    ["VAT Columns Excluded", result.excluded_sales_columns.length],
  ] : [];

  return (
    <div className="mx-auto max-w-7xl space-y-6">

      <div>
        <h1 className="text-2xl font-bold text-slate-900">
          Data Import Center
        </h1>

        <p className="mt-2 text-sm text-slate-500">
          Upload and validate daily SOP exports.
        </p>
      </div>

      <div className="grid gap-4 sm:grid-cols-3">

        {[
          [
            "Selected Files",
            `${Number(Boolean(files.sales)) +
              Number(Boolean(files.returns))}/2`,
          ],
          [
            "Import Status",
            executing
              ? "Processing reports"
              : busy
              ? "Validating"
              : result?.status.replaceAll("_", " ")
                ?? "Waiting for upload",
          ],
          ["Distribution", "Disabled"],
        ].map(([label, value]) => (
          <div
            key={label}
            className="rounded-xl border border-slate-200 bg-white p-4"
          >
            <p className="text-sm text-slate-500">{label}</p>
            <p className="mt-2 text-lg font-bold text-slate-900">
              {value}
            </p>
          </div>
        ))}

      </div>

      <section className="space-y-5 rounded-xl border border-slate-200 bg-white p-5">

        <h2 className="text-lg font-semibold text-slate-900">
          Import Source Files
        </h2>

        <div>
          <label
            htmlFor="report-date"
            className="mb-2 block text-sm font-medium text-slate-700"
          >
            Reporting Date
          </label>

          <input
            id="report-date"
            type="date"
            value={reportDate}
            max={initialDate}
            disabled={busy || executing}
            onChange={event => {
              resetValidation();
              setReportDate(event.target.value);
            }}
            className="w-full rounded-lg border border-slate-300 px-4 py-3 sm:max-w-xs"
          />
        </div>

        <div className="grid gap-4 md:grid-cols-2">

          {(["sales", "returns"] as const).map(kind => (

            <div
              key={kind}
              className="min-w-0 rounded-xl border border-dashed border-slate-300 bg-slate-50 p-5 text-center"
            >

              {files[kind] ? (
                <FileSpreadsheet className="mx-auto h-10 w-10 text-emerald-600" />
              ) : (
                <UploadCloud className="mx-auto h-10 w-10 text-blue-600" />
              )}

              <label
                htmlFor={`${kind}-file`}
                className="mt-3 block font-semibold text-slate-900"
              >
                {kind === "sales" ? "Sales" : "Returns"} Excel Report
              </label>

              <p className="mt-3 break-all text-sm text-slate-500">
                {files[kind]?.name ?? "Select an Excel workbook"}
              </p>

              {files[kind] && (
                <p className="mt-2 text-xs text-slate-500">
                  {(files[kind]!.size / 1024 / 1024).toFixed(2)} MB
                </p>
              )}

              <input
                id={`${kind}-file`}
                type="file"
                accept=".xlsx"
                disabled={busy || executing}
                onChange={event => {
                  selectFile(kind, event.target.files?.[0] ?? null);
                  event.target.value = "";
                }}
                className="mt-4 w-full max-w-xs text-sm file:mr-3 file:rounded-lg file:border-0 file:bg-blue-600 file:px-4 file:py-2.5 file:text-white"
              />

              <p className="mt-3 text-xs text-slate-500">
                .xlsx files only - Maximum 20 MB
              </p>

              {files[kind] && (
                <button
                  type="button"
                  disabled={busy || executing}
                  onClick={() => selectFile(kind, null)}
                  className="mt-4 text-sm font-medium text-red-600 disabled:opacity-50"
                >
                  Remove file
                </button>
              )}

            </div>
          ))}

        </div>

        {error && (
          <div
            role="alert"
            className="flex items-center gap-2 rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-700"
          >
            <AlertTriangle className="h-5 w-5 shrink-0" />
            {error}
          </div>
        )}

        <button
          type="button"
          disabled={!ready || busy || executing || result !== null}
          onClick={uploadAndValidate}
          className="flex w-full items-center justify-center gap-2 rounded-lg bg-blue-600 px-5 py-3 font-medium text-white hover:bg-blue-700 disabled:cursor-not-allowed disabled:bg-slate-200 disabled:text-slate-500"
        >
          {busy && (
            <LoaderCircle className="h-5 w-5 animate-spin" />
          )}

          {busy
            ? "Uploading and validating..."
            : result
              ? "Validation completed"
              : "Upload & Validate"}
        </button>

      </section>

      {result && (

        <section
          aria-live="polite"
          className="space-y-5 rounded-xl border border-slate-200 bg-white p-5"
        >

          <div className="flex items-center gap-3">

            {result.status === "VALIDATED" ? (
              <CheckCircle2 className="h-7 w-7 text-emerald-600" />
            ) : (
              <AlertTriangle className="h-7 w-7 text-amber-600" />
            )}

            <div>
              <h2 className="text-lg font-bold text-slate-900">
                Import Validation Results
              </h2>
              <p className="text-sm text-slate-500">
                {result.report_date} - {result.status.replaceAll("_", " ")}
              </p>
            </div>

          </div>

          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">

            {stats.map(([label, value]) => (
              <div
                key={label}
                className="rounded-lg border border-slate-200 bg-slate-50 p-4"
              >
                <p className="text-sm text-slate-500">{label}</p>
                <p className="mt-2 text-2xl font-bold text-slate-900">
                  {Number(value).toLocaleString("en-LK")}
                </p>
              </div>
            ))}

          </div>

          <div className="space-y-3 text-sm">

            <p>
              Financial reconciliation:{" "}
              <strong>
                {result.financial_reconciliation ? "Passed" : "Review required"}
              </strong>
            </p>

            <p>
              Business mapping issues:{" "}
              <strong>{result.mapping_issues.length}</strong>
            </p>

            <p>
              Mapping approval:{" "}
              <strong>{result.mapping_approval.replaceAll("_", " ")}</strong>
            </p>

          </div>

          {result.mapping_issues.length > 0 && (
            <div className="overflow-x-auto rounded-lg border border-amber-200">

              <table className="w-full text-left text-sm">

                <thead className="bg-amber-50">
                  <tr>
                    {["Dataset", "Location", "Rows", "Status"].map(label => (
                      <th key={label} className="p-3">{label}</th>
                    ))}
                  </tr>
                </thead>

                <tbody>
                  {result.mapping_issues.map(issue => (
                    <tr
                      key={`${issue.dataset}-${issue.location}`}
                      className="border-t border-slate-200"
                    >
                      <td className="p-3">{issue.dataset}</td>
                      <td className="p-3">{issue.location}</td>
                      <td className="p-3">{issue.transaction_count}</td>
                      <td className="p-3">{issue.status}</td>
                    </tr>
                  ))}
                </tbody>

              </table>

            </div>
          )}

          <div className="space-y-2 rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
            {result.warnings.map(warning => (
              <p key={warning}>{warning}</p>
            ))}
          </div>

          <p className="break-all text-xs text-slate-500">
            Import session: {sessionId}
          </p>

          <ImportExecutionPanel
            key={`${sessionId}-${validationId}`}
            sessionId={sessionId}
            validationId={validationId}
            reportDate={result.report_date}
            eligible={
              result.status === "VALIDATED" &&
              result.financial_reconciliation &&
              result.mapping_issues.length === 0 &&
              Boolean(validationId)
            }
            onBusyChange={setExecuting}
          />

        </section>
      )}

      <section className="flex items-start gap-3 rounded-xl border border-amber-200 bg-amber-50 p-4">

        <ShieldCheck className="h-6 w-6 shrink-0 text-amber-700" />

        <div>
          <p className="font-semibold text-amber-900">
            Development Safety Controls
          </p>

          <p className="mt-1 text-sm text-amber-800">
            Report execution requires local operator authorization.
            Automatic distribution remains disabled.
          </p>
        </div>

      </section>

    </div>
  );
}
