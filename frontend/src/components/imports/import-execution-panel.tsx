"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";

import {
  ShieldCheck,
  CheckCircle2,
  AlertTriangle,
  LoaderCircle,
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

  const [authorized, setAuthorized] = useState(false);
  const [checking, setChecking] = useState(true);
  const [operatorCode, setOperatorCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [attempted, setAttempted] = useState(false);
  const [error, setError] = useState("");

  const [result, setResult] =
    useState<ExecutionResult | null>(null);

  const inFlight = useRef(false);

  useEffect(() => {

    let active = true;

    fetch("/api/imports/authorize", {
      headers: {
        "X-Import-Request": "1",
      },
      cache: "no-store",
    })
      .then(response => response.json())
      .then(data => {
        if (active) {
          setAuthorized(data.authorized === true);
        }
      })
      .catch(() => {
        if (active) setAuthorized(false);
      })
      .finally(() => {
        if (active) setChecking(false);
      });

    return () => {
      active = false;
    };

  }, []);

  async function authorize() {

    if (
      inFlight.current ||
      operatorCode.length < 12
    ) return;

    inFlight.current = true;

    setBusy(true);
    onBusyChange(true);
    setError("");

    try {

      const response = await fetch(
        "/api/imports/authorize",
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "X-Import-Request": "1",
          },
          body: JSON.stringify({
            operator_code: operatorCode,
          }),
          cache: "no-store",
        },
      );

      const data = await response.json();

      if (!response.ok || data.authorized !== true) {
        throw new Error(
          data.error || "Authorization failed."
        );
      }

      setAuthorized(true);

    } catch (failure) {

      setError(
        failure instanceof Error
          ? failure.message
          : "Authorization unavailable."
      );

    } finally {

      setOperatorCode("");
      setBusy(false);
      onBusyChange(false);

      inFlight.current = false;
    }
  }

  async function generateReports() {

    if (
      inFlight.current ||
      !eligible ||
      !authorized ||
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
          }),
          cache: "no-store",
        },
      );

      const data = await response.json();

      if (!response.ok) {

        if (response.status === 401) {

          setAuthorized(false);
          setAttempted(false);
        }

        throw new Error(
          data.error || "Report generation failed."
        );
      }

      setResult(data.execution);

    } catch (failure) {

      setError(
        failure instanceof Error
          ? failure.message
          : "Execution outcome unknown. Review batch history."
      );

    } finally {

      setBusy(false);
      onBusyChange(false);

      inFlight.current = false;
    }
  }

  if (!eligible) {

    return (
      <div className="rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
        Resolve validation issues before generating reports.
      </div>
    );
  }

  return (

    <section className="space-y-4 rounded-xl border border-slate-200 bg-slate-50 p-5">

      <div className="flex items-center gap-3">

        <ShieldCheck className="h-7 w-7 text-emerald-600" />

        <div>

          <h3 className="font-bold text-slate-900">
            {result
              ? "Reports Generated"
              : "Ready to Generate Reports"}
          </h3>

          <p className="text-sm text-slate-500">
            Reporting date: {reportDate}
          </p>

        </div>

      </div>

      <p className="text-sm text-emerald-700">
        Validation passed. Financial reconciliation passed.
        No business mapping issues.
      </p>

      <p className="rounded-lg bg-amber-50 p-3 text-xs text-amber-900">
        Development only. Source completeness and business
        approval remain unverified.
      </p>

      {checking && (

        <p className="text-sm text-slate-500">
          Checking operator authorization...
        </p>

      )}

      {!checking && !authorized && !result && (

        <div className="space-y-3">

          <p className="text-sm text-slate-600">
            Authorize once to generate reports during this session.
          </p>

          <input
            type="password"
            aria-label="Operator access code"
            autoComplete="off"
            value={operatorCode}
            disabled={busy}
            maxLength={128}
            onChange={event => setOperatorCode(event.target.value)}
            placeholder="Operator access code"
            className="w-full rounded-lg border border-slate-300 px-4 py-3"
          />

          <button
            type="button"
            disabled={busy || operatorCode.length < 12}
            onClick={authorize}
            className="w-full rounded-lg bg-slate-800 px-4 py-3 text-white disabled:opacity-50"
          >
            {busy ? "Authorizing..." : "Authorize Session"}
          </button>

        </div>

      )}

      {authorized && !result && (

        <>

          <p className="text-xs text-slate-500">
            Clicking Generate Reports confirms the selected
            source files and reporting date.
          </p>

          <button
            type="button"
            disabled={busy || attempted}
            onClick={generateReports}
            className="flex w-full items-center justify-center gap-2 rounded-lg bg-blue-600 px-5 py-3 font-medium text-white hover:bg-blue-700 disabled:opacity-50"
          >

            {busy ? (
              <LoaderCircle className="h-5 w-5 animate-spin" />
            ) : (
              <Play className="h-5 w-5" />
            )}

            {busy
              ? "Generating Reports..."
              : "Generate Reports"}

          </button>

        </>

      )}

      {error && (

        <div
          role="alert"
          className="flex gap-2 rounded-lg bg-red-50 p-3 text-sm text-red-700"
        >
          <AlertTriangle className="h-5 w-5 shrink-0" />
          {error}
        </div>

      )}

      {result && (

        <div className="space-y-4 rounded-lg bg-emerald-50 p-4">

          <div className="flex items-center gap-2 font-semibold text-emerald-800">

            <CheckCircle2 className="h-6 w-6" />

            Reports Generated Successfully

          </div>

          <div className="grid gap-2 text-sm sm:grid-cols-2">

            <p>Snapshot ID: {result.run_id}</p>
            <p>Reports generated: {result.report_count}</p>
            <p>Sales records: {result.sales_rows}</p>
            <p>Returns records: {result.returns_rows}</p>
            <p>Database: {result.database_status}</p>
            <p>Distribution: Disabled</p>

          </div>

          <Link
            href="/reports"
            className="block rounded-lg bg-emerald-700 px-4 py-3 text-center text-white"
          >
            Open Reports
          </Link>

          <Link
            href="/"
            className="block text-center text-sm font-medium text-emerald-800"
          >
            Open Management Dashboard
          </Link>

        </div>

      )}

    </section>

  );
}
