"use client";

import { useEffect, useRef, useState } from "react";
import { InlineHistory } from "./inline-history";
import { DeliveryHistory } from "./delivery-history";

import {
  FileSpreadsheet,
  CheckCircle2,
  LoaderCircle,
} from "lucide-react";

const MAX_FILE_BYTES = 20 * 1024 * 1024;

type SourceKind = "sales" | "returns";

type ValidationResult = {
  report_date: string;
  status: "VALIDATED" | "REVIEW_REQUIRED";
  sales: { rows: number; report_day_rows: number };
  sales_coverage: {
    required_dates: string[];
    observed_sales_dates: string[];
    missing_sales_dates: string[];
    verified_zero_sales_dates: string[];
    unverified_sales_dates: string[];
    coverage_satisfied: boolean;
    source_completeness_verified: false;
  };
  zero_sales_confirmation_required: boolean;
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

type ExecutionResult = {
  status: "COMPLETED";
  run_id: number;
  batch_id: string;
  report_date: string;
  database_status: "LOADED" | "ALREADY_LOADED";
  sales_rows: number;
  returns_rows: number;
  report_count: number;
};

function reportUrl(result: ExecutionResult, kind: "image" | "png" | "formula" | "values") {
  return `/api/report-files?${new URLSearchParams({
    report_date: result.report_date,
    batch_id: result.batch_id,
    kind,
  }).toString()}`;
}

function DemoWhatsAppShare({ execution, sales, returns }: {
  execution: ExecutionResult;
  sales: File;
  returns: File;
}) {
  const [file, setFile] = useState<File | null>(null);
  const [message, setMessage] = useState("Checking report sharing availability...");
  const [sharing, setSharing] = useState(false);
  const sharingRef = useRef(false);

  useEffect(() => {
    const controller = new AbortController();
    async function prepare() {
      try {
        if (window.location.origin !== "http://127.0.0.1:3000") {
          setMessage("Manual sharing unavailable outside the local application.");
          return;
        }
        const response = await fetch(reportUrl(execution, "image"), {
          cache: "no-store", redirect: "error", signal: controller.signal,
        });
        if (!response.ok || response.headers.get("content-type")?.split(";")[0] !== "image/png") throw new Error();
        const blob = await response.blob();
        if (!blob.size || blob.size > MAX_FILE_BYTES) throw new Error();
        if (controller.signal.aborted) return;
        setFile(new File([blob], `daily_revenue_report_${execution.report_date}.png`, { type: "image/png" }));
        setMessage("Report ready. Share only with authorised recipients.");
      } catch {
        if (!controller.signal.aborted) setMessage("Sharing unavailable. Check the report preview or use Download PNG for the fictional report.");
      }
    }
    void prepare();
    return () => controller.abort();
  }, [execution, sales, returns]);

  async function share() {
    if (!file || sharingRef.current) return;
    sharingRef.current = true;
    setSharing(true);
    try {
      if (typeof navigator.share === "function" && navigator.canShare?.({ files: [file] })) {
        await navigator.share({ files: [file], title: "Daily revenue report" });
        setMessage("Share dialog completed. Check your test chat; sending is not verified.");
      } else {
        await navigator.clipboard.write([new ClipboardItem({ "image/png": file })]);
        setMessage("PNG copied. Open WhatsApp Web, choose your own test chat, paste with Ctrl+V and review before sending.");
      }
    } catch (error) {
      setMessage(error instanceof DOMException && error.name === "AbortError" ? "Share cancelled." : "Sharing unavailable. Try Copy PNG or Download PNG instead.");
    } finally {
      sharingRef.current = false;
      setSharing(false);
    }
  }

  async function copy() {
    if (!file || sharingRef.current) return;
    sharingRef.current = true;
    setSharing(true);
    try {
      await navigator.clipboard.write([new ClipboardItem({ "image/png": file })]);
      setMessage("PNG copied. Open WhatsApp Web and paste into your own test chat with Ctrl+V.");
    } catch {
      setMessage("Clipboard unavailable. Download PNG and attach it manually to your test chat.");
    } finally {
      sharingRef.current = false;
      setSharing(false);
    }
  }

  return (
    <div className="space-y-2 rounded-lg border border-emerald-200 bg-white p-3">
      <div className="flex flex-wrap gap-2">
        <button type="button" disabled={!file || sharing} onClick={share} className="rounded-lg bg-green-700 px-4 py-3 text-sm font-medium text-white disabled:opacity-50">Share Report via WhatsApp</button>
        <button type="button" disabled={!file || sharing} onClick={copy} className="rounded-lg border border-green-700 px-4 py-3 text-sm text-green-800 disabled:opacity-50">Copy PNG</button>
        {file && <a href="https://web.whatsapp.com/" target="_blank" rel="noopener noreferrer" className="rounded-lg border border-green-700 px-4 py-3 text-sm text-green-800">Open WhatsApp Web</a>}
      </div>
      <p role="status" className="text-sm text-slate-600">{message}</p>
    </div>
  );
}

export function ImportWorkspace({
  initialDate,
}: {
  initialDate: string;
}) {

  const [reportDate, setReportDate] = useState(initialDate);
  const [now, setNow] = useState<Date | null>(null);

  const [groups, setGroups] = useState<string[]>([]);

  const [options, setOptions] = useState<string[]>([]);

  const [groupNames, setGroupNames] = useState<
    Record<string, string>
  >({});

  const [whatsappConnected, setWhatsappConnected] =
    useState(false);

  const [whatsappChecking, setWhatsappChecking] =
    useState(true);

  const [whatsappError, setWhatsappError] =
    useState("");

  const whatsappRequest = useRef<AbortController | null>(
    null
  );

  const [autoPlan, setAutoPlan] = useState(true);

  const [caption, setCaption] =
    useState("Daily revenue update attached.");

  const preferencesKey = "infinite-bi-whatsapp-live-v2";

  useEffect(() => {
    try {
      const saved = JSON.parse(
        localStorage.getItem(preferencesKey) || "null"
      );

      if (saved) {
        setAutoPlan(saved.autoPlan !== false);

        if (typeof saved.caption === "string") {
          setCaption(saved.caption.slice(0, 500));
        }
      }
    } catch {
      // Local preferences are optional.
    }
  }, []);

  function savePreferences(
    nextOptions: string[],
    nextGroups: string[],
    nextAuto: boolean,
    nextCaption: string,
  ) {
    try {
      localStorage.setItem(
        preferencesKey,
        JSON.stringify({
          options: nextOptions,
          groups: nextGroups,
          autoPlan: nextAuto,
          caption: nextCaption,
        })
      );
    } catch {
      // Local storage may be unavailable.
    }
  }

  function chooseGroups(next: string[]) {
    const allowed = next.filter(
      id => options.includes(id)
    );

    setGroups(allowed);
    setPlan([]);

    savePreferences(
      options,
      allowed,
      autoPlan,
      caption
    );
  }

  async function refreshWhatsApp() {
    whatsappRequest.current?.abort();

    const controller = new AbortController();

    whatsappRequest.current = controller;

    setWhatsappChecking(true);
    setWhatsappConnected(false);
    setWhatsappError("");

    const headers = {
      "X-Import-Request": "1",
    };

    try {
      const statusResponse = await fetch(
        "/api/whatsapp/status",
        {
          headers,
          cache: "no-store",
          signal: controller.signal,
        }
      );

      if (!statusResponse.ok) {
        throw new Error(
          `Connection check failed (${statusResponse.status})`
        );
      }

      const state = await statusResponse.json();

      if (
        state.reachable !== true ||
        state.connected !== true ||
        state.authenticated !== true ||
        state.status !== "ready"
      ) {
        throw new Error(
          "WhatsApp service is not ready."
        );
      }

      const groupResponse = await fetch(
        "/api/whatsapp/groups",
        {
          headers,
          cache: "no-store",
          signal: controller.signal,
        }
      );

      if (!groupResponse.ok) {
        throw new Error(
          `Group retrieval failed (${groupResponse.status})`
        );
      }

      const data = await groupResponse.json();

      if (
        data.success !== true ||
        !Array.isArray(data.groups) ||
        data.count !== data.groups.length ||
        data.distribution_enabled !== false
      ) {
        throw new Error("Invalid group response.");
      }

      const names: Record<string, string> = {};

      for (const group of data.groups) {
        if (
          typeof group.id !== "string" ||
          !group.id.endsWith("@g.us") ||
          typeof group.name !== "string"
        ) {
          throw new Error("Invalid group identity.");
        }

        names[group.id] = group.name;
      }

      if (controller.signal.aborted) return;

      const ids = Object.keys(names);

      setOptions(ids);
      setGroupNames(names);

      setGroups(previous =>
        previous.filter(id => ids.includes(id))
      );

      setPlan([]);
      setWhatsappConnected(true);

    } catch (failure) {
      if (controller.signal.aborted) return;

      setWhatsappConnected(false);
      setOptions([]);
      setGroups([]);
      setGroupNames({});
      setPlan([]);

      setWhatsappError(
        failure instanceof Error
          ? failure.message
          : "WhatsApp connection unavailable."
      );

    } finally {
      if (!controller.signal.aborted) {
        setWhatsappChecking(false);
      }
    }
  }

  useEffect(() => {
    void refreshWhatsApp();

    return () => {
      whatsappRequest.current?.abort();
    };
  }, []);


  const [deliveryTesting, setDeliveryTesting] =
    useState(false);

  const deliveryTestLock = useRef(false);

  const [deliveryHistoryVersion, setDeliveryHistoryVersion] =
    useState(0);

  const [deliveryResults, setDeliveryResults] = useState<
    Record<string, string>
  >({});

  const [activity, setActivity] = useState<string[]>([]);

  const [plan, setPlan] = useState<string[]>([]);
  useEffect(() => {
    const update = () => setNow(new Date());
    update();
    const timer = window.setInterval(update, 1000);
    return () => window.clearInterval(timer);
  }, []);
  function record(message: string) {
    const stamp = new Intl.DateTimeFormat("en-LK", { timeZone: "Asia/Colombo", hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: true }).format(new Date());
    setActivity(previous => [...previous.slice(-11), `${stamp} · ${message}`]);
  }

  const [files, setFiles] = useState<{
    sales: File | null;
    returns: File | null;
  }>({
    sales: null,
    returns: null,
  });

  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const inFlight = useRef(false);
  const [execution, setExecution] = useState<ExecutionResult | null>(null);
  const [outcomeUnknown, setOutcomeUnknown] = useState(false);
  const [previewFailed, setPreviewFailed] = useState(false);
  const [executing, setExecuting] = useState(false);

  const [result, setResult] =
    useState<ValidationResult | null>(null);


  async function runDeliveryTest(live = false) {

    if (
      deliveryTestLock.current ||
      !whatsappConnected ||
      !groups.length ||
      busy ||
      executing
    ) {
      return;
    }

    if (
      live &&
      (
        groups.length !== 1 ||
        groups[0] !== "120363414428655832@g.us"
      )
    ) {
      window.alert("Select only the authorized TEST group.");
      return;
    }

    const approved = live
      ? window.prompt(
          "Confirm participant consent. This sends the fixed " +
          "fictional PNG, NOT the displayed business report. " +
          "Type SEND TEST to approve."
        ) === "SEND TEST"
      : window.confirm(
          "Run a fictional PNG dry run? Nothing will be sent."
        );

    if (!approved) return;

    const destinations = [...groups];

    deliveryTestLock.current = true;
    setDeliveryTesting(true);
    setDeliveryResults({});

    try {
      for (const groupId of destinations) {

        setDeliveryResults(previous => ({
          ...previous,
          [groupId]: "Testing..."
        }));

        try {
          const response = await fetch(
            "/api/whatsapp/test-delivery",
            {
              method: "POST",
              headers: {
                "Content-Type": "application/json",
                "X-Import-Request": "1"
              },
              body: JSON.stringify({
                group_id: groupId,
                caption: "Fictional dashboard delivery test.",
                approved: true,
                dry_run: !live
              }),
              cache: "no-store",
              redirect: "error",
              signal: AbortSignal.timeout(40000)
            }
          );

          const data = await response.json();

          if (
            !response.ok ||
            data.success !== true ||
            data.test_only !== true ||
            data.group_id !== groupId ||
            (
              live
                ? !(
                    (
                      ["SENT", "ALREADY_SENT"].includes(
                        data.delivery_status
                      ) && data.actual_sent === true
                    ) ||
                    (
                      data.delivery_status === "REVIEW_REQUIRED" &&
                      data.actual_sent === false
                    )
                  )
                : data.delivery_status !== "DRY_RUN" ||
                  data.actual_sent !== false
            ) ||
            data.distribution_enabled !== false
          ) {
            throw new Error(
              "Delivery test response was not verified."
            );
          }

          const deliveryMessage =
            data.delivery_status === "SENT"
              ? "Fictional PNG sent"
              : data.delivery_status === "ALREADY_SENT"
                ? "Already sent - duplicate blocked"
                : data.delivery_status === "REVIEW_REQUIRED"
                  ? "Review required - do not retry"
                  : "Fictional dry run passed";

          setDeliveryResults(previous => ({
            ...previous,
            [groupId]: deliveryMessage
          }));

          record(
            (groupNames[groupId] || "Test group") +
            ": " + deliveryMessage
          );

        } catch {
          setDeliveryResults(previous => ({
            ...previous,
            [groupId]: live
              ? "Outcome unverified - check WhatsApp"
              : "Test failed - review required"
          }));

          record("Delivery test could not be verified");
        }
      }
    } finally {
      deliveryTestLock.current = false;
      setDeliveryTesting(false);
      setDeliveryHistoryVersion(previous => previous + 1);
    }
  }

  function resetValidation() {
    setResult(null);
    setPlan([]);
    setActivity([]);
    setExecution(null);
    setPreviewFailed(false);
    setError("");
  }

  function selectFile(
    kind: SourceKind,
    file: File | null,
  ) {

    if (inFlight.current || busy || executing || outcomeUnknown) return;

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

  async function processAndGenerate() {

    if (inFlight.current || busy || executing || outcomeUnknown || !files.sales || !files.returns) return;

    if (!reportDate || reportDate > initialDate) {
      setError("Select a valid reporting date.");
      return;
    }

    inFlight.current = true;
    resetValidation();
    setBusy(true);
    let executionRequested = false;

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

      setResult(data.validation);
      record("Upload and validation response received");

      if (
        data.validation.status !== "VALIDATED" ||
        data.validation.financial_reconciliation !== true ||
        data.validation.mapping_issues.length !== 0
      ) {
        record("Validation blocked processing");
        setError(data.validation.warnings.find((warning: string) => warning.startsWith("Sales export has no transactions")) || "Validation requires review. No reports were generated.");
        return;
      }

      record("Validation and reconciliation passed");

      if (data.validation.sales_coverage?.missing_sales_dates.length) {
        record(
          "Missing sales dates automatically calculated as zero recorded sales"
        );
      }

      if (data.validation.returns.report_day_rows === 0) {
        record("No returns recorded for the reporting date");
      }

      setExecuting(true);
      executionRequested = true;
      const executionResponse = await fetch("/api/imports/execute", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-Import-Request": "1",
        },
        body: JSON.stringify({
          session_id: data.session_id,
          validation_id: data.validation_id,
          report_date: reportDate,
          confirmed: true,
        }),
        cache: "no-store",
      });
      const completed = await executionResponse.json();
      if (!executionResponse.ok) {
        throw new Error(completed.error || "Report generation failed.");
      }
      if (
        completed.execution?.status !== "COMPLETED" ||
        completed.execution.report_date !== reportDate ||
        completed.session_id !== data.session_id ||
        completed.distribution_enabled !== false
      ) {
        throw new Error("Unexpected execution response.");
      }
      setExecution(completed.execution);
      record("Three reports generated successfully");
      if (autoPlan && groups.length) {
        setPlan([...groups]);
        record(`Test delivery plan prepared for ${groups.length} destinations; nothing sent`);
      }

    } catch (failure) {

      record("Import stopped or requires review");
      const message = failure instanceof Error
        ? failure.message : "Import service unavailable.";
      if (executionRequested) {
        setOutcomeUnknown(true);
        setError(`${message} Review processing history below before starting another import. Do not retry blindly.`);
      } else {
        setError(message);
      }

    } finally {

      setExecuting(false);
      setBusy(false);
      inFlight.current = false;
    }
  }

  const ready = Boolean(
    files.sales &&
    files.returns &&
    reportDate &&
    reportDate <= initialDate
  );

  const clock = now ? new Intl.DateTimeFormat("en-LK", { timeZone: "Asia/Colombo", hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: true }).format(now) : "--:--:--";
  const clockDate = now ? new Intl.DateTimeFormat("en-GB", { timeZone: "Asia/Colombo", dateStyle: "medium" }).format(now) : "";
  const status = execution ? "Ready" : outcomeUnknown ? "Review batch history" : executing ? "Generating" : busy ? "Validating" : result ? "Review required" : "Waiting";
  return (
    <div id="infinite-report-workspace" className="min-h-full bg-slate-100 text-slate-900">
      <header className="flex flex-wrap items-center justify-between gap-3 bg-[#102b50] px-5 py-3 text-white">
        <div className="flex items-center gap-3"><span className="rounded-lg bg-blue-600 p-2"><FileSpreadsheet className="h-6 w-6" /></span><strong>INFINITE BI <span className="font-normal text-blue-100">AUTOMATION HUB</span></strong></div>
        <div className="flex flex-wrap items-center gap-4"><div className="text-right"><p className="text-xs text-blue-100">Sri Lanka Time (UTC+05:30)</p><p className="font-mono text-xl font-bold tabular-nums">{clock} <span className="text-xs font-normal">{clockDate}</span></p></div><span className="rounded-md bg-amber-50 px-3 py-2 text-xs font-semibold text-amber-900">Development Only</span></div>
      </header>
      <main className="mx-auto max-w-[1800px] space-y-3 p-4 lg:p-5">
        <div><h1 className="text-2xl font-bold">Data Import &amp; WhatsApp Sharing</h1><p className="text-sm text-slate-600">Upload both SOP exports and generate the daily revenue report in one action.</p></div>
        <div className="grid grid-cols-2 gap-2 rounded-xl border border-blue-100 bg-white p-2 text-center text-xs font-semibold sm:grid-cols-4">{["1 · Upload", "2 · Validate", "3 · Generate report", "4 · Share (test)"] .map((label,i) => <span key={label} className={`rounded-md p-2 ${i===0 && files.sales && files.returns || i===1 && result?.status === "VALIDATED" || i===2 && execution ? "bg-emerald-50 text-emerald-800" : "bg-blue-50 text-blue-900"}`}>{label}</span>)}</div>
        <div className="grid gap-3 md:grid-cols-2">{(["sales", "returns"] as const).map(kind => <section key={kind} className="flex min-w-0 items-center gap-3 rounded-xl border border-slate-200 bg-white p-4"><FileSpreadsheet className="h-9 w-9 shrink-0 text-emerald-600"/><div className="min-w-0 flex-1"><label htmlFor={`${kind}-file`} className="font-bold">{kind === "sales" ? "Sales" : "Returns"} Excel Report</label><p className="truncate text-xs text-slate-500" title={files[kind]?.name}>{files[kind]?.name ?? "Select .xlsx · up to 20 MB"}</p>{files[kind] && <p className="text-xs text-slate-500">{(files[kind]!.size / 1048576).toFixed(2)} MB</p>}</div><label className="cursor-pointer rounded-lg border border-blue-300 px-3 py-2 text-sm font-semibold text-blue-700 focus-within:ring-2" htmlFor={`${kind}-file`}>{files[kind] ? "Replace" : "Upload"}<input id={`${kind}-file`} type="file" accept=".xlsx" className="sr-only" disabled={busy || executing || outcomeUnknown} onChange={event => { selectFile(kind,event.target.files?.[0] ?? null); event.target.value=""; }}/></label>{files[kind] && <button type="button" className="text-xs text-red-700" disabled={busy || executing || outcomeUnknown} onClick={()=>selectFile(kind,null)}>Remove</button>}</section>)}</div>
        <section className="flex flex-wrap items-end gap-3 rounded-xl border border-slate-200 bg-white p-3"><div><label htmlFor="report-date" className="block text-xs font-semibold">Reporting date</label><input id="report-date" type="date" value={reportDate} max={initialDate} disabled={busy || executing || outcomeUnknown} onChange={event=>{if(inFlight.current || outcomeUnknown)return;resetValidation();setReportDate(event.target.value);}} className="rounded-lg border border-slate-300 px-3 py-2"/></div><p className="flex-1 text-xs text-slate-500">Processing confirms the selected files and date.</p><button type="button" disabled={!ready || busy || executing || outcomeUnknown || result!==null} onClick={processAndGenerate} className="flex min-w-[220px] items-center justify-center gap-2 rounded-lg bg-blue-600 px-5 py-3 font-semibold text-white disabled:bg-slate-300 disabled:text-slate-600">{busy && <LoaderCircle className="h-5 w-5 animate-spin"/>}{executing ? "Generating reports…" : busy ? "Validating…" : execution ? "Reports generated" : result ? "Replace files to continue" : "Process & Generate"}</button></section>
        {error && <div role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-800">{error}{outcomeUnknown && <a className="ml-3 underline" href="#processing-history">Review processing history</a>}</div>}
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">{[["Sales records",result?.sales.rows ?? "—"],["Returns records",result?.returns.rows ?? "—"],["Reconciliation",result ? result.financial_reconciliation ? "Passed" : "Review" : "—"],["Report status",status]].map(([label,value])=><div key={label} className="rounded-xl border border-blue-100 bg-white p-3"><p className="text-xs text-slate-500">{label}</p><p className="text-lg font-bold">{value}</p></div>)}</div>
        <div className="grid items-start gap-3 lg:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
          <section className="rounded-xl border border-slate-200 bg-white p-3"><h2 className="mb-3 font-bold">Daily Revenue Report · PNG preview</h2>{execution && !previewFailed ? (
            // Existing batch-bound, integrity-checked local report proxy.
            // eslint-disable-next-line @next/next/no-img-element
            <img src={reportUrl(execution,"image")} alt="Generated daily revenue report" onError={()=>setPreviewFailed(true)} className="mx-auto h-auto w-full max-w-4xl rounded-md border border-slate-200"/>
          ) : <div className="flex min-h-72 items-center justify-center rounded-lg bg-slate-50 text-sm text-slate-500">{previewFailed ? "Preview unavailable. Use Download PNG or review batch history." : "Generated revenue report will appear here."}</div>}</section>
          <div className="space-y-3">
            <section className="space-y-4 rounded-xl border border-slate-200 bg-white p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div><h2 className="font-bold text-emerald-800">WhatsApp Connection</h2><p className="text-xs text-slate-500">Personal account · test mode</p></div>
                <span className={`rounded-full px-3 py-1 text-xs font-semibold ${
      whatsappConnected
        ? "bg-emerald-100 text-emerald-800"
        : "bg-amber-100 text-amber-900"
    }`}>
      {whatsappChecking
        ? "Checking connection..."
        : whatsappConnected
          ? "WhatsApp connected"
          : "Not connected to delivery service"}
    </span>
              </div>

              <button
                type="button"
                disabled={whatsappChecking || busy}
                onClick={() => void refreshWhatsApp()}
                className="block w-full rounded-lg border border-emerald-600 px-3 py-2 text-center text-sm font-semibold text-emerald-800 disabled:opacity-50"
              >
                {whatsappChecking
                  ? "Checking WhatsApp..."
                  : "Refresh WhatsApp connection"}
              </button>

              {whatsappError && (
                <p role="alert" className="text-xs text-red-700">
                  {whatsappError}
                </p>
              )}

              <p className="text-xs text-slate-500">
                Only authorized test destinations are displayed.
              </p>

              <div className="flex items-center justify-between"><h3 className="text-sm font-semibold">Test destination groups</h3><span className="text-xs text-slate-500">{groups.length} selected</span></div>

              <div className="space-y-2">
                {options.map(group => (
                  <div
                    key={group}
                    className="flex items-center gap-2 rounded-lg border border-slate-200 p-2 text-sm"
                  >
                    <label className="flex min-w-0 flex-1 items-center gap-2">
                      <input
                        type="checkbox"
                        disabled={busy || !whatsappConnected}
                        checked={groups.includes(group)}
                        onChange={event => chooseGroups(
                          event.target.checked
                            ? [...groups, group]
                            : groups.filter(item => item !== group)
                        )}
                      />

                      <span className="break-all">
                        {groupNames[group]}
                      </span>
                    </label>

                    <span className="text-xs text-emerald-700">
                      Authorized
                    </span>
                  </div>
                ))}

                {!options.length && (
                  <p className="text-xs text-slate-500">
                    No authorized groups available.
                  </p>
                )}
              </div>

              <div className="flex gap-2"><button type="button" disabled={busy} onClick={()=>chooseGroups([...options])} className="rounded border border-slate-300 px-3 py-1 text-xs">Select all</button><button type="button" disabled={busy} onClick={()=>chooseGroups([])} className="rounded border border-slate-300 px-3 py-1 text-xs">Clear selection</button></div>
              <fieldset className="space-y-2 border-t border-slate-200 pt-3"><legend className="text-sm font-semibold">Delivery settings</legend>
                <label className="flex items-center gap-2 text-sm"><input type="checkbox" disabled={busy} checked={autoPlan} onChange={event=>{setAutoPlan(event.target.checked);setPlan([]);savePreferences(options,groups,event.target.checked,caption);}}/>Automatically prepare delivery plan after generation</label>
                <p className="text-xs text-slate-500">Controlled fictional test sending only. The displayed business report is not sent.</p>
              </fieldset>
              <label className="block text-sm font-semibold" htmlFor="whatsapp-caption">Message caption</label><textarea id="whatsapp-caption" value={caption} maxLength={500} rows={2} disabled={busy} onChange={event=>{setCaption(event.target.value);setPlan([]);savePreferences(options,groups,autoPlan,event.target.value);}} className="w-full rounded-lg border border-slate-300 p-2 text-sm"/>
              <div className="rounded-lg bg-slate-100 p-3 text-sm"><p className="font-semibold">{execution ? `Daily revenue report · ${execution.report_date}.png` : "Report attachment pending"}</p><p className="mt-2 whitespace-pre-wrap break-words">{caption}</p><p className="mt-1 text-xs text-slate-500">Caption preview only; paste manually when sharing.</p></div>
              <button type="button" disabled={!execution || !groups.length || busy} onClick={()=>{setPlan([...groups]);record(`Test delivery plan prepared for ${groups.length} destinations; nothing sent`);}} className="w-full rounded-lg bg-emerald-700 p-3 font-semibold text-white disabled:opacity-40">Prepare selected groups (test)</button>
              
<button
  type="button"
  disabled={
    deliveryTesting ||
    busy ||
    executing ||
    !whatsappConnected ||
    !groups.length
  }
  onClick={() => void runDeliveryTest()}
  className="w-full rounded-lg bg-blue-600 p-3 text-sm font-semibold text-white disabled:bg-slate-200 disabled:text-slate-500"
>
  {deliveryTesting
    ? "Testing delivery..."
    : `Test delivery to ${groups.length} selected groups`}
</button>

<button
  type="button"
  disabled={
    deliveryTesting ||
    busy ||
    executing ||
    !whatsappConnected ||
    groups.length !== 1 ||
    groups[0] !== "120363414428655832@g.us"
  }
  onClick={() => void runDeliveryTest(true)}
  className="w-full rounded-lg bg-emerald-700 p-3 text-sm font-semibold text-white disabled:opacity-40"
>
  Review & Send Fictional PNG
</button>


              <div className="space-y-1 border-t border-slate-200 pt-3"><h3 className="text-sm font-semibold">Delivery activity</h3>{groups.length ? groups.map(group=><div key={group} className="flex justify-between gap-2 text-xs"><span className="break-all">{groupNames[group] || "Test group"}</span><span className="shrink-0 text-slate-500">{deliveryResults[group] || (plan.includes(group) ? "Planned - not sent" : "Waiting")}</span></div>):<p className="text-xs text-slate-500">No destinations selected.</p>}</div>
              <DeliveryHistory refreshKey={deliveryHistoryVersion} />
              {execution && files.sales && files.returns && <DemoWhatsAppShare key={execution.batch_id} execution={execution} sales={files.sales} returns={files.returns}/>}
            </section>
          <section className="rounded-xl border border-slate-200 bg-white p-4"><h2 className="mb-3 font-bold">Report downloads</h2><div className="grid grid-cols-2 gap-2">{([ ["formula","Formula Excel"],["values","Values Excel"],["png","Download PNG"] ] as const).map(([kind,label])=>execution?<a key={kind} href={reportUrl(execution,kind)} className="rounded-lg border border-emerald-600 p-3 text-center text-sm font-semibold text-emerald-800">{label}</a>:<span key={kind} className="rounded-lg bg-slate-100 p-3 text-center text-sm text-slate-400">{label}</span>)}</div></section>
          {result && <details className="rounded-xl border border-slate-200 bg-white p-3" open={result.status!=="VALIDATED"}><summary className="cursor-pointer text-sm font-semibold">Validation details</summary><div className="mt-2 space-y-1 text-xs"><p>Report-day sales: {result.sales.report_day_rows} · Returns: {result.returns.report_day_rows}</p><p>Summary rows removed: {result.summary_rows_removed} · VAT columns excluded: {result.excluded_sales_columns.length}</p><p>Mapping approval: {result.mapping_approval}</p><p>Mapping issues: {result.mapping_issues.length}</p>{result.mapping_issues.map(issue=><p key={`${issue.dataset}-${issue.location}`}>{issue.dataset}: {issue.location} · {issue.status} · {issue.transaction_count}</p>)}{result.warnings.map(warning=><p key={warning} className="text-amber-800">{warning}</p>)}</div></details>}
          </div>
        </div>
        <InlineHistory />
        <section className="rounded-xl border border-slate-200 bg-white p-3"><h2 className="text-sm font-bold">Activity log</h2>{activity.length ? <div className="mt-2 flex flex-wrap gap-3 text-xs text-slate-600">{activity.map((message,i)=><span key={i} className="flex items-center gap-1"><CheckCircle2 className="h-4 w-4 text-blue-600"/>{message}</span>)}</div>:<p className="text-xs text-slate-500">No activity in this workspace yet.</p>}</section>
        <p className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">Development only — source completeness and business approval unverified. Automatic distribution disabled. Share only original fictional fixtures with your own test chat.</p>
      </main>

    </div>
  );
}
