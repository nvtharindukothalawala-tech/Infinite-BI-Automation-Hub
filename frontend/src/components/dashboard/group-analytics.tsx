"use client";

import { useState } from "react";

import {
  Wallet,
  Shirt,
  Package,
  Layers,
  Info,
} from "lucide-react";

import { KpiCard } from "@/components/dashboard/kpi-card";

import {
  GroupComparisonChart,
} from "@/components/charts/group-comparison-chart";

import {
  formatLKR,
  formatReportDate,
} from "@/lib/formatters";

export type GroupRow = {
  name: string;
  gross: number;
  returns: number;
  net: number;
  previous: number;
  delta: number;
};

const SECTORS = [
  "FASHION",
  "NON FASHION",
];

export function GroupAnalytics({
  rows,
  reportDate,
  previousDate,
  previousAvailable,
}: {
  rows: GroupRow[];
  reportDate: string;
  previousDate: string;
  previousAvailable: boolean;
}) {
  const [filter, setFilter] = useState("ALL");

  const grandTotal = rows.find(
    (row) => row.name === "GRAND TOTAL"
  );

  const fashion = rows.find(
    (row) => row.name === "FASHION"
  );

  const nonFashion = rows.find(
    (row) => row.name === "NON FASHION"
  );

  const visibleRows = rows.filter((row) => {
    if (filter === "SECTORS") {
      return SECTORS.includes(row.name);
    }

    if (filter === "SUBGROUPS") {
      return (
        !SECTORS.includes(row.name) &&
        row.name !== "GRAND TOTAL"
      );
    }

    return true;
  });

  const chartRows = visibleRows
    .filter((row) => row.name !== "GRAND TOTAL")
    .map((row) => ({
      name: row.name,
      current: row.net,
      previous: previousAvailable
        ? row.previous
        : null,
    }));

  const sectorChart = rows
    .filter((row) => SECTORS.includes(row.name))
    .map((row) => ({
      name: row.name,
      current: row.net,
      previous: previousAvailable
        ? row.previous
        : null,
    }));

  const currentLabel = formatReportDate(reportDate);

  const previousLabel = formatReportDate(previousDate);

  const sectorShareAvailable =
    grandTotal !== undefined &&
    fashion !== undefined &&
    nonFashion !== undefined &&
    grandTotal.net > 0 &&
    fashion.net >= 0 &&
    nonFashion.net >= 0 &&
    fashion.net + nonFashion.net === grandTotal.net;

  return (
    <div className="space-y-6">

      <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">

        <KpiCard
          title="Grand Total Net Revenue"
          value={grandTotal
            ? formatLKR(grandTotal.net)
            : "Unavailable"}
          description={currentLabel}
          icon={Wallet}
        />

        <KpiCard
          title="Fashion Net Revenue"
          value={fashion
            ? formatLKR(fashion.net)
            : "Unavailable"}
          description="Main business sector"
          icon={Shirt}
        />

        <KpiCard
          title="Non-Fashion Net Revenue"
          value={nonFashion
            ? formatLKR(nonFashion.net)
            : "Unavailable"}
          description="Main business sector"
          icon={Package}
        />

        <KpiCard
          title="Reporting Groups"
          value={String(rows.length)}
          description="Includes overlapping groups"
          icon={Layers}
        />

      </section>

      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">

        <h2 className="font-semibold text-slate-900">
          Business Sector Comparison
        </h2>

        <p className="mt-1 text-xs text-slate-500">
          Fashion and Non-Fashion recorded net revenue.
        </p>

        <GroupComparisonChart
          data={sectorChart}
          previousAvailable={previousAvailable}
          currentLabel={currentLabel}
          previousLabel={previousLabel}
        />

        {sectorShareAvailable &&
          grandTotal &&
          fashion &&
          nonFashion && (

          <div className="space-y-3 rounded-lg bg-slate-50 p-4">

            <h3 className="text-sm font-semibold text-slate-900">
              Recorded Sector Contribution
            </h3>

            {[
              { name: "Fashion", value: fashion.net },
              { name: "Non-Fashion", value: nonFashion.net },
            ].map((item) => {

              const share =
                item.value / grandTotal.net * 100;

              return (
                <div key={item.name}>
                  <div className="mb-1 flex justify-between text-xs text-slate-600">
                    <span>{item.name}</span>
                    <span>{share.toFixed(2)}%</span>
                  </div>

                  <div className="h-3 overflow-hidden rounded-full bg-slate-200">
                    <div
                      className="h-full rounded-full bg-blue-600"
                      style={{ width: `${share}%` }}
                    />
                  </div>
                </div>
              );
            })}

          </div>
        )}

        {!sectorShareAvailable && (
          <p className="rounded-lg bg-amber-50 p-3 text-xs text-amber-800">
            Sector contribution is unavailable because
            the required positive, reconciled sector
            totals are not present.
          </p>
        )}

      </section>

      <div className="flex items-start gap-3 rounded-lg border border-blue-200 bg-blue-50 p-4 text-sm text-blue-900">

        <Info className="mt-0.5 h-5 w-5 shrink-0" />

        <div>
          <p className="font-semibold">
            Overlapping Reporting Groups
          </p>

          <p className="mt-1 text-xs leading-relaxed">
            Business groups may contain the same underlying
            transactions. Do not add all group totals.
            GRAND TOTAL is the overall reconciled figure.
          </p>
        </div>

      </div>

      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">

        <div className="flex flex-wrap items-center justify-between gap-4">

          <div>
            <h2 className="font-semibold text-slate-900">
              Business Group Comparison
            </h2>

            <p className="mt-1 text-xs text-slate-500">
              Compare individual reporting groups.
            </p>
          </div>

          <div className="space-y-1">

            <label
              htmlFor="group-filter"
              className="block text-xs text-slate-500"
            >
              Reporting Group Type
            </label>

            <select
              id="group-filter"
              value={filter}
              onChange={(event) =>
                setFilter(event.target.value)
              }
              className="h-10 rounded-lg border border-slate-200 bg-white px-3 text-sm"
            >
              <option value="ALL">All Groups</option>
              <option value="SECTORS">Main Sectors</option>
              <option value="SUBGROUPS">Business Subgroups</option>
            </select>

          </div>

        </div>

        <GroupComparisonChart
          data={chartRows}
          previousAvailable={previousAvailable}
          currentLabel={currentLabel}
          previousLabel={previousLabel}
        />

      </section>

      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">

        <h2 className="font-semibold text-slate-900">
          Group Financial Breakdown
        </h2>

        <p className="mt-1 text-xs text-slate-500">
          Showing {visibleRows.length} of {rows.length}
          {" "}reporting groups. All amounts are in LKR.
        </p>

        <div className="mt-5 overflow-x-auto">

          <table className="w-full min-w-[1000px] text-sm">

            <thead>
              <tr className="border-b border-slate-200 text-xs text-slate-500">
                {[
                  "Reporting Group",
                  "Gross Sales",
                  "Recorded Returns",
                  "Net Revenue",
                  "Previous Day",
                  "Difference",
                ].map((heading, index) => (
                  <th
                    key={heading}
                    scope="col"
                    className={`px-3 py-3 whitespace-nowrap ${
                      index === 0
                        ? "text-left"
                        : "text-right"
                    }`}
                  >
                    {heading}
                  </th>
                ))}
              </tr>
            </thead>

            <tbody>

              {visibleRows.map((row) => (
                <tr
                  key={row.name}
                  className={
                    row.name === "GRAND TOTAL"
                      ? "border-t-2 border-slate-300 bg-slate-100 font-bold"
                      : "border-b border-slate-100 hover:bg-slate-50"
                  }
                >

                  <td className="px-3 py-4 font-medium text-slate-900">
                    {row.name}
                  </td>

                  <td className="px-3 py-4 text-right tabular-nums">
                    {formatLKR(row.gross)}
                  </td>

                  <td className="px-3 py-4 text-right tabular-nums">
                    {formatLKR(row.returns)}
                  </td>

                  <td className="px-3 py-4 text-right font-semibold tabular-nums">
                    {formatLKR(row.net)}
                  </td>

                  <td className="px-3 py-4 text-right tabular-nums">
                    {previousAvailable
                      ? formatLKR(row.previous)
                      : "Unavailable"}
                  </td>

                  <td className={`px-3 py-4 text-right tabular-nums ${
                    !previousAvailable || row.delta === 0
                      ? "text-slate-600"
                      : row.delta < 0
                        ? "text-red-700"
                        : "text-emerald-700"
                  }`}>
                    {previousAvailable
                      ? formatLKR(row.delta)
                      : "Unavailable"}
                  </td>

                </tr>
              ))}

            </tbody>

          </table>

        </div>

        <p className="mt-4 text-xs text-slate-500">
          No combined subtotal is calculated across
          overlapping reporting groups.
        </p>

      </section>

    </div>
  );
}
