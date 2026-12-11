"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { z } from "zod";
import Link from "next/link";
import { FileSpreadsheet, Smartphone, Users, CheckCircle2, ShieldCheck } from "lucide-react";

const identity = z.string().regex(/^[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$/);
const labelSchema = z.string().trim().min(1).max(80);
const publicAccount = z.object({ id: identity, label: labelSchema }).strict();
const accountSchema = publicAccount.extend({
  status: z.enum(["disconnected", "initializing", "qr_ready", "authenticated", "ready", "auth_failure", "error", "disconnecting"]),
  connected: z.boolean(), authenticated: z.boolean(), qrReady: z.boolean(), initializing: z.boolean(),
}).strict().refine(a => a.connected === (a.status === "ready") && (!a.connected || a.authenticated) && (!a.qrReady || (a.status === "qr_ready" && !a.authenticated)));
const listSchema = z.object({ accounts: z.array(accountSchema), activeAccountId: identity.nullable() }).strict().refine(value => {
  const ids = new Set(value.accounts.map(a => a.id));
  return ids.size === value.accounts.length && (value.activeAccountId === null || ids.has(value.activeAccountId));
});
const createSchema = z.object({ account: publicAccount }).strict();
const statusSchema = z.object({ account: accountSchema }).strict();
const statusDisplay: Record<z.infer<typeof accountSchema>["status"], { label: string; color: string }> = {
  ready: { label: "Connected", color: "bg-emerald-50 text-emerald-800" },
  disconnected: { label: "Disconnected", color: "bg-slate-100 text-slate-700" },
  initializing: { label: "Connecting", color: "bg-blue-50 text-blue-800" },
  qr_ready: { label: "Authentication required", color: "bg-amber-50 text-amber-900" },
  authenticated: { label: "Authenticated", color: "bg-blue-50 text-blue-800" },
  disconnecting: { label: "Disconnecting", color: "bg-amber-50 text-amber-900" },
  auth_failure: { label: "Authentication failed", color: "bg-red-50 text-red-800" },
  error: { label: "Connection error", color: "bg-red-50 text-red-800" },
};
type RowCheck = { pending: boolean; error: string; checkedAt?: string };
const endpoint = "/api/whatsapp/accounts";
const requestHeaders = { "X-Import-Request": "1" };


export default function WhatsAppAccountsPage() {
  const [accounts, setAccounts] = useState<z.infer<typeof accountSchema>[] | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [formOpen, setFormOpen] = useState(false);
  const [label, setLabel] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [uncertain, setUncertain] = useState(false);
  const lock = useRef(false);
  const requestRef = useRef<AbortController | null>(null);
  const mounted = useRef(false);
  const statusRequests = useRef(new Map<string, AbortController>());
  const [rowChecks, setRowChecks] = useState<Record<string, RowCheck>>({});

  const cancelStatusRequests = useCallback(() => {
    for (const controller of statusRequests.current.values()) controller.abort();
    statusRequests.current.clear();
  }, []);

  const refresh = useCallback(async () => {
    if (lock.current) return;
    requestRef.current?.abort();
    cancelStatusRequests();
    setRowChecks({});
    const controller = new AbortController();
    requestRef.current = controller;
    setLoading(true);
    setError("");
    setAccounts(null);
    try {
      const response = await fetch(endpoint, {
        headers: requestHeaders, cache: "no-store", redirect: "error",
        signal: AbortSignal.any([controller.signal, AbortSignal.timeout(20000)]),
      });
      if (!response.ok) throw new Error(response.status === 403 ? "Account management is disabled for this runtime." : "Account list unavailable.");
      const result = listSchema.parse(await response.json());
      if (!controller.signal.aborted && mounted.current) setAccounts(result.accounts);
    } catch (failure) {
      if (!controller.signal.aborted && mounted.current) {
        setError(failure instanceof Error && failure.message === "Account management is disabled for this runtime." ? failure.message : "Account list unavailable. Refresh to try again.");
      }
    } finally {
      if (requestRef.current === controller) requestRef.current = null;
      if (!controller.signal.aborted && mounted.current) setLoading(false);
    }
  }, [cancelStatusRequests]);

  useEffect(() => {
    mounted.current = true;
    const timer = window.setTimeout(() => void refresh(), 0);
    return () => {
      mounted.current = false;
      window.clearTimeout(timer);
      requestRef.current?.abort();
      cancelStatusRequests();
    };
  }, [refresh, cancelStatusRequests]);

  async function refreshStatus(id: string) {
    if (lock.current || requestRef.current || loading || !accounts?.some(a => a.id === id) || statusRequests.current.has(id)) return;
    const controller = new AbortController();
    statusRequests.current.set(id, controller);
    const current = () => mounted.current && !controller.signal.aborted && statusRequests.current.get(id) === controller;
    setRowChecks(previous => ({ ...previous, [id]: { ...previous[id], pending: true, error: "" } }));
    try {
      const response = await fetch(`${endpoint}/${id}/status`, {
        headers: requestHeaders, cache: "no-store", redirect: "error",
        signal: AbortSignal.any([controller.signal, AbortSignal.timeout(20000)]),
      });
      if (response.status !== 200) throw new Error("Status unavailable");
      const result = statusSchema.parse(await response.json());
      if (result.account.id !== id) throw new Error("Identity mismatch");
      if (!current()) return;
      setAccounts(previous => previous?.map(account => account.id === id ? result.account : account) ?? null);
      setRowChecks(previous => ({ ...previous, [id]: { pending: false, error: "", checkedAt: new Date().toLocaleTimeString("en-GB", { timeZone: "Asia/Colombo" }) } }));
    } catch {
      if (current()) setRowChecks(previous => ({ ...previous, [id]: { ...previous[id], pending: false, error: "Status unavailable. Last known state shown." } }));
    } finally {
      if (statusRequests.current.get(id) === controller) statusRequests.current.delete(id);
    }
  }

  async function register() {
    if (lock.current || loading || accounts === null || uncertain) return;
    const parsed = labelSchema.safeParse(label);
    if (!parsed.success) { setError("Enter an account label of 1 to 80 characters."); return; }
    lock.current = true;
    setSaving(true);
    setError("");
    setNotice("");
    let created = false;
    try {
      const response = await fetch(endpoint, {
        method: "POST", headers: { ...requestHeaders, "Content-Type": "application/json" },
        body: JSON.stringify({ label: parsed.data }), cache: "no-store", redirect: "error",
        signal: AbortSignal.timeout(25000),
      });
      if (!mounted.current) return;
      if ([400, 403, 404, 409, 422].includes(response.status)) {
        setError("Registration rejected. Check the label and runtime settings.");
        return;
      }
      if (response.status !== 201) throw new Error("Unverified registration");
      const result = createSchema.parse(await response.json());
      if (result.account.label !== parsed.data) throw new Error("Unverified label");
      if (!mounted.current) return;
      created = true;
      setLabel("");
      setFormOpen(false);
      setNotice("Account registered. Refreshing the account list.");
    } catch {
      if (mounted.current) {
        setUncertain(true);
        cancelStatusRequests();
        setRowChecks({});
        setAccounts(null);
        setNotice("Registration outcome unverified. Refresh the list and review the accounts before allowing another registration.");
      }
    } finally {
      lock.current = false;
      if (mounted.current) {
        setSaving(false);
        if (created) void refresh();
      }
    }
  }

  const blocked = loading || saving || accounts === null || uncertain;
  return (
    <div className="min-h-screen bg-slate-100 text-slate-900">
      <header className="flex flex-wrap items-center justify-between gap-3 bg-[#102b50] px-5 py-3 text-white">
        <div className="flex items-center gap-3">
          <span className="rounded-lg bg-blue-600 p-2"><FileSpreadsheet className="h-6 w-6" aria-hidden="true" /></span>
          <strong>INFINITE BI <span className="font-normal text-blue-100">AUTOMATION HUB</span></strong>
        </div>
        <span className="rounded-md bg-amber-50 px-3 py-2 text-xs font-semibold text-amber-900">Development Only</span>
      </header>
      <main className="mx-auto max-w-[1800px] space-y-3 p-4 lg:p-5">
        <Link href="/imports" className="inline-block rounded-lg border border-blue-300 bg-white px-3 py-2 text-sm font-semibold text-blue-700">Back to daily reporting</Link>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-2xl font-bold">WhatsApp Account Management</h1>
            <p className="text-sm text-slate-600">Manage independent WhatsApp account sessions.</p>
          </div>
          <button type="button" disabled={blocked} onClick={() => { setFormOpen(true); setNotice(""); setError(""); }} className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white disabled:bg-slate-300 disabled:text-slate-600">Add account</button>
        </div>
        {error && <p role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-800">{error}</p>}
        {notice && <p role="status" className="rounded-lg border border-blue-100 bg-white p-3 text-sm text-slate-700">{notice}</p>}
        {uncertain && accounts !== null && !loading && (
          <button type="button" onClick={() => { setUncertain(false); setLabel(""); setFormOpen(false); setNotice(""); }} className="rounded-lg border border-amber-400 bg-amber-50 px-3 py-2 text-sm text-amber-900">I reviewed the refreshed account list</button>
        )}
        {formOpen && (
          <form onSubmit={event => { event.preventDefault(); void register(); }} className="space-y-3 rounded-xl border border-slate-200 bg-white p-4">
            <label htmlFor="account-label" className="block text-sm font-semibold">Account label</label>
            <input id="account-label" required maxLength={80} value={label} disabled={saving || uncertain} onChange={event => setLabel(event.target.value)} className="w-full max-w-md rounded-lg border border-slate-300 px-3 py-2 text-sm" />
            <div className="flex flex-wrap gap-2">
              <button type="submit" disabled={blocked || !label.trim()} className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white disabled:opacity-50">{saving ? "Registering…" : "Register account"}</button>
              <button type="button" disabled={saving} onClick={() => { setFormOpen(false); setLabel(""); }} className="rounded-lg border border-slate-300 px-3 py-2 text-sm">Cancel</button>
            </div>
          </form>
        )}
        <div className="grid gap-3 sm:grid-cols-3">
          {[
            { label: "Total accounts", Icon: Users, count: accounts?.length },
            { label: "Connected accounts", Icon: CheckCircle2, count: accounts?.filter(a => a.connected).length },
            { label: "Disconnected accounts", Icon: Smartphone, count: accounts?.filter(a => a.status === "disconnected").length },
          ].map(({ label, Icon, count }) => (
            <section key={label} className="rounded-xl border border-blue-100 bg-white p-4">
              <div className="flex items-center gap-2 text-sm text-slate-600"><Icon className="h-5 w-5" aria-hidden="true" />{label}</div>
              <p className="mt-2 text-2xl font-bold">{count ?? (loading ? "Loading…" : "Unavailable")}</p>
            </section>
          ))}
        </div>
        <p className="text-xs text-slate-600">Counts reflect the last successfully retrieved states. Refresh an account to check its current status.</p>
        <section aria-labelledby="registered-accounts" className="space-y-3 rounded-xl border border-slate-200 bg-white p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 id="registered-accounts" className="font-bold">Registered accounts</h2>
            <button type="button" disabled={loading || saving} onClick={() => void refresh()} className="rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-700 disabled:opacity-50">{loading ? "Loading…" : "Refresh"}</button>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-100 text-slate-700">
                <tr>{["Account", "Connection status", "Actions"].map(label => <th key={label} scope="col" className="p-3">{label}</th>)}</tr>
              </thead>
              <tbody>
                {accounts?.map(account => (
                  <tr key={account.id} className="border-t border-slate-200">
                    <td className="p-3 break-words font-medium">{account.label}</td>
                    <td className="space-y-1 p-3">
                      <span className={`inline-block rounded-full px-3 py-1 text-xs font-semibold ${statusDisplay[account.status].color}`}>{statusDisplay[account.status].label}</span>
                      <p className="text-xs text-slate-600">Authenticated: {account.authenticated ? "Yes" : "No"}</p>
                      {account.initializing && <p className="text-xs text-blue-700">Initialization in progress</p>}
                      {rowChecks[account.id]?.checkedAt && <p className="text-xs text-slate-500">Last checked: {rowChecks[account.id].checkedAt} (Sri Lanka)</p>}
                      {rowChecks[account.id]?.error && <p role="alert" className="text-xs text-red-700">{rowChecks[account.id].error}</p>}
                    </td>
                    <td className="space-y-1 p-3">
                      <button type="button" aria-label={`Refresh status for ${account.label}`} disabled={loading || saving || rowChecks[account.id]?.pending} onClick={() => void refreshStatus(account.id)} className="rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-700 disabled:opacity-50">{rowChecks[account.id]?.pending ? "Checking…" : "Refresh status"}</button>
                      <p className="text-xs text-slate-500">Connection controls pending</p>
                    </td>
                  </tr>
                ))}
                {(!accounts || accounts.length === 0) && <tr><td colSpan={3} className="p-6 text-center text-slate-600">{loading ? "Loading accounts…" : accounts === null ? "Account list unavailable." : "No registered accounts."}</td></tr>}
              </tbody>
            </table>
          </div>
        </section>
        <section className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
          <h2 className="flex items-center gap-2 font-semibold"><ShieldCheck className="h-5 w-5" aria-hidden="true" />Account management mode</h2>
          <p className="mt-1">Registration creates an account record only. This page does not connect accounts or send messages. Connection controls will be enabled in a later phase.</p>
        </section>
      </main>
    </div>
  );
}
