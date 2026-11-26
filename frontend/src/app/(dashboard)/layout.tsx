import type { ReactNode } from "react";

import { Sidebar } from "@/components/layout/sidebar";
import { Header } from "@/components/layout/header";

export default function DashboardLayout({
  children,
}: {
  children: ReactNode;
}) {

  return (
    <div className="flex h-dvh min-w-0 overflow-hidden bg-slate-100">

      <a
        href="#dashboard-content"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-lg focus:bg-blue-700 focus:px-4 focus:py-3 focus:text-white"
      >
        Skip to dashboard content
      </a>

      <Sidebar className="hidden lg:flex" />

      <div className="flex min-h-0 min-w-0 flex-1 flex-col">

        <Header />

        <main
          id="dashboard-content"
          tabIndex={-1}
          className="dashboard-content dashboard-content-scroll min-h-0 min-w-0 flex-1 overflow-auto p-3 sm:p-5 lg:p-6"
        >

          {children}

        </main>

      </div>

    </div>
  );
}
