"use client";

import { usePathname } from "next/navigation";
import { ShieldAlert } from "lucide-react";

import { navigation } from "@/lib/navigation";

import {
  MobileNavigation,
} from "@/components/layout/mobile-navigation";

export function Header() {

  const pathname = usePathname();

  const currentPage = navigation.find((item) =>
    item.href === "/"
      ? pathname === "/"
      : pathname === item.href ||
        pathname.startsWith(item.href + "/")
  );

  return (
    <header className="flex min-h-16 shrink-0 flex-wrap items-center justify-between gap-2 border-b border-slate-200 bg-white px-3 py-3 sm:px-5 lg:min-h-20 lg:px-6">

      <div className="flex min-w-0 flex-1 items-center gap-3">

        <MobileNavigation />

        <div className="min-w-0">

          <h2 className="break-words text-base font-semibold tracking-tight text-slate-900 sm:text-xl">

            {currentPage?.title ??
              "Management Dashboard"}

          </h2>

          <p className="mt-1 hidden text-xs text-slate-500 sm:block">

            Hourly Sales Reporting and Business Intelligence

          </p>

        </div>

      </div>

      <div className="flex shrink-0 items-center gap-2 rounded-md border border-amber-200 bg-amber-50 px-2.5 py-2 text-[10px] font-medium text-amber-800 sm:px-3 sm:text-xs">

        <ShieldAlert
          className="h-4 w-4 shrink-0"
          aria-hidden="true"
        />

        <span className="hidden sm:inline">
          Development Only
        </span>

        <span className="sm:hidden">
          Dev Only
        </span>

      </div>

    </header>
  );
}
