import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { EquityPoint } from "../types/api";

interface EquityChartProps {
  points: EquityPoint[];
}

export function EquityChart({ points }: EquityChartProps) {
  if (points.length === 0) {
    return (
      <div className="flex h-64 items-center justify-center rounded-2xl border border-zinc-200 bg-white text-sm text-zinc-500 dark:border-zinc-800 dark:bg-obsidian-900 dark:text-zinc-400">
        Equity snapshots appear here after your first EOD scan or paper trade.
      </div>
    );
  }

  return (
    <div className="rounded-2xl border border-zinc-200 bg-white p-5 shadow-sm dark:border-zinc-800 dark:bg-obsidian-900">
      <div className="mb-4 flex items-center justify-between">
        <div>
          <h3 className="text-sm font-bold text-zinc-900 dark:text-white">Portfolio Equity Curve (₹)</h3>
          <p className="text-xs text-zinc-500 dark:text-zinc-400">Mark-to-market daily progression</p>
        </div>
      </div>
      <div className="h-64 w-full">
        <ResponsiveContainer width="100%" height="100%">
          <AreaChart data={points} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
            <defs>
              <linearGradient id="orangeEq" x1="0" y1="0" x2="0" y2="1">
                <stop offset="5%" stopColor="#f97316" stopOpacity={0.38} />
                <stop offset="95%" stopColor="#f97316" stopOpacity={0.02} />
              </linearGradient>
            </defs>
            <CartesianGrid strokeDasharray="3 3" stroke="#27272f" opacity={0.35} />
            <XAxis dataKey="date" tick={{ fontSize: 11, fill: "#a1a1aa" }} />
            <YAxis
              domain={["auto", "auto"]}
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
              formatter={(value: number, name: string) => [
                name === "drawdown_pct"
                  ? `${Number(value).toFixed(2)}%`
                  : `₹${Math.round(Number(value)).toLocaleString("en-IN")}`,
                name === "total_equity" ? "MTM Equity" : "Drawdown",
              ]}
            />
            <Area
              type="monotone"
              dataKey="total_equity"
              stroke="#f97316"
              strokeWidth={2.5}
              fill="url(#orangeEq)"
            />
          </AreaChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
