import type { LucideIcon } from "lucide-react";

export function KpiCard({
  title,
  value,
  description,
  icon: Icon,
  tone = "neutral",
}: {
  title: string;
  value: string;
  description: string;
  icon: LucideIcon;
  tone?: "neutral" | "positive" | "negative";
}) {
  const valueColor =
    tone === "positive"
      ? "text-emerald-700"
      : tone === "negative"
        ? "text-red-700"
        : "text-slate-900";

  return (
    <article className="min-w-0 rounded-xl border border-slate-200 bg-white p-4 shadow-sm sm:p-5">

      <div className="flex items-center justify-between gap-2">
        <p className="text-xs font-medium text-slate-500">
          {title}
        </p>

        <div className="shrink-0 rounded-lg bg-blue-50 p-2">
          <Icon className="h-4 w-4 text-blue-700" />
        </div>
      </div>

      <p className={`mt-3 break-words text-lg font-bold sm:mt-4 sm:text-xl tracking-tight tabular-nums ${valueColor}`}>
        {value}
      </p>

      <p className="mt-2 text-xs text-slate-500">
        {description}
      </p>

    </article>
  );
}
