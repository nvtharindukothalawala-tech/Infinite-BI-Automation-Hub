"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import {
  ChartNoAxesCombined,
  ShieldCheck,
} from "lucide-react";

import { navigation } from "@/lib/navigation";
import { cn } from "@/lib/utils";

export function Sidebar({
  className,
  onNavigate,
}: {
  className?: string;
  onNavigate?: () => void;
}) {

  const pathname = usePathname();

  return (
    <aside className={cn(
      "flex h-full min-h-0 w-64 shrink-0 flex-col bg-[#0f2036] text-slate-300",
      className
    )}>

      <div className="flex min-h-20 shrink-0 items-center gap-3 border-b border-white/10 px-5">

        <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-blue-600 text-white">

          <ChartNoAxesCombined
            className="h-6 w-6"
            aria-hidden="true"
          />

        </div>

        <div className="min-w-0">

          <p className="text-base font-bold tracking-wide text-white">
            INFINITE BI
          </p>

          <p className="text-[10px] tracking-widest text-slate-400">
            AUTOMATION HUB
          </p>

        </div>

      </div>

      <div className="shrink-0 px-5 pb-3 pt-5">

        <p className="text-[10px] font-semibold tracking-widest text-slate-400">
          ANALYTICS WORKSPACE
        </p>

      </div>

      <nav
        aria-label="Main navigation"
        className="dashboard-sidebar-scroll min-h-0 flex-1 space-y-1 overflow-y-auto px-3 pb-4"
      >

        {navigation.map((item) => {

          const Icon = item.icon;

          const active =
            item.href === "/"
              ? pathname === "/"
              : pathname === item.href ||
                pathname.startsWith(item.href + "/");

          return (
            <Link
              key={item.href}
              href={item.href}
              onClick={onNavigate}
              aria-current={active ? "page" : undefined}
              className={cn(
                "flex min-h-11 items-center gap-3 rounded-lg px-3 py-3 text-sm font-medium transition-colors",
                "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-blue-400",
                active
                  ? "bg-blue-600/25 text-white"
                  : "text-slate-300 hover:bg-white/5 hover:text-white"
              )}
            >

              <Icon
                className="h-[18px] w-[18px] shrink-0"
                aria-hidden="true"
              />

              <span>{item.title}</span>

            </Link>
          );

        })}

      </nav>

      <div className="shrink-0 border-t border-white/10 p-4">

        <div className="flex items-center gap-3 rounded-lg bg-white/5 p-3">

          <ShieldCheck
            className="h-5 w-5 shrink-0 text-amber-400"
            aria-hidden="true"
          />

          <div>

            <p className="text-xs font-semibold text-slate-200">
              Development Mode
            </p>

            <p className="mt-1 text-[10px] text-slate-400">
              Distribution disabled
            </p>

          </div>

        </div>

        <p className="mt-4 text-center text-[10px] text-slate-400">
          Infinite Business Ventures
        </p>

      </div>

    </aside>
  );
}
