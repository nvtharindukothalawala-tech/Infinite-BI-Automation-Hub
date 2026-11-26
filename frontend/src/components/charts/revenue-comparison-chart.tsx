"use client";

import {
  BarChart,
  Bar,
  CartesianGrid,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  Legend,
} from "recharts";

import {
  formatLKR,
} from "@/lib/formatters";

type RevenuePoint = {
  date: string;
  gross: number | null;
  returns: number | null;
  net: number | null;
};

export function RevenueComparisonChart({
  data,
}: {
  data: RevenuePoint[];
}) {
  return (
    <div className="h-[320px] w-full min-w-0">

      <ResponsiveContainer width="100%" height="100%">

        <BarChart
          data={data}
          margin={{
            top: 15,
            right: 15,
            left: 15,
            bottom: 10,
          }}
        >

          <CartesianGrid
            strokeDasharray="3 3"
            vertical={false}
            stroke="#e2e8f0"
          />

          <XAxis
            dataKey="date"
            tick={{ fontSize: 12 }}
            axisLine={false}
            tickLine={false}
          />

          <YAxis
            tick={{ fontSize: 11 }}
            axisLine={false}
            tickLine={false}
            tickFormatter={(value: number) =>
              new Intl.NumberFormat("en", {
                notation: "compact",
              }).format(value / 100)
            }
          />

          <Tooltip
            formatter={(value) =>
              typeof value === "number"
                ? formatLKR(value)
                : "Unavailable"
            }
            contentStyle={{
              borderRadius: 10,
              borderColor: "#e2e8f0",
              fontSize: 12,
            }}
          />

          <Legend
            wrapperStyle={{ fontSize: 12 }}
          />

          <Bar
            dataKey="gross"
            name="Gross Sales"
            fill="#94a3b8"
            radius={[4, 4, 0, 0]}
            maxBarSize={45}
          />

          <Bar
            dataKey="returns"
            name="Recorded Returns"
            fill="#f59e0b"
            radius={[4, 4, 0, 0]}
            maxBarSize={45}
          />

          <Bar
            dataKey="net"
            name="Net Revenue"
            fill="#2563eb"
            radius={[4, 4, 0, 0]}
            maxBarSize={45}
          />

        </BarChart>

      </ResponsiveContainer>

    </div>
  );
}
