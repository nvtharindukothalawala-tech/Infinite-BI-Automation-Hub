import Link from "next/link";
import { FileSpreadsheet, Smartphone, Users, CheckCircle2, ShieldCheck } from "lucide-react";

export const dynamic = "force-dynamic";

export default function WhatsAppAccountsPage() {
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
          <button type="button" disabled className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white disabled:bg-slate-300 disabled:text-slate-600">Add account (coming soon)</button>
        </div>
        <div className="grid gap-3 sm:grid-cols-3">
          {[
            { label: "Total accounts", Icon: Users },
            { label: "Connected accounts", Icon: CheckCircle2 },
            { label: "Disconnected accounts", Icon: Smartphone },
          ].map(({ label, Icon }) => (
            <section key={label} className="rounded-xl border border-blue-100 bg-white p-4">
              <div className="flex items-center gap-2 text-sm text-slate-600"><Icon className="h-5 w-5" aria-hidden="true" />{label}</div>
              <p className="mt-2 text-2xl font-bold">Not loaded</p>
            </section>
          ))}
        </div>
        <section aria-labelledby="registered-accounts" className="space-y-3 rounded-xl border border-slate-200 bg-white p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 id="registered-accounts" className="font-bold">Registered accounts</h2>
            <button type="button" disabled className="rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-500">Refresh (coming soon)</button>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-100 text-slate-700">
                <tr>{["Account", "Connection status", "Actions"].map(label => <th key={label} scope="col" className="p-3">{label}</th>)}</tr>
              </thead>
              <tbody>
                <tr><td colSpan={3} className="p-6 text-center text-slate-600">Account loading is not implemented yet.</td></tr>
              </tbody>
            </table>
          </div>
        </section>
        <section className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
          <h2 className="flex items-center gap-2 font-semibold"><ShieldCheck className="h-5 w-5" aria-hidden="true" />Account management preview</h2>
          <p className="mt-1">This page does not connect accounts or send messages. Registration and connection controls will be enabled in later development phases.</p>
        </section>
      </main>
    </div>
  );
}
