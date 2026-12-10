"use client";

import { useRef, useState } from "react";

type Candidate = {
  business_date: string;
  run_id: number;
  sales_rows: number;
  returns_rows: number;
  sales_cents: number;
  returns_cents: number;
  revenue_cents: number;
  latest_transaction: string | null;
  status: "UNCONFIRMED" | "PROVISIONAL" | "CONFIRMED_CLOSING";
};

type CandidateResponse = {
  business_date: string;
  registry_initialized: boolean;
  confirmed_run_id: number | null;
  total: number;
  candidates: Candidate[];
};

type Verification = Omit<Candidate, "status"> & {
  batch_id: string;
  archive_integrity_verified: true;
  transaction_replay_verified: true;
  source_completeness_verified: false;
  distribution_enabled: false;
};

type Confirmation = Verification & {
  status: "CONFIRMED_CLOSING";
  user_source_confirmed: true;
  confirmed_at_utc: string;
};

function money(cents: number) {
  return new Intl.NumberFormat("en-LK", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(cents / 100);
}

export function HistoricalClosingManagement({
  initialDate,
  disabled = false,
}: {
  initialDate: string;
  disabled?: boolean;
}) {
  const [businessDate, setBusinessDate] = useState("");
  const [candidates, setCandidates] =
    useState<CandidateResponse | null>(null);

  const [selected, setSelected] = useState<number | null>(null);
  const [verified, setVerified] = useState<Verification | null>(null);
  const [approved, setApproved] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [outcomeUnknown, setOutcomeUnknown] = useState(false);

  const lock = useRef(false);

  async function request<T>(payload: Record<string, unknown>): Promise<T> {
    const response = await fetch("/api/imports/historical", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-Import-Request": "1",
      },
      body: JSON.stringify(payload),
      cache: "no-store",
      redirect: "error",
    });

    const data = await response.json();

    if (!response.ok) {
      throw new Error(data.error || "Historical request failed.");
    }

    return data as T;
  }

  function resetSelection() {
    setSelected(null);
    setVerified(null);
    setApproved(false);
    setMessage("");
    setError("");
  }

  async function loadCandidates() {
    if (lock.current || disabled || !businessDate) return;

    lock.current = true;
    setBusy(true);
    resetSelection();
    setCandidates(null);

    try {
      const result = await request<CandidateResponse>({
        action: "candidates",
        business_date: businessDate,
      });

      if (
        result.business_date !== businessDate ||
        result.total !== result.candidates.length ||
        result.candidates.some(
          item => item.business_date !== businessDate
        )
      ) {
        throw new Error("Historical candidate identity mismatch.");
      }

      setCandidates(result);
      setOutcomeUnknown(false);
      setMessage(`${result.total} historical snapshots found.`);

    } catch (failure) {
      setError(
        failure instanceof Error
          ? failure.message
          : "Candidate retrieval failed."
      );
    } finally {
      lock.current = false;
      setBusy(false);
    }
  }

  async function verify() {
    if (
      lock.current ||
      disabled ||
      outcomeUnknown ||
      selected === null ||
      !candidates
    ) return;

    lock.current = true;
    setBusy(true);
    setVerified(null);
    setApproved(false);
    setError("");
    setMessage("");

    try {
      const result = await request<Verification>({
        action: "verify",
        business_date: businessDate,
        run_id: selected,
      });

      if (
        result.run_id !== selected ||
        result.business_date !== businessDate ||
        result.archive_integrity_verified !== true ||
        result.transaction_replay_verified !== true
      ) {
        throw new Error("Historical verification mismatch.");
      }

      setVerified(result);
      setMessage("Archive and transaction replay verified.");

    } catch (failure) {
      setError(
        failure instanceof Error
          ? failure.message
          : "Historical verification failed."
      );
    } finally {
      lock.current = false;
      setBusy(false);
    }
  }

  async function confirm() {
    if (
      lock.current ||
      disabled ||
      outcomeUnknown ||
      !approved ||
      !verified ||
      selected !== verified.run_id ||
      businessDate !== verified.business_date ||
      !candidates?.registry_initialized ||
      candidates.confirmed_run_id !== null ||
      businessDate >= initialDate
    ) return;

    lock.current = true;
    setBusy(true);
    setError("");
    setMessage("");

    try {
      const result = await request<Confirmation>({
        action: "confirm",
        business_date: businessDate,
        run_id: selected,
        source_confirmed: true,
      });

      if (
        result.status !== "CONFIRMED_CLOSING" ||
        result.run_id !== selected ||
        result.business_date !== businessDate ||
        result.user_source_confirmed !== true ||
        result.distribution_enabled !== false
      ) {
        throw new Error("Closing confirmation identity mismatch.");
      }

      setCandidates(previous =>
        previous ? {
          ...previous,
          confirmed_run_id: result.run_id,
          candidates: previous.candidates.map(item =>
            item.run_id === result.run_id
              ? { ...item, status: "CONFIRMED_CLOSING" }
              : item
          ),
        } : null
      );

      setApproved(false);
      setMessage(`Snapshot #${result.run_id} confirmed as closing.`);

    } catch (failure) {
      setOutcomeUnknown(true);
      setApproved(false);
      setVerified(null);
      setError(
        `${failure instanceof Error
          ? failure.message
          : "Confirmation failed."} Reload candidates before retrying.`
      );
    } finally {
      lock.current = false;
      setBusy(false);
    }
  }

  const blocked = busy || disabled;

  return (
    <details className="rounded-xl border border-slate-200 bg-white p-4">
      <summary className="cursor-pointer font-bold">
        Historical Closing Management
      </summary>

      <div className="mt-4 space-y-4">

        <p className="text-xs text-slate-600">
          Select a historical business date and verify its source archive
          before confirming the closing snapshot.
        </p>

        <div className="flex flex-wrap items-end gap-3">

          <div>
            <label
              htmlFor="historical-business-date"
              className="block text-xs font-semibold"
            >
              Business date
            </label>

            <input
              id="historical-business-date"
              type="date"
              value={businessDate}
              max={initialDate}
              disabled={blocked || outcomeUnknown}
              onChange={event => {
                resetSelection();
                setCandidates(null);
                setBusinessDate(event.target.value);
              }}
              className="rounded-lg border border-slate-300 px-3 py-2"
            />
          </div>

          <button
            type="button"
            disabled={blocked || !businessDate}
            onClick={() => void loadCandidates()}
            className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white disabled:opacity-40"
          >
            {busy ? "Processing..." : "Load Snapshots"}
          </button>

        </div>

        {error && (
          <p role="alert" className="rounded-lg bg-red-50 p-3 text-sm text-red-800">
            {error}
          </p>
        )}

        {message && (
          <p role="status" className="rounded-lg bg-blue-50 p-3 text-sm text-blue-900">
            {message}
          </p>
        )}

        {candidates && (
          <>

            {!candidates.registry_initialized && (
              <p className="rounded-lg bg-amber-50 p-3 text-sm text-amber-900">
                Historical registry is not initialized.
                Verification is available, but closing confirmation is blocked.
              </p>
            )}

            {candidates.confirmed_run_id !== null && (
              <p className="rounded-lg bg-emerald-50 p-3 text-sm text-emerald-900">
                Confirmed closing snapshot: #{candidates.confirmed_run_id}.
                Existing confirmation cannot be overwritten.
              </p>
            )}

            <div className="overflow-x-auto">

              <table className="w-full text-left text-xs">

                <thead className="bg-slate-100 text-slate-700">
                  <tr>
                    {[
                      "Select",
                      "Snapshot",
                      "Sales",
                      "Returns",
                      "Revenue (LKR)",
                      "Latest transaction",
                      "Status",
                    ].map(label => (
                      <th key={label} className="whitespace-nowrap p-2">
                        {label}
                      </th>
                    ))}
                  </tr>
                </thead>

                <tbody>
                  {candidates.candidates.map(item => (
                    <tr key={item.run_id} className="border-b border-slate-100">

                      <td className="p-2">
                        <input
                          type="radio"
                          name="historical-snapshot"
                          aria-label={`Select snapshot ${item.run_id}`}
                          checked={selected === item.run_id}
                          disabled={blocked || outcomeUnknown}
                          onChange={() => {
                            resetSelection();
                            setSelected(item.run_id);
                          }}
                        />
                      </td>

                      <td className="p-2 font-semibold">#{item.run_id}</td>
                      <td className="p-2">{item.sales_rows}</td>
                      <td className="p-2">{item.returns_rows}</td>
                      <td className="whitespace-nowrap p-2 font-semibold">
                        {money(item.revenue_cents)}
                      </td>
                      <td className="whitespace-nowrap p-2">
                        {item.latest_transaction || "-"}
                      </td>
                      <td className="p-2">{item.status}</td>

                    </tr>
                  ))}
                </tbody>

              </table>

              {!candidates.total && (
                <p className="p-3 text-sm text-slate-500">
                  No historical snapshots found for this date.
                </p>
              )}

            </div>

            <button
              type="button"
              disabled={blocked || outcomeUnknown || selected === null}
              onClick={() => void verify()}
              className="rounded-lg border border-blue-600 px-4 py-2 text-sm font-semibold text-blue-800 disabled:opacity-40"
            >
              Verify Selected Snapshot
            </button>

          </>
        )}

        {verified && (
          <section className="space-y-3 rounded-lg border border-emerald-200 p-3">

            <h3 className="font-semibold text-emerald-900">
              Verified snapshot #{verified.run_id}
            </h3>

            <div className="grid grid-cols-2 gap-3 lg:grid-cols-3">
              {[
                ["Gross sales", money(verified.sales_cents)],
                ["Returns", money(verified.returns_cents)],
                ["Net revenue", money(verified.revenue_cents)],
              ].map(([label, value]) => (
                <div key={label} className="rounded-lg bg-slate-50 p-3">
                  <p className="text-xs text-slate-500">{label}</p>
                  <p className="font-semibold">{value}</p>
                </div>
              ))}
            </div>

            <p className="text-xs text-emerald-800">
              Archive integrity verified. Transaction replay verified.
            </p>

            <p className="rounded-lg bg-amber-50 p-3 text-xs text-amber-900">
              Archive verification does not prove SOP export completeness.
              Only confirm after checking the final business closing figures.
              Confirmed snapshots cannot currently be overwritten.
            </p>

            <label className="flex items-start gap-2 text-sm">
              <input
                type="checkbox"
                checked={approved}
                disabled={
                  blocked ||
                  outcomeUnknown ||
                  !candidates?.registry_initialized ||
                  candidates.confirmed_run_id !== null ||
                  businessDate >= initialDate
                }
                onChange={event => setApproved(event.target.checked)}
              />
              <span>
                I have checked the final SOP sales and returns exports
                and confirm that this snapshot represents the complete
                business closing for the selected date.
              </span>
            </label>

            <button
              type="button"
              disabled={
                blocked ||
                outcomeUnknown ||
                !approved ||
                !candidates?.registry_initialized ||
                candidates.confirmed_run_id !== null ||
                businessDate >= initialDate
              }
              onClick={() => void confirm()}
              className="rounded-lg bg-blue-700 px-4 py-3 text-sm font-semibold text-white disabled:opacity-40"
            >
              Confirm Business Closing
            </button>

          </section>
        )}

        <p className="text-xs text-slate-500">
          Financial review only. Distribution is disabled.
          No snapshot is automatically selected or confirmed.
        </p>

      </div>
    </details>
  );
}
