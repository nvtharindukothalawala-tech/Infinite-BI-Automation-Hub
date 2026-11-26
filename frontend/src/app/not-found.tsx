import Link from "next/link";

import {
  Compass,
  LayoutDashboard,
} from "lucide-react";

export default function NotFound() {

  return (
    <main className="flex min-h-dvh items-center justify-center bg-slate-100 p-5">

      <section className="w-full max-w-md rounded-xl border border-slate-200 bg-white p-8 text-center shadow-sm">

        <div className="mx-auto flex h-16 w-16 items-center justify-center rounded-full bg-blue-50">

          <Compass
            className="h-8 w-8 text-blue-700"
            aria-hidden="true"
          />

        </div>

        <p className="mt-5 text-4xl font-bold text-slate-900">
          404
        </p>

        <h1 className="mt-2 text-xl font-semibold">
          Page Not Found
        </h1>

        <p className="mt-3 text-sm leading-relaxed text-slate-500">
          The requested dashboard page is unavailable.
          Return to the management overview.
        </p>

        <Link
          href="/"
          className="mt-6 inline-flex items-center justify-center gap-2 rounded-lg bg-blue-700 px-5 py-3 text-sm font-medium text-white hover:bg-blue-800"
        >

          <LayoutDashboard
            className="h-4 w-4"
            aria-hidden="true"
          />

          Management Overview

        </Link>

        <p className="mt-6 text-xs text-slate-400">
          Infinite BI &amp; Automation Hub
        </p>

      </section>

    </main>
  );
}
