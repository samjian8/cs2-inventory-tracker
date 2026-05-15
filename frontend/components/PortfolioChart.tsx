"use client";

import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

export type SnapshotPoint = {
  snapshot_date: string;
  total_value_usd: number;
  item_count: number | null;
};

function formatDate(dateStr: string): string {
  const d = new Date(dateStr + "T00:00:00");
  return d.toLocaleDateString("en-US", { month: "short", day: "numeric" });
}

function formatUsd(value: number): string {
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    minimumFractionDigits: 0,
    maximumFractionDigits: 0,
  }).format(value);
}

type Props = {
  data: SnapshotPoint[];
};

export default function PortfolioChart({ data }: Props) {
  if (data.length < 2) {
    return (
      <div className="flex items-center justify-center py-10 text-sm text-gray-600">
        Chart available after 2+ daily snapshots.
      </div>
    );
  }

  const chartData = data.map((p) => ({
    date: formatDate(p.snapshot_date),
    value: p.total_value_usd,
  }));

  const min = Math.min(...data.map((p) => p.total_value_usd));
  const max = Math.max(...data.map((p) => p.total_value_usd));
  const padding = (max - min) * 0.1 || 10;

  return (
    <ResponsiveContainer width="100%" height={200}>
      <AreaChart data={chartData} margin={{ top: 4, right: 8, left: 0, bottom: 0 }}>
        <defs>
          <linearGradient id="portfolioGradient" x1="0" y1="0" x2="0" y2="1">
            <stop offset="5%" stopColor="#6366f1" stopOpacity={0.3} />
            <stop offset="95%" stopColor="#6366f1" stopOpacity={0} />
          </linearGradient>
        </defs>
        <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.05)" />
        <XAxis
          dataKey="date"
          tick={{ fill: "#6b7280", fontSize: 11 }}
          axisLine={false}
          tickLine={false}
          interval="preserveStartEnd"
        />
        <YAxis
          tickFormatter={formatUsd}
          tick={{ fill: "#6b7280", fontSize: 11 }}
          axisLine={false}
          tickLine={false}
          width={72}
          domain={[min - padding, max + padding]}
        />
        <Tooltip
          contentStyle={{
            backgroundColor: "#161e2e",
            border: "1px solid rgba(255,255,255,0.08)",
            borderRadius: "8px",
            fontSize: "13px",
            color: "#fff",
          }}
          formatter={(value) => [formatUsd(Number(value)), "Portfolio value"]}
          labelStyle={{ color: "#9ca3af", marginBottom: 2 }}
        />
        <Area
          type="monotone"
          dataKey="value"
          stroke="#6366f1"
          strokeWidth={2}
          fill="url(#portfolioGradient)"
          dot={false}
          activeDot={{ r: 4, fill: "#6366f1", strokeWidth: 0 }}
        />
      </AreaChart>
    </ResponsiveContainer>
  );
}
