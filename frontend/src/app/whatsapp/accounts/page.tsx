"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { z } from "zod";
import Link from "next/link";
import Image from "next/image";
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
const qrImageSchema = z.discriminatedUnion("qrAvailable", [
  z.object({ id: identity, qrAvailable: z.literal(true), image: z.string().max(262144).regex(/^data:image\/png;base64,[A-Za-z0-9+/]+={0,2}$/) }).strict(),
  z.object({ id: identity, qrAvailable: z.literal(false), image: z.null() }).strict(),
]);
type QRPanel = { id: string; image: string | null; pending: boolean; message: string };
const selectionSchema = z.object({ activeAccount: publicAccount }).strict();
const groupIdentity = z.string().max(100).regex(/^[0-9]+(?:-[0-9]+)?@g\.us$/).refine(value => !/\s/.test(value));
const groupListSchema = z.object({ id: identity, groups: z.array(z.object({ id: groupIdentity, name: z.string().min(1).max(256).refine(name => Boolean(name.trim())), approved: z.boolean() }).strict()).max(1000), approvedGroupIds: z.array(groupIdentity).max(1000) }).strict().refine(value => {
  const approved = new Set(value.approvedGroupIds);
  return approved.size === value.approvedGroupIds.length && new Set(value.groups.map(group => group.id)).size === value.groups.length && value.groups.every(group => group.approved === approved.has(group.id));
});
const groupPermissionSchema = z.object({ id: identity, groupId: groupIdentity, approved: z.boolean() }).strict();
type GroupList = z.infer<typeof groupListSchema>;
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
type ConnectionAction = "connect" | "disconnect" | "reconnect";
type OperationState = { action: ConnectionAction; pending: boolean; review: boolean; message: string };
const operationTimeouts: Record<ConnectionAction, number> = { connect: 225000, disconnect: 90000, reconnect: 285000 };
const actionLabels: Record<ConnectionAction, string> = { connect: "Connect", disconnect: "Disconnect", reconnect: "Reconnect" };

function allowedAction(account: z.infer<typeof accountSchema>, action: ConnectionAction) {
  if (account.initializing || account.status === "initializing" || account.status === "disconnecting") return false;
  if (action === "connect") return account.status === "disconnected";
  if (action === "disconnect") return account.status !== "disconnected";
  return true;
}

type RowCheck = { pending: boolean; error: string; checkedAt?: string };
const endpoint = "/api/whatsapp/accounts";
const requestHeaders = { "X-Import-Request": "1" };


