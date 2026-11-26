"use client";

import {
  BarChart,
  Bar,
  CartesianGrid,
  XAxis,
  YAxis,
  Tooltip,
  Legend,
  ResponsiveContainer,
} from "recharts";

import { formatLKR } from "@/lib/formatters";

export type GroupChartRow = {
  name: string;
  current: number;
  previous: number | null;
};

export function GroupComparisonChart({
  data,
  previousAvailable,
  currentLabel,
  previousLabel,
}: {
  data: GroupChartRow[];
  previousAvailable: boolean;
  currentLabel: string;
  previousLabel: string;
}) {
  if (data.length === 0) {
    return (
      <p className="py-16 text-center text-sm text-slate-500">
        No reporting groups available.
      </p>
    );
  }

  return (
    <div
      className="w-full min-w-0"
      style={{
        height: Math.max(280, data.length * 64 + 65),
      }}
    >
      <ResponsiveContainer width="100%" height="100%">
        <BarChart
          data={data}
          layout="vertical"
          margin={{
            top: 15,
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
            width={165}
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

          <Legend wrapperStyle={{ fontSize: 12 }} />

          <Bar
            dataKey="current"
            name={currentLabel}
            fill="#2563eb"
            maxBarSize={22}
          />

          {previousAvailable && (
            <Bar
              dataKey="previous"
              name={previousLabel}
              fill="#94a3b8"
              maxBarSize={22}
            />
          )}
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
