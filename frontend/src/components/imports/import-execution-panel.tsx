"use client";

import Link from "next/link";

import { useRef, useState } from "react";

import {
  ShieldCheck,
  AlertTriangle,
  LoaderCircle,
  CheckCircle2,
  Play,
} from "lucide-react";

type ExecutionResult = {
  status: "COMPLETED";
  run_id: number;
  batch_id: string;
  database_status: "LOADED" | "ALREADY_LOADED";
  sales_rows: number;
  returns_rows: number;
  report_count: number;
};

export function ImportExecutionPanel({
  sessionId,
  validationId,
  reportDate,
  eligible,
  onBusyChange,
}: {
  sessionId: string;
  validationId: string;
  reportDate: string;
  eligible: boolean;
  onBusyChange: (busy: boolean) => void;
}) {

  const [approved, setApproved] = useState(false);
  const [operatorCode, setOperatorCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [attempted, setAttempted] = useState(false);
  const [error, setError] = useState("");

  const [result, setResult] =
    useState<ExecutionResult | null>(null);

  const inFlight = useRef(false);

  async function generateReports() {

    if (
      inFlight.current ||
      !eligible ||
      !approved ||
      operatorCode.length < 12 ||
      attempted ||
      result
    ) return;

    inFlight.current = true;
    setBusy(true);
    setAttempted(true);
    setError("");
    onBusyChange(true);

    try {

      const response = await fetch(
        "/api/imports/execute",
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "X-Import-Request": "1",
          },
          body: JSON.stringify({
            session_id: sessionId,
            validation_id: validationId,
            report_date: reportDate,
            confirmed: true,
            operator_code: operatorCode,
          }),
          cache: "no-store",
        },
      );

      const data = await response.json();

      if (!response.ok) {

        if (response.status === 401) {
          setAttempted(false);
        }

        throw new Error(
          data.error || "Report execution failed."
        );
      }

      setResult(data.execution);

    } catch (failure) {

      setError(
        failure instanceof Error
          ? failure.message
          : "Execution outcome unknown. Check batch history."
      );

    } finally {

      setOperatorCode("");
      setBusy(false);
      inFlight.current = false;
      onBusyChange(false);
    }
  }

  if (!eligible) {

    return (
      <div className="rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
        Resolve all validation and business mapping issues
        before generating reports.
      </div>
    );
  }

  return (
    <section className="space-y-4 rounded-xl border border-slate-200 bg-slate-50 p-5">

      <div className="flex items-center gap-3">

        <ShieldCheck className="h-7 w-7 text-blue-600" />

        <div>
          <h3 className="font-bold text-slate-900">
            Confirm &amp; Generate Reports
          </h3>
          <p className="text-sm text-slate-500">
            Reporting date: {reportDate}
          </p>
        </div>

      </div>

      <div className="flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900">

        <AlertTriangle className="h-5 w-5 shrink-0" />

        <p>
          Development only. Source completeness is not verified.
          Business approval and distribution remain separate
          from this confirmation.
        </p>

      </div>

      {!result && (

        <>

          <label className="flex items-start gap-3 text-sm text-slate-700">

            <input
              type="checkbox"
              checked={approved}
              disabled={busy || attempted}
              onChange={event => setApproved(event.target.checked)}
              className="mt-1 h-4 w-4"
            />

            <span>
              I confirm these are the intended SOP source
              files for the selected reporting date.
            </span>

          </label>

          <div>

            <label
              htmlFor="import-operator-code"
              className="mb-2 block text-sm font-medium text-slate-700"
            >
              Operator Access Code
            </label>

            <input
              id="import-operator-code"
              type="password"
              autoComplete="off"
              value={operatorCode}
              maxLength={128}
              disabled={busy || attempted}
              onChange={event => setOperatorCode(event.target.value)}
              placeholder="Enter your local operator access code"
              className="w-full rounded-lg border border-slate-300 px-4 py-3"
            />

          </div>

          <button
            type="button"
            disabled={
              busy ||
              attempted ||
              !approved ||
              operatorCode.length < 12
            }
            onClick={generateReports}
            className="flex w-full items-center justify-center gap-2 rounded-lg bg-blue-600 px-5 py-3 font-medium text-white hover:bg-blue-700 disabled:bg-slate-200 disabled:text-slate-500"
          >

            {busy ? (
              <LoaderCircle className="h-5 w-5 animate-spin" />
            ) : (
              <Play className="h-5 w-5" />
            )}

            {busy
              ? "Processing database and generating reports..."
              : "Confirm & Generate Reports"}

          </button>

        </>

      )}

      {error && (

        <div
          role="alert"
          className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-700"
        >
          {error}
        </div>

      )}

      {busy && (

        <div
          aria-live="polite"
          className="rounded-lg border border-blue-200 bg-blue-50 p-4 text-sm text-blue-800"
        >
          Processing is in progress. Do not close this page,
          change the source files or submit another batch.
        </div>

      )}

      {result && (

        <div className="space-y-4 rounded-lg border border-emerald-200 bg-emerald-50 p-4">

          <div className="flex items-center gap-2 font-semibold text-emerald-800">

            <CheckCircle2 className="h-6 w-6" />

            Reports Generated Successfully

          </div>

          <div className="grid gap-3 text-sm sm:grid-cols-2">

            <p>Snapshot ID: <strong>{result.run_id}</strong></p>

            <p>Database: <strong>{result.database_status}</strong></p>

            <p>Sales records: <strong>{result.sales_rows}</strong></p>

            <p>Returns records: <strong>{result.returns_rows}</strong></p>

            <p>Reports generated: <strong>{result.report_count}</strong></p>

            <p>Distribution: <strong>Disabled</strong></p>

          </div>

          <p className="break-all text-xs text-emerald-800">
            Batch ID: {result.batch_id}
          </p>

          <Link
            href="/reports"
            className="block rounded-lg bg-emerald-700 px-4 py-3 text-center text-sm font-medium text-white"
          >
            Open Generated Reports
          </Link>

          <Link
            href="/"
            className="block rounded-lg border border-emerald-300 px-4 py-3 text-center text-sm font-medium text-emerald-800"
          >
            Open Management Dashboard
          </Link>

        </div>

      )}

    </section>
  );
}
