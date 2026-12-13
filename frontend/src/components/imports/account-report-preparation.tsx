"use client";

import { useRef, useState } from "react";
import { z } from "zod";
import { accountIdSchema, reportGroupIdSchema, reportPrepareInput, reportPrepareUiResult, reportSendResult } from "@/lib/schemas/account-report-preparation";

const accountsSchema = z.object({
  activeAccountId: accountIdSchema.nullable(),
  accounts: z.array(z.object({
    id: accountIdSchema, label: z.string().trim().min(1).max(80),
    status: z.string(), connected: z.boolean(), authenticated: z.boolean(),
    initializing: z.boolean(), qrReady: z.boolean(),
  }).strict()),
}).strict().refine(value => new Set(value.accounts.map(a => a.id)).size === value.accounts.length &&
  (value.activeAccountId === null || value.accounts.some(a => a.id === value.activeAccountId)));
const groupsSchema = z.object({
  id: accountIdSchema,
  groups: z.array(z.object({ id: reportGroupIdSchema, name: z.string().trim().min(1).max(256), approved: z.boolean() }).strict()).max(1000),
  approvedGroupIds: z.array(reportGroupIdSchema).max(1000),
}).strict().refine(value => new Set(value.approvedGroupIds).size === value.approvedGroupIds.length &&
  new Set(value.groups.map(g => g.id)).size === value.groups.length &&
  value.groups.every(g => g.approved === value.approvedGroupIds.includes(g.id)));
type Destination = { id: string; name: string };
const headers = { "X-Import-Request": "1" };
const messages = {
  READY_FOR_REVIEW: "Ready for review — no report sent or reserved.",
  ALREADY_SENT: "Already sent previously — duplicate delivery blocked.",
  REVIEW_REQUIRED: "Review required — investigate delivery history before proceeding.",
};

