"use client";

import { useMemo, useState } from "react";

import {
  Layers,
  Trophy,
  Wallet,
  ChartPie,
  Search,
} from "lucide-react";

import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ResponsiveContainer,
} from "recharts";

import {
  KpiCard,
} from "@/components/dashboard/kpi-card";

import {
  formatLKR,
  formatReportDate,
} from "@/lib/formatters";

export type BrandRow = {
  name: string;
  sector: string;
  segment: string;
  gross: number;
  returns: number;
  net: number;
  previous: number;
  delta: number;
  salesRows: number;
  returnRows: number;
};

type SortField =
  | "net"
  | "gross"
  | "returns"
  | "delta"
  | "name";

export function BrandPerformance({
  rows,
  totalRevenue,
  reportDate,
  previousDate,
  previousAvailable,
}: {
  rows: BrandRow[];
  totalRevenue: number;
  reportDate: string;
  previousDate: string;
  previousAvailable: boolean;
}) {
  const [sector, setSector] = useState("ALL");
  const [search, setSearch] = useState("");
  const [sort, setSort] = useState<SortField>("net");

  const sectors = useMemo(
    () => [...new Set(rows.map((row) => row.sector))],
    [rows],
  );

  const visibleRows = useMemo(() => {
    const term = search.trim().toLowerCase();

    return rows
      .filter(
        (row) =>
          sector === "ALL" ||
          row.sector === sector
      )
      .filter(
        (row) =>
          row.name.toLowerCase().includes(term) ||
          row.segment.toLowerCase().includes(term)
      )
      .sort((a, b) => {
        if (sort === "name") {
          return a.name.localeCompare(b.name);
        }

        if (sort === "delta" && !previousAvailable) {
          return b.net - a.net;
        }

        return b[sort] - a[sort] ||
          a.name.localeCompare(b.name);
      });
  }, [rows, sector, search, sort, previousAvailable]);

  const rankedRows = [...visibleRows].sort(
    (a, b) =>
      b.net - a.net ||
      a.name.localeCompare(b.name)
  );

  const visibleRevenue = visibleRows.reduce(
    (sum, row) => sum + row.net,
    0,
  );

  const leader = rankedRows.find(
    (row) => row.net > 0
  );

  const contributionAvailable =
    totalRevenue > 0 &&
    rows.every((row) => row.net >= 0);

  const percentage = (value: number) =>
    contributionAvailable
      ? `${(value / totalRevenue * 100).toFixed(2)}%`
      : "Unavailable";

  const chartData = rankedRows.map((row) => ({
    name: row.name,
    current: row.net,
    previous: previousAvailable
      ? row.previous
      : null,
  }));

  return (
    <div className="space-y-6">

      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">

        <div className="grid gap-4 md:grid-cols-3">

          <div className="space-y-2">
            <label
              htmlFor="brand-sector"
              className="text-xs font-medium text-slate-600"
            >
              Business Sector
            </label>

            <select
              id="brand-sector"
              value={sector}
              onChange={(event) =>
                setSector(event.target.value)
              }
              className="h-10 w-full rounded-lg border border-slate-200 bg-white px-3 text-sm"
            >
              <option value="ALL">
                All Sectors
              </option>

              {sectors.map((value) => (
                <option key={value} value={value}>
                  {value}
                </option>
              ))}
            </select>
          </div>

          <div className="space-y-2">
            <label
              htmlFor="brand-search"
              className="text-xs font-medium text-slate-600"
            >
              Search Entity
            </label>

            <div className="relative">
              <Search className="absolute left-3 top-3 h-4 w-4 text-slate-400" />

              <input
                id="brand-search"
                value={search}
                onChange={(event) =>
                  setSearch(event.target.value)
                }
                placeholder="Search brand or segment..."
                className="h-10 w-full rounded-lg border border-slate-200 pl-9 pr-3 text-sm"
              />
            </div>
          </div>

          <div className="space-y-2">
            <label
              htmlFor="brand-sort"
              className="text-xs font-medium text-slate-600"
            >
              Sort Financial Table
            </label>

            <select
              id="brand-sort"
              value={sort}
              onChange={(event) =>
                setSort(event.target.value as SortField)
              }
              className="h-10 w-full rounded-lg border border-slate-200 bg-white px-3 text-sm"
            >
              <option value="net">Net Revenue</option>
              <option value="gross">Gross Sales</option>
              <option value="returns">Recorded Returns</option>

              {previousAvailable && (
                <option value="delta">
                  Revenue Difference
                </option>
              )}

              <option value="name">
                Entity Name
              </option>
            </select>
          </div>

        </div>

        <p
          role="status"
          className="mt-4 text-xs text-slate-500"
        >
          Showing {visibleRows.length} of {rows.length}
          {" "}reporting entities
        </p>

      </section>

      <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">

        <KpiCard
          title="Reporting Entities"
          value={String(visibleRows.length)}
          description={`From ${rows.length} configured entities`}
          icon={Layers}
        />

        <KpiCard
          title="Highest Positive Net Revenue"
          value={leader?.name ?? "Unavailable"}
          description={leader
            ? formatLKR(leader.net)
            : "No positive recorded net revenue"}
          icon={Trophy}
        />

        <KpiCard
          title="Selected Entities Revenue"
          value={formatLKR(visibleRevenue)}
          description={formatReportDate(reportDate)}
          icon={Wallet}
        />

        <KpiCard
          title="Revenue Contribution"
          value={percentage(visibleRevenue)}
          description="Share of all entities' net revenue"
          icon={ChartPie}
        />

      </section>

      {!contributionAvailable && (
        <div className="rounded-lg border border-amber-200 bg-amber-50 p-4 text-xs text-amber-900">
          Contribution percentages are unavailable
          because total revenue is non-positive
          or at least one entity has negative net revenue.
        </div>
      )}

      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">

        <h2 className="font-semibold text-slate-900">
          Brand Revenue Ranking
        </h2>

        <p className="mt-1 text-xs text-slate-500">
          Recorded net revenue ranked by selected reporting day.
          Values are expressed in LKR.
        </p>

        {chartData.length > 0 ? (

          <div
            className="mt-5 w-full min-w-0"
            style={{
              height: Math.max(
                300,
                chartData.length * 43 + 60,
              ),
            }}
          >

            <ResponsiveContainer
              width="100%"
              height="100%"
            >

              <BarChart
                data={chartData}
                layout="vertical"
                margin={{
                  top: 10,
                  right: 25,
                  bottom: 10,
                  left: 10,
                }}
              >

                <CartesianGrid
                  stroke="#e2e8f0"
                  strokeDasharray="3 3"
                  horizontal={false}
                />

                <XAxis
                  type="number"
                  tick={{ fontSize: 11 }}
                  tickFormatter={(value: number) =>
                    new Intl.NumberFormat("en", {
                      notation: "compact",
                    }).format(value / 100)
                  }
                />

                <YAxis
                  type="category"
                  dataKey="name"
                  width={150}
                  tick={{ fontSize: 11 }}
                  axisLine={false}
                  tickLine={false}
                />

                <Tooltip
                  formatter={(value) =>
                    typeof value === "number"
                      ? formatLKR(value)
                      : "Unavailable"
                  }
                  contentStyle={{
                    borderRadius: 10,
                    fontSize: 12,
                  }}
                />

                <Legend
                  wrapperStyle={{ fontSize: 12 }}
                />

                <Bar
                  dataKey="current"
                  name={formatReportDate(reportDate)}
                  fill="#2563eb"
                  maxBarSize={18}
                />

                {previousAvailable && (
                  <Bar
                    dataKey="previous"
                    name={formatReportDate(previousDate)}
                    fill="#94a3b8"
                    maxBarSize={18}
                  />
                )}

              </BarChart>

            </ResponsiveContainer>

          </div>

        ) : (

          <p className="py-20 text-center text-sm text-slate-500">
            No entities match your current filters.
          </p>

        )}

      </section>

      <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">

        <h2 className="font-semibold text-slate-900">
          Brand Financial Breakdown
        </h2>

        <p className="mt-1 text-xs text-slate-500">
          All monetary amounts are in LKR.
          Contribution uses the total across all entities.
        </p>

        <div className="mt-5 overflow-x-auto">

          <table className="w-full min-w-[1150px] text-sm">

            <thead>

              <tr className="border-b border-slate-200 text-xs text-slate-500">

                {[
                  "Entity",
                  "Sector",
                  "Gross Sales",
                  "Returns",
                  "Net Revenue",
                  "Previous Day",
                  "Difference",
                  "Contribution",
                ].map((heading, index) => (
                  <th
                    key={heading}
                    scope="col"
                    className={`whitespace-nowrap px-3 py-3 ${
                      index < 2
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
                  className="border-b border-slate-100 hover:bg-slate-50"
                >

                  <td className="px-3 py-4">
                    <p className="font-medium text-slate-900">
                      {row.name}
                    </p>
                    <p className="mt-1 text-[10px] text-slate-500">
                      {row.salesRows} sales records /
                      {" "}{row.returnRows} return records
                    </p>
                  </td>

                  <td className="px-3 py-4 text-xs text-slate-600">
                    {row.sector}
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

                  <td className={`px-3 py-4 text-right font-medium tabular-nums ${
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

                  <td className="px-3 py-4 text-right tabular-nums">
                    {percentage(row.net)}
                  </td>

                </tr>

              ))}

              {visibleRows.length === 0 && (
                <tr>
                  <td
                    colSpan={8}
                    className="py-10 text-center text-slate-500"
                  >
                    No matching reporting entities.
                  </td>
                </tr>
              )}

            </tbody>

            <tfoot>

              <tr className="border-t-2 border-slate-200 bg-slate-50 font-semibold">

                <td className="px-3 py-4">
                  Selected Total
                </td>

                <td />

                <td className="px-3 py-4 text-right">
                  {formatLKR(
                    visibleRows.reduce(
                      (sum, row) => sum + row.gross,
                      0,
                    )
                  )}
                </td>

                <td className="px-3 py-4 text-right">
                  {formatLKR(
                    visibleRows.reduce(
                      (sum, row) => sum + row.returns,
                      0,
                    )
                  )}
                </td>

                <td className="px-3 py-4 text-right">
                  {formatLKR(visibleRevenue)}
                </td>

                <td className="px-3 py-4 text-right">
                  {previousAvailable
                    ? formatLKR(
                        visibleRows.reduce(
                          (sum, row) =>
                            sum + row.previous,
                          0,
                        )
                      )
                    : "Unavailable"}
                </td>

                <td className="px-3 py-4 text-right">
                  {previousAvailable
                    ? formatLKR(
                        visibleRows.reduce(
                          (sum, row) =>
                            sum + row.delta,
                          0,
                        )
                      )
                    : "Unavailable"}
                </td>

                <td className="px-3 py-4 text-right">
                  {percentage(visibleRevenue)}
                </td>

              </tr>

            </tfoot>

          </table>

        </div>

        <p className="mt-4 text-xs leading-relaxed text-slate-500">
          Zero recorded amounts do not establish zero
          business activity. Positive and negative differences
          represent recorded comparisons, not verified
          complete-day performance.
        </p>

      </section>

    </div>
  );
}
