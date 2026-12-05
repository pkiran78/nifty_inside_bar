import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { MonthlyAnalyticsRow } from "../types/api";

interface MonthlyBarChartProps {
  rows: MonthlyAnalyticsRow[];
}

export function MonthlyBarChart({ rows }: MonthlyBarChartProps) {
  if (rows.length === 0) {
    return (
      <div className="flex h-64 items-center justify-center rounded-2xl border border-zinc-200 bg-white text-sm text-zinc-500 dark:border-zinc-800 dark:bg-obsidian-900 dark:text-zinc-400">
        Monthly realized P&amp;L chart populates once trades are closed.
      </div>
    );
  }

  return (
    <div className="rounded-2xl border border-zinc-200 bg-white p-5 shadow-sm dark:border-zinc-800 dark:bg-obsidian-900">
      <div className="mb-4">
        <h3 className="text-sm font-bold text-zinc-900 dark:text-white">Month-by-Month Realized P&amp;L (₹)</h3>
        <p className="text-xs text-zinc-500 dark:text-zinc-400">Grouped by exit month (YYYY-MM)</p>
      </div>
      <div className="h-64 w-full">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={rows} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#27272f" opacity={0.35} />
            <XAxis dataKey="month" tick={{ fontSize: 11, fill: "#a1a1aa" }} />
            <YAxis
              tick={{ fontSize: 11, fill: "#a1a1aa" }}
              tickFormatter={(v) => `₹${Math.round(Number(v) / 1000)}k`}
            />
            <Tooltip
              contentStyle={{
                backgroundColor: "#111114",
                borderColor: "#f97316",
                borderRadius: "12px",
                color: "#fafafa",
                fontSize: "12px",
              }}
              formatter={(value: number) => [
                `₹${Math.round(Number(value)).toLocaleString("en-IN")}`,
                "Realized P&L",
              ]}
            />
            <Bar dataKey="realized_pnl" radius={[6, 6, 0, 0]}>
              {rows.map((r) => (
                <Cell key={r.month} fill={r.realized_pnl >= 0 ? "#f97316" : "#f43f5e"} />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
