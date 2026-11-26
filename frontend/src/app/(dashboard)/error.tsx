"use client";

import Link from "next/link";

import {
  AlertTriangle,
  RefreshCw,
  LayoutDashboard,
} from "lucide-react";

export default function DashboardError({
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  return (
    <div className="flex min-h-[60vh] items-center justify-center p-6">

      <section
        role="alert"
        className="w-full max-w-lg rounded-xl border border-slate-200 bg-white p-8 text-center shadow-sm"
      >

        <div className="mx-auto flex h-16 w-16 items-center justify-center rounded-full bg-amber-100">

          <AlertTriangle
            className="h-8 w-8 text-amber-700"
          />

        </div>

        <h2 className="mt-5 text-xl font-bold text-slate-900">
          Dashboard Temporarily Unavailable
        </h2>

        <p className="mt-3 text-sm leading-relaxed text-slate-600">
          An unexpected error occurred while displaying
          this dashboard. Retry the request or return
          to the management overview.
        </p>

        <div className="mt-6 flex flex-wrap justify-center gap-3">

          <button
            type="button"
            onClick={reset}
            className="inline-flex items-center gap-2 rounded-lg bg-blue-700 px-5 py-2.5 text-sm font-medium text-white hover:bg-blue-800"
          >
            <RefreshCw className="h-4 w-4" />
            Try Again
          </button>

          <Link
            href="/"
            className="inline-flex items-center gap-2 rounded-lg border border-slate-200 px-5 py-2.5 text-sm font-medium text-slate-700 hover:bg-slate-50"
          >
            <LayoutDashboard className="h-4 w-4" />
            Management Overview
          </Link>

        </div>

        <p className="mt-6 text-xs text-slate-400">
          Infinite BI &amp; Automation Hub
        </p>

      </section>

    </div>
  );
}