export default function WhatsAppAccountsPage() {
  const [accounts, setAccounts] = useState<z.infer<typeof accountSchema>[] | null>(null);
  const [activeAccountId, setActiveAccountId] = useState<string | null>(null);
  const [selecting, setSelecting] = useState(false);
  const [selectionReview, setSelectionReview] = useState(false);
  const [groupData, setGroupData] = useState<GroupList | null>(null);
  const [groupBusy, setGroupBusy] = useState(false);
  const [groupMessage, setGroupMessage] = useState("");
  const [groupReview, setGroupReview] = useState<Record<string, boolean>>({});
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
  const operations = useRef(new Map<string, ConnectionAction>());
  const reviewRequired = useRef(new Set<string>());
  const reviewedStatus = useRef(new Set<string>());
  const [operationStates, setOperationStates] = useState<Record<string, OperationState>>({});
  const [reviewReady, setReviewReady] = useState<Record<string, boolean>>({});

  const [qrPanel, setQRPanel] = useState<QRPanel | null>(null);
  const qrTarget = useRef<string | null>(null);
  const qrRequest = useRef<AbortController | null>(null);
  const qrExpiry = useRef<number | null>(null);
  const qrPollTimer = useRef<number | null>(null);
  const cancelQR = useCallback(() => {
    const id = qrTarget.current;
    const controller = qrRequest.current;
    controller?.abort();
    qrRequest.current = null;
    if (qrExpiry.current !== null) window.clearTimeout(qrExpiry.current);
    if (qrPollTimer.current !== null) window.clearTimeout(qrPollTimer.current);
    qrExpiry.current = null;
    qrPollTimer.current = null;
    qrTarget.current = null;
    if (id && controller && statusRequests.current.get(id) === controller) {
      statusRequests.current.delete(id);
      return id;
    }
    return null;
  }, []);
  const closeQR = useCallback(() => {
    const released = cancelQR();
    if (released) setRowChecks(previous => ({ ...previous, [released]: { ...previous[released], pending: false } }));
    setQRPanel(null);
  }, [cancelQR]);

  function showQR(id: string) {
    if (!accounts?.some(a => a.id === id) || lock.current || requestRef.current || uncertain || selectionReview || reviewRequired.current.has(id) || operations.current.get(id) === "disconnect") return;
    closeQR();
    setGroupData(previous => previous?.id === id ? null : previous);
    const controller = new AbortController();
    qrRequest.current = controller;
    qrTarget.current = id;
    const current = () => mounted.current && !controller.signal.aborted && qrRequest.current === controller && qrTarget.current === id;
    const clearExpiry = () => {
      if (qrExpiry.current !== null) window.clearTimeout(qrExpiry.current);
      qrExpiry.current = null;
    };
    const schedule = () => {
      if (current()) qrPollTimer.current = window.setTimeout(() => { void poll(); }, 3000);
    };
    async function poll() {
      if (!current()) return;
      if (lock.current || requestRef.current || reviewRequired.current.has(id) || operations.current.get(id) === "disconnect") {
        closeQR();
        return;
      }
      // Share the existing per-account read lock with manual status checks.
      if (statusRequests.current.has(id)) { schedule(); return; }
      statusRequests.current.set(id, controller);
      setRowChecks(previous => ({ ...previous, [id]: { ...previous[id], pending: true } }));
      const ownsRead = () => current() && statusRequests.current.get(id) === controller;
      let again = false;
      let statusVerified = false;
      try {
        const response = await fetch(`${endpoint}/${id}/status`, {
          headers: requestHeaders, cache: "no-store", redirect: "error",
          signal: AbortSignal.any([controller.signal, AbortSignal.timeout(20000)]),
        });
        if (response.status !== 200) throw new Error("Status unavailable");
        const result = statusSchema.parse(await response.json());
        if (result.account.id !== id) throw new Error("Identity mismatch");
        if (!ownsRead()) return;
        const account = result.account;
        statusVerified = true;
        setAccounts(previous => previous?.map(item => item.id === id ? account : item) ?? null);
        setRowChecks(previous => ({ ...previous, [id]: { pending: true, error: "", checkedAt: new Date().toLocaleTimeString("en-GB", { timeZone: "Asia/Colombo" }) } }));
        if (account.connected) { closeQR(); return; }
        const action = operations.current.get(id);
        if (["auth_failure", "error"].includes(account.status) || (account.status === "disconnected" && action !== "connect" && action !== "reconnect") || account.status === "disconnecting") {
          clearExpiry();
          setQRPanel({ id, image: null, pending: false, message: "Authentication monitoring stopped. Check account status before reconnecting." });
          return;
        }
        if (!account.qrReady || account.authenticated) {
          clearExpiry();
          setQRPanel({ id, image: null, pending: false, message: account.authenticated ? "Authenticated. Waiting for connection readiness…" : "Waiting for authentication QR…" });
          again = true;
          return;
        }
        // Keep the old image only until its independent display timer expires,
        // or until this verified read replaces it. Never extend that timer on failure.
        const qrResponse = await fetch(`${endpoint}/${id}/qr-image`, {
          headers: requestHeaders, cache: "no-store", redirect: "error",
          signal: AbortSignal.any([controller.signal, AbortSignal.timeout(20000)]),
        });
        if (qrResponse.status !== 200) throw new Error("QR unavailable");
        const qr = qrImageSchema.parse(await qrResponse.json());
        if (qr.id !== id) throw new Error("Identity mismatch");
        if (!ownsRead()) return;
        clearExpiry();
        setQRPanel({ id, image: qr.image, pending: false, message: qr.qrAvailable ? "Scan using WhatsApp Linked devices. Monitoring automatically." : "Waiting for the current QR…" });
        if (qr.qrAvailable) {
          qrExpiry.current = window.setTimeout(() => {
            if (current()) setQRPanel(previous => previous?.id === id ? { ...previous, image: null, message: "QR display cleared. Checking for a current code…" } : previous);
          }, 15000);
        }
        again = true;
      } catch {
        if (!ownsRead()) return;
        clearExpiry();
        setQRPanel({ id, image: null, pending: false, message: "Authentication monitoring paused. Refresh QR to try again." });
        if (!statusVerified) setRowChecks(previous => ({ ...previous, [id]: { ...previous[id], pending: true, error: "Status unavailable. Last known state shown." } }));
      } finally {
        if (statusRequests.current.get(id) === controller) {
          statusRequests.current.delete(id);
          if (mounted.current) setRowChecks(previous => ({ ...previous, [id]: { ...previous[id], pending: false } }));
        }
        if (again) schedule();
      }
    }
    setQRPanel({ id, image: null, pending: true, message: "Checking authentication QR…" });
    void poll();
  }

  const cancelStatusRequests = useCallback(() => {
    for (const controller of statusRequests.current.values()) controller.abort();
    statusRequests.current.clear();
  }, []);

  const refresh = useCallback(async () => {
    if (lock.current || operations.current.size) return;
    closeQR();
    setGroupData(null);
    setGroupMessage("");
    requestRef.current?.abort();
    cancelStatusRequests();
    setRowChecks({});
    reviewedStatus.current.clear();
    setReviewReady({});
    const controller = new AbortController();
    requestRef.current = controller;
    setLoading(true);
    setError("");
    setAccounts(null);
    setActiveAccountId(null);
    try {
      const response = await fetch(endpoint, {
        headers: requestHeaders, cache: "no-store", redirect: "error",
        signal: AbortSignal.any([controller.signal, AbortSignal.timeout(20000)]),
      });
      if (!response.ok) throw new Error(response.status === 403 ? "Account management is disabled for this runtime." : "Account list unavailable.");
      const result = listSchema.parse(await response.json());
      if (!controller.signal.aborted && mounted.current) {
        setAccounts(result.accounts);
        setActiveAccountId(result.activeAccountId);
      }
    } catch (failure) {
      if (!controller.signal.aborted && mounted.current) {
        setError(failure instanceof Error && failure.message === "Account management is disabled for this runtime." ? failure.message : "Account list unavailable. Refresh to try again.");
      }
    } finally {
      if (requestRef.current === controller) requestRef.current = null;
      if (!controller.signal.aborted && mounted.current) setLoading(false);
    }
  }, [cancelStatusRequests, closeQR]);

  useEffect(() => {
    mounted.current = true;
    const timer = window.setTimeout(() => void refresh(), 0);
    return () => {
      mounted.current = false;
      window.clearTimeout(timer);
      requestRef.current?.abort();
      cancelStatusRequests();
      cancelQR();
    };
  }, [refresh, cancelStatusRequests, cancelQR]);

  async function refreshStatus(id: string) {
    if (lock.current || requestRef.current || loading || !accounts?.some(a => a.id === id) || statusRequests.current.has(id)) return;
    setGroupData(previous => previous?.id === id ? null : previous);
    const controller = new AbortController();
    statusRequests.current.set(id, controller);
    const current = () => mounted.current && !controller.signal.aborted && statusRequests.current.get(id) === controller;
    reviewedStatus.current.delete(id);
    setReviewReady(previous => ({ ...previous, [id]: false }));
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
      if (qrTarget.current === id && !result.account.qrReady) closeQR();
      setAccounts(previous => previous?.map(account => account.id === id ? result.account : account) ?? null);
      if (reviewRequired.current.has(id) && !operations.current.has(id) && !result.account.initializing && !["initializing", "disconnecting"].includes(result.account.status)) {
        reviewedStatus.current.add(id);
        setReviewReady(previous => ({ ...previous, [id]: true }));
      }
      setRowChecks(previous => ({ ...previous, [id]: { pending: false, error: "", checkedAt: new Date().toLocaleTimeString("en-GB", { timeZone: "Asia/Colombo" }) } }));
    } catch {
      if (current() && qrTarget.current === id) closeQR();
      if (current()) setRowChecks(previous => ({ ...previous, [id]: { ...previous[id], pending: false, error: "Status unavailable. Last known state shown." } }));
    } finally {
      if (statusRequests.current.get(id) === controller) statusRequests.current.delete(id);
    }
  }

  async function runConnection(id: string, action: ConnectionAction) {
    const account = accounts?.find(item => item.id === id);
    if (!account || lock.current || requestRef.current || loading || uncertain || selectionReview || operations.current.has(id) || reviewRequired.current.has(id) || statusRequests.current.has(id) || rowChecks[id]?.error || !allowedAction(account, action)) return;
    if (qrTarget.current === id) closeQR();
    setGroupData(previous => previous?.id === id ? null : previous);
    operations.current.set(id, action);
    setOperationStates(previous => ({ ...previous, [id]: { action, pending: true, review: false, message: `${actionLabels[action]} in progress…` } }));
    let message = "Operation outcome unverified. Refresh status and review before retrying.";
    let needsReview = true;
    let continueQR = false;
    try {
      const response = await fetch(`${endpoint}/${id}/${action}`, {
        method: "POST", headers: { ...requestHeaders, "Content-Type": "application/json" },
        body: "{}", cache: "no-store", redirect: "error", signal: AbortSignal.timeout(operationTimeouts[action]),
      });
      if (response.status !== 200) {
        if ([400, 403, 404, 409, 422].includes(response.status)) message = "Operation rejected or conflicted. Refresh status and review before retrying.";
        return;
      }
      const result = statusSchema.parse(await response.json());
      if (result.account.id !== id) throw new Error("Identity mismatch");
      if (action === "disconnect" && (result.account.status !== "disconnected" || result.account.initializing || result.account.authenticated || result.account.qrReady)) throw new Error("Disconnection unverified");
      if (!mounted.current) return;
      // Invalidate an earlier status read before applying the operation response.
      statusRequests.current.get(id)?.abort();
      statusRequests.current.delete(id);
      setAccounts(previous => previous?.map(item => item.id === id ? result.account : item) ?? null);
      setRowChecks(previous => ({ ...previous, [id]: { pending: false, error: "", checkedAt: new Date().toLocaleTimeString("en-GB", { timeZone: "Asia/Colombo" }) } }));
      needsReview = false;
      continueQR = action !== "disconnect" && ["initializing", "qr_ready", "authenticated"].includes(result.account.status);
      message = `${actionLabels[action]} response received. ${statusDisplay[result.account.status].label}.`;
    } catch {
      // Never retry a mutation automatically.
    } finally {
      statusRequests.current.get(id)?.abort();
      statusRequests.current.delete(id);
      const reopenQR = qrTarget.current === id && continueQR && !needsReview;
      if (qrTarget.current === id) closeQR();
      operations.current.delete(id);
      if (needsReview) reviewRequired.current.add(id);
      reviewedStatus.current.delete(id);
      if (mounted.current) {
        setReviewReady(previous => ({ ...previous, [id]: false }));
        setRowChecks(previous => ({ ...previous, [id]: { ...previous[id], pending: false, error: needsReview ? "Last known state shown. Refresh status." : "" } }));
        setOperationStates(previous => ({ ...previous, [id]: { action, pending: false, review: needsReview, message } }));
        if (reopenQR) showQR(id);
      }
    }
  }

  function acknowledgeOperation(id: string) {
    if (!reviewedStatus.current.has(id) || statusRequests.current.has(id) || operations.current.has(id) || requestRef.current || lock.current) return;
    reviewRequired.current.delete(id);
    reviewedStatus.current.delete(id);
    setReviewReady(previous => ({ ...previous, [id]: false }));
    setOperationStates(previous => { const next = { ...previous }; delete next[id]; return next; });
  }

  async function selectAccount(id: string) {
    if (lock.current || requestRef.current || loading || uncertain || selectionReview || operations.current.size || reviewRequired.current.size || qrTarget.current || statusRequests.current.size || !accounts?.some(a => a.id === id) || activeAccountId === id) return;
    lock.current = true;
    setGroupData(null);
    setGroupMessage("");
    setSelecting(true);
    setSaving(true);
    setError("");
    setNotice("");
    try {
      const response = await fetch(`${endpoint}/${id}/select`, {
        method: "POST", headers: { ...requestHeaders, "Content-Type": "application/json" },
        body: "{}", cache: "no-store", redirect: "error", signal: AbortSignal.timeout(25000),
      });
      if (response.status !== 200) throw new Error("Selection unverified");
      const result = selectionSchema.parse(await response.json());
      if (result.activeAccount.id !== id) throw new Error("Identity mismatch");
      if (!mounted.current) return;
      setActiveAccountId(result.activeAccount.id);
      setNotice("Active account selection saved.");
    } catch {
      if (mounted.current) {
        setActiveAccountId(null);
        setAccounts(null);
        setSelectionReview(true);
        setError("Selection outcome unverified. Refresh the account list and review the active account before retrying.");
      }
    } finally {
      lock.current = false;
      if (mounted.current) { setSelecting(false); setSaving(false); }
    }
  }

  async function register() {
    if (lock.current || operations.current.size || loading || accounts === null || uncertain || selectionReview) return;
    const parsed = labelSchema.safeParse(label);
    if (!parsed.success) { setError("Enter an account label of 1 to 80 characters."); return; }
    closeQR();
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

  function canManageGroups(id: string) {
    const account = accounts?.find(item => item.id === id);
    return activeAccountId === id && account?.connected && account.authenticated && !account.initializing &&
      !lock.current && !requestRef.current && !loading && !uncertain && !selectionReview &&
      !operations.current.size && !reviewRequired.current.size && !statusRequests.current.size && !qrTarget.current && !rowChecks[id]?.error;
  }

  async function refreshGroups(id: string) {
    if (!canManageGroups(id)) return;
    lock.current = true;
    setSaving(true);
    setGroupBusy(true);
    setGroupData(null);
    setGroupMessage("");
    try {
      const response = await fetch(`${endpoint}/${id}/groups`, { headers: requestHeaders, cache: "no-store", redirect: "error", signal: AbortSignal.timeout(35000) });
      if (response.status !== 200) throw new Error("Groups unavailable");
      const result = groupListSchema.parse(await response.json());
      if (result.id !== id) throw new Error("Identity mismatch");
      if (mounted.current) setGroupData(result);
    } catch {
      if (mounted.current) setGroupMessage("Groups unavailable. Refresh account status or try again.");
    } finally {
      lock.current = false;
      if (mounted.current) { setSaving(false); setGroupBusy(false); }
    }
  }

  async function changeGroup(id: string, groupId: string, approved: boolean) {
    if (!canManageGroups(id) || groupReview[id] || groupData?.id !== id || !groupIdentity.safeParse(groupId).success) return;
    if (approved ? !groupData.groups.some(group => group.id === groupId && !group.approved) : !groupData.approvedGroupIds.includes(groupId)) return;
    lock.current = true;
    setSaving(true);
    setGroupBusy(true);
    setGroupMessage("");
    setGroupData(null);
    try {
      const response = await fetch(`${endpoint}/${id}/groups/${approved ? "approve" : "revoke"}`, {
        method: "POST", headers: { ...requestHeaders, "Content-Type": "application/json" }, body: JSON.stringify({ groupId }),
        cache: "no-store", redirect: "error", signal: AbortSignal.timeout(40000),
      });
      if (response.status !== 200) throw new Error("Permission unverified");
      const result = groupPermissionSchema.parse(await response.json());
      if (result.id !== id || result.groupId !== groupId || result.approved !== approved) throw new Error("Permission mismatch");
      if (mounted.current) setGroupMessage("Permission saved. Refresh groups to view current permissions.");
    } catch {
      if (mounted.current) {
        setGroupReview(previous => ({ ...previous, [id]: true }));
        setGroupMessage("Permission outcome unverified. Refresh groups and review before another change.");
      }
    } finally {
      lock.current = false;
      if (mounted.current) { setSaving(false); setGroupBusy(false); }
    }
  }

  const operationPending = Object.values(operationStates).some(item => item.pending);
  const blocked = loading || saving || operationPending || accounts === null || uncertain || selectionReview;
  const selectionBlocked = blocked || Boolean(qrPanel) || Object.values(rowChecks).some(check => check.pending) || Object.values(operationStates).some(state => state.review);
  const activeAccount = accounts?.find(account => account.id === activeAccountId);
  const currentGroups = groupData?.id === activeAccountId ? groupData : null;
  const groupBlocked = selectionBlocked || !activeAccount?.connected || !activeAccount.authenticated || activeAccount.initializing || Boolean(rowChecks[activeAccount.id]?.error);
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
        <Link href="/imports" aria-disabled={operationPending || selecting} onClick={event => { if (operations.current.size || lock.current) event.preventDefault(); }} className="inline-block rounded-lg border border-blue-300 bg-white px-3 py-2 text-sm font-semibold text-blue-700 aria-disabled:opacity-50">Back to daily reporting</Link>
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
        {selectionReview && accounts !== null && !loading && !saving && (
          <button type="button" onClick={() => { setSelectionReview(false); setError(""); }} className="rounded-lg border border-amber-400 bg-amber-50 px-3 py-2 text-sm text-amber-900">I reviewed the refreshed active account</button>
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
        <section aria-labelledby="active-account-heading" className="rounded-xl border border-blue-100 bg-white p-4">
          <h2 id="active-account-heading" className="text-sm font-semibold text-slate-600">Currently active account</h2>
          <p className="mt-2 font-bold">{accounts === null ? "Unavailable" : activeAccount?.label ?? "No active account"}</p>
          {activeAccount && <p className="text-sm text-slate-600">{statusDisplay[activeAccount.status].label}</p>}
          <p className="mt-1 text-xs text-slate-600">Selection does not connect, disconnect or authorize message delivery. Refresh to check the saved selection.</p>
        </section>
        <section aria-labelledby="group-management-heading" className="space-y-3 rounded-xl border border-blue-100 bg-white p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div><h2 id="group-management-heading" className="font-bold">WhatsApp Group Management</h2>
              <p className="text-sm text-slate-600">Permissions for {activeAccount?.label ?? "the active account"}. Message delivery remains disabled.</p></div>
            <button type="button" disabled={groupBlocked} onClick={() => { if (activeAccount) void refreshGroups(activeAccount.id); }} className="rounded-lg border border-blue-300 px-3 py-2 text-sm font-semibold text-blue-700 disabled:opacity-40">Refresh groups</button>
          </div>
          {!activeAccount?.connected && <p className="text-sm text-slate-600">Select and connect an account to retrieve its groups.</p>}
          {groupBusy && <p role="status" className="text-sm">Group operation in progress…</p>}
          {groupMessage && <p role="status" className="text-sm text-slate-700">{groupMessage}</p>}
          {activeAccount && groupReview[activeAccount.id] && <div className="rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900">
            Refresh groups and review the saved permissions before another change.
            <button type="button" disabled={groupBlocked || !currentGroups} onClick={() => setGroupReview(previous => ({ ...previous, [activeAccount.id]: false }))} className="ml-2 rounded border border-amber-400 px-2 py-1 disabled:opacity-40">I reviewed the refreshed groups</button>
          </div>}
          {currentGroups && activeAccount && <>
            <p className="text-sm text-slate-600">Available groups: {currentGroups.groups.length} · Saved approvals: {currentGroups.approvedGroupIds.length}</p>
            <div className="overflow-x-auto"><table className="w-full text-left text-sm"><thead className="bg-slate-100"><tr><th className="p-2">Group name</th><th className="p-2">Permission</th><th className="p-2">Action</th></tr></thead><tbody>
              {currentGroups.groups.map(group => <tr key={group.id} className="border-b border-slate-100"><td className="break-all p-2">{group.name}<span className="block text-xs text-slate-500">{group.id}</span></td><td className="p-2">{group.approved ? "Approved" : "Not approved"}</td><td className="p-2"><button type="button" aria-label={`${group.approved ? "Revoke" : "Approve"} ${group.name} (${group.id})`} disabled={groupBlocked || groupReview[activeAccount.id]} onClick={() => void changeGroup(activeAccount.id, group.id, !group.approved)} className="rounded-lg border border-blue-300 px-3 py-2 text-blue-700 disabled:opacity-40">{group.approved ? "Revoke" : "Approve"}</button></td></tr>)}
              {currentGroups.approvedGroupIds.filter(id => !currentGroups.groups.some(group => group.id === id)).map(id => <tr key={id} className="border-b border-slate-100"><td className="break-all p-2">Unavailable group ({id})</td><td className="p-2">Saved approval</td><td className="p-2"><button type="button" disabled={groupBlocked || groupReview[activeAccount.id]} onClick={() => void changeGroup(activeAccount.id, id, false)} className="rounded-lg border border-red-300 px-3 py-2 text-red-700 disabled:opacity-40">Revoke</button></td></tr>)}
            </tbody></table></div>
            {!currentGroups.groups.length && !currentGroups.approvedGroupIds.length && <p className="text-sm text-slate-600">No groups found.</p>}
          </>}
        </section>
        {qrPanel && (
          <section aria-labelledby="qr-heading" className="space-y-3 rounded-xl border border-blue-200 bg-white p-4">
            <h2 id="qr-heading" className="font-bold">WhatsApp QR — {accounts?.find(a => a.id === qrPanel.id)?.label}</h2>
            <p role="status" className="text-sm text-slate-700">{qrPanel.message}</p>
            {qrPanel.image && <Image unoptimized src={qrPanel.image} width={256} height={256} alt="WhatsApp authentication QR" className="h-64 w-64 max-w-full object-contain" onError={() => { closeQR(); }} />}
            <p className="text-xs text-slate-600">Keep this code private. Each verified image is cleared after 15 seconds unless refreshed; this is not a guarantee of WhatsApp code validity.</p>
            <div className="flex flex-wrap gap-2">
              <button type="button" disabled={qrPanel.pending} onClick={() => void showQR(qrPanel.id)} className="rounded-lg bg-blue-600 px-3 py-2 text-sm text-white disabled:opacity-50">Refresh QR</button>
              <button type="button" onClick={closeQR} className="rounded-lg border border-slate-300 px-3 py-2 text-sm">Close QR</button>
            </div>
          </section>
        )}
        <section aria-labelledby="registered-accounts" className="space-y-3 rounded-xl border border-slate-200 bg-white p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 id="registered-accounts" className="font-bold">Registered accounts</h2>
            <button type="button" disabled={loading || saving || operationPending} onClick={() => void refresh()} className="rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-700 disabled:opacity-50">{loading ? "Loading…" : "Refresh"}</button>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-100 text-slate-700">
                <tr>{["Account", "Connection status", "Actions"].map(label => <th key={label} scope="col" className="p-3">{label}</th>)}</tr>
              </thead>
              <tbody>
                {accounts?.map(account => (
                  <tr key={account.id} className="border-t border-slate-200">
                    <td className="p-3 break-words font-medium">{account.label}{activeAccountId === account.id && <span className="ml-2 rounded-full bg-blue-50 px-2 py-1 text-xs text-blue-800">Active account</span>}</td>
                    <td className="space-y-1 p-3">
                      <span className={`inline-block rounded-full px-3 py-1 text-xs font-semibold ${statusDisplay[account.status].color}`}>{statusDisplay[account.status].label}</span>
                      <p className="text-xs text-slate-600">Authenticated: {account.authenticated ? "Yes" : "No"}</p>
                      {account.initializing && <p className="text-xs text-blue-700">Initialization in progress</p>}
                      {rowChecks[account.id]?.checkedAt && <p className="text-xs text-slate-500">Last checked: {rowChecks[account.id].checkedAt} (Sri Lanka)</p>}
                      {rowChecks[account.id]?.error && <p role="alert" className="text-xs text-red-700">{rowChecks[account.id].error}</p>}
                    </td>
                    <td className="space-y-1 p-3">
                      <button type="button" aria-label={`Refresh status for ${account.label}`} disabled={loading || saving || rowChecks[account.id]?.pending} onClick={() => void refreshStatus(account.id)} className="rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-700 disabled:opacity-50">{rowChecks[account.id]?.pending ? "Checking…" : "Refresh status"}</button>
                      <button type="button" aria-label={`Show QR for ${account.label}`} disabled={loading || saving || uncertain || selectionReview || operationStates[account.id]?.review || Boolean(rowChecks[account.id]?.error) || operationStates[account.id]?.action === "disconnect" && operationStates[account.id]?.pending || !(account.qrReady || account.status === "initializing" || (operationStates[account.id]?.pending && operationStates[account.id]?.action !== "disconnect"))} onClick={() => void showQR(account.id)} className="rounded-lg border border-blue-300 px-3 py-2 text-sm text-blue-700 disabled:opacity-40">Show QR</button>
                      <button type="button" aria-label={`Set active ${account.label}`} disabled={selectionBlocked || activeAccountId === account.id} onClick={() => void selectAccount(account.id)} className="rounded-lg border border-blue-300 px-3 py-2 text-sm text-blue-700 disabled:opacity-40">{activeAccountId === account.id ? "Active" : selecting ? "Selecting…" : "Set active"}</button>
                      <div className="flex flex-wrap gap-2">
                        {(["connect", "disconnect", "reconnect"] as const).map(action => (
                          <button key={action} type="button" aria-label={`${actionLabels[action]} ${account.label}`} disabled={loading || saving || uncertain || selectionReview || operationStates[account.id]?.pending || operationStates[account.id]?.review || rowChecks[account.id]?.pending || Boolean(rowChecks[account.id]?.error) || !allowedAction(account, action)} onClick={() => void runConnection(account.id, action)} className={`rounded-lg px-3 py-2 text-sm font-semibold text-white disabled:opacity-40 ${action === "disconnect" ? "bg-red-700" : "bg-blue-600"}`}>{actionLabels[action]}</button>
                        ))}
                      </div>
                      {operationStates[account.id] && <p role={operationStates[account.id].review ? "alert" : "status"} className="text-xs text-slate-700">{operationStates[account.id].message}</p>}
                      {operationStates[account.id]?.review && reviewReady[account.id] && <button type="button" disabled={loading || saving || rowChecks[account.id]?.pending} onClick={() => acknowledgeOperation(account.id)} className="rounded-lg border border-amber-400 bg-amber-50 px-3 py-2 text-xs text-amber-900">I reviewed the refreshed status</button>}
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
          <p className="mt-1">Registration creates an account record only. Connection controls manage independent sessions. QR authentication uses account-specific images. An open QR panel checks authentication automatically. Manual refresh remains available. Message delivery remains disabled.</p>
        </section>
      </main>
    </div>
  );
}