export function AccountReportPreparation({ reportDate, batchId, disabled, deliveryReviewRequired, beginDelivery, endDelivery }: {
  reportDate: string; batchId: string; disabled: boolean;
  deliveryReviewRequired: boolean; beginDelivery: () => boolean; endDelivery: (reviewRequired: boolean) => void;
}) {
  const [account, setAccount] = useState<{ id: string; label: string } | null>(null);
  const [groups, setGroups] = useState<Destination[]>([]);
  const [group, setGroup] = useState("");
  const [caption, setCaption] = useState("Daily revenue update attached.");
  const [source, setSource] = useState(false);
  const [approved, setApproved] = useState(false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [prepared, setPrepared] = useState(false);
  const [configured, setConfigured] = useState(false);
  const [finalApproval, setFinalApproval] = useState(false);
  const [sending, setSending] = useState(false);
  const lock = useRef(false);

  function clearPrepared() {
    setPrepared(false); setConfigured(false); setFinalApproval(false);
  }

  function resetReview() {
    setSource(false); setApproved(false); setMessage(""); clearPrepared();
  }

  async function load() {
    if (disabled || lock.current) return;
    lock.current = true; setBusy(true);
    setAccount(null); setGroups([]); setGroup(""); resetReview();
    try {
      const options = { headers, cache: "no-store" as const, redirect: "error" as const, signal: AbortSignal.timeout(35000) };
      const list = await fetch("/api/whatsapp/accounts", options);
      if (!list.ok) throw new Error();
      const result = accountsSchema.parse(await list.json());
      const active = result.accounts.find(a => a.id === result.activeAccountId);
      if (!active || active.status !== "ready" || !active.connected || !active.authenticated || active.initializing) throw new Error();
      const response = await fetch(`/api/whatsapp/accounts/${active.id}/groups`, options);
      if (!response.ok) throw new Error();
      const data = groupsSchema.parse(await response.json());
      if (data.id !== active.id) throw new Error();
      const latest = await fetch("/api/whatsapp/accounts", options);
      if (!latest.ok) throw new Error();
      const verified = accountsSchema.parse(await latest.json());
      if (verified.activeAccountId !== active.id || !verified.accounts.some(a => a.id === active.id && a.status === "ready" && a.connected && a.authenticated && !a.initializing)) throw new Error();
      setAccount({ id: active.id, label: active.label });
      setGroups(data.groups.filter(g => g.approved && g.name.toLowerCase() !== "test").map(g => ({ id: g.id, name: g.name })));
    } catch {
      setMessage("Active V2 account or groups unavailable. Check WhatsApp Accounts and refresh.");
    } finally { lock.current = false; setBusy(false); }
  }

  async function prepare() {
    if (disabled || lock.current || !account || !groups.some(g => g.id === group) || !source || !approved) return;
    const input = reportPrepareInput.safeParse({ report_date: reportDate, batch_id: batchId, group_id: group, caption, approved, source_confirmed: source });
    if (!input.success) { setMessage("Invalid report preparation details."); return; }
    lock.current = true; setBusy(true); setMessage(""); clearPrepared();
    try {
      const response = await fetch(`/api/whatsapp/accounts/${account.id}/report-prepare`, {
        method: "POST", headers: { ...headers, "Content-Type": "application/json" }, body: JSON.stringify(input.data),
        cache: "no-store", redirect: "error", signal: AbortSignal.timeout(70000),
      });
      if (!response.ok) throw new Error();
      const result = reportPrepareUiResult.parse(await response.json());
      if (result.id !== account.id || result.group_id !== group || result.batch_id !== batchId) throw new Error();
      setMessage(messages[result.preparation_status]);
      setPrepared(result.preparation_status === "READY_FOR_REVIEW");
      setConfigured(result.delivery_configured === true && result.preparation_status === "READY_FOR_REVIEW");
    } catch {
      setMessage("Preparation rejected or unverified. Refresh the account and review the report and destination.");
      setAccount(null); setGroups([]); setGroup("");
    } finally { setSource(false); setApproved(false); lock.current = false; setBusy(false); }
  }

  async function send() {
    if (disabled || lock.current || deliveryReviewRequired || !prepared || !configured || !finalApproval || !account || !groups.some(g => g.id === group)) return;
    const input = reportPrepareInput.safeParse({ report_date: reportDate, batch_id: batchId, group_id: group, caption, approved: true, source_confirmed: true });
    if (!input.success || !beginDelivery()) return;
    lock.current = true; setSending(true); clearPrepared(); setMessage("");
    let reviewRequired = true;
    try {
      const response = await fetch(`/api/whatsapp/accounts/${account.id}/report-send`, {
        method: "POST", headers: { ...headers, "Content-Type": "application/json" }, body: JSON.stringify(input.data),
        cache: "no-store", redirect: "error", signal: AbortSignal.timeout(160000),
      });
      if (!response.ok) throw new Error();
      const result = reportSendResult.parse(await response.json());
      if (result.id !== account.id || result.group_id !== group || result.batch_id !== batchId) throw new Error();
      reviewRequired = result.delivery_status === "REVIEW_REQUIRED";
      setMessage(result.delivery_status === "SENT" ? "Report sent — delivery receipt verified." : result.delivery_status === "ALREADY_SENT" ? messages.ALREADY_SENT : messages.REVIEW_REQUIRED);
    } catch {
      setMessage("Delivery outcome unverified — review WhatsApp and delivery history. Do not retry.");
    } finally {
      setSource(false); setApproved(false); lock.current = false; setSending(false); endDelivery(reviewRequired);
    }
  }

  const blocked = disabled || busy || sending;
  return (
    <section className="space-y-3 rounded-lg border border-blue-200 bg-white p-3">
      <h3 className="font-semibold text-blue-900">V2 account report preparation</h3>
      <p className="text-xs text-slate-600">Preparation does not send or reserve a report. Select the active account in WhatsApp Accounts. Delivery requires separate final confirmation.</p>
      <button type="button" disabled={blocked} onClick={() => void load()} className="rounded-lg border border-blue-600 px-3 py-2 text-sm text-blue-800 disabled:opacity-40">Refresh active account and approved groups</button>
      {account && <>
        <p className="text-sm font-semibold">Active account: {account.label}</p>
        <label className="block text-sm">Destination group
          <select value={group} disabled={blocked} onChange={event => { setGroup(event.target.value); resetReview(); }} className="block w-full rounded-lg border border-slate-300 p-2">
            <option value="">Select approved group</option>
            {groups.map(g => <option key={g.id} value={g.id}>{g.name} ({g.id})</option>)}
          </select>
        </label>
        {!groups.length && <p className="text-xs text-slate-600">No approved groups available.</p>}
        <label className="block text-sm">Preparation caption
          <textarea value={caption} maxLength={500} disabled={blocked} onChange={event => { setCaption(event.target.value); resetReview(); }} className="block w-full rounded-lg border border-slate-300 p-2"/>
        </label>
        <label className="flex gap-2 text-sm"><input type="checkbox" checked={source} disabled={blocked} onChange={event => { setSource(event.target.checked); setMessage(""); clearPrepared(); }}/>I have checked the report source and preview.</label>
        <label className="flex gap-2 text-sm"><input type="checkbox" checked={approved} disabled={blocked} onChange={event => { setApproved(event.target.checked); setMessage(""); clearPrepared(); }}/>I confirm this recipient and internal report sharing are company-approved.</label>
        <button type="button" disabled={blocked || !group || !caption.trim() || !source || !approved} onClick={() => void prepare()} className="rounded-lg bg-blue-700 px-4 py-2 text-sm font-semibold text-white disabled:opacity-40">Prepare report for review</button>
      </>}
      {prepared && <p role="status" className="text-xs text-slate-600">{configured ? "Delivery configured locally. Backend checks are repeated before sending." : "Direct V2 delivery is disabled."}</p>}
      {prepared && configured && !deliveryReviewRequired && <>
        <label className="flex gap-2 text-sm"><input type="checkbox" checked={finalApproval} disabled={blocked} onChange={event => setFinalApproval(event.target.checked)}/>I confirm the reviewed report, source and approved destination, and authorize sending this report now.</label>
        <button type="button" disabled={blocked || !finalApproval} onClick={() => void send()} className="rounded-lg bg-emerald-700 px-4 py-2 text-sm font-semibold text-white disabled:opacity-40">Send Report</button>
      </>}
      {sending && <p role="status" className="text-sm">Sending report — do not close or refresh this page.</p>}
      {deliveryReviewRequired && <p role="alert" className="text-sm text-amber-900">Delivery review required. Further V2 sending is blocked in this workspace. Check WhatsApp and delivery history.</p>}
      {busy && <p role="status" className="text-sm">Checking...</p>}
      {message && <p role="status" className="text-sm text-slate-700">{message}</p>}
    </section>
  );
}
