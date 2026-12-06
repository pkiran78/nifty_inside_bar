import type { DashboardSummary } from "../types/api";

interface KpiGridProps {
  dashboard: DashboardSummary;
}

function formatInr(val: number): string {
  const sign = val < 0 ? "-" : "";
  return `${sign}₹${Math.abs(Math.round(val)).toLocaleString("en-IN")}`;
}

export function KpiGrid({ dashboard }: KpiGridProps) {
  const cards = [
    {
      label: "Total MTM Equity",
      value: formatInr(dashboard.mtm_equity),
      sub: `${dashboard.cumulative_return_pct >= 0 ? "+" : ""}${dashboard.cumulative_return_pct.toFixed(2)}% vs ₹${Math.round(dashboard.config.initial_capital).toLocaleString("en-IN")}`,
      accent: "text-orange-500",
    },
    {
      label: "Available Cash",
      value: formatInr(dashboard.available_cash),
      sub: `Deployed: ${formatInr(dashboard.deployed_cost)}`,
      accent: "text-zinc-900 dark:text-white",
    },
    {
      label: "Realized P&L",
      value: formatInr(dashboard.realized_pnl),
      sub: `${dashboard.closed_trades_count} closed (${dashboard.win_rate_pct.toFixed(1)}% WR)`,
      accent: dashboard.realized_pnl >= 0 ? "text-emerald-500" : "text-rose-500",
    },
    {
      label: "Unrealized P&L",
      value: formatInr(dashboard.unrealized_pnl),
      sub: `Holdings: ${formatInr(dashboard.holdings_value)}`,
      accent: dashboard.unrealized_pnl >= 0 ? "text-emerald-500" : "text-rose-500",
    },
    {
      label: "Active Slots",
      value: `${dashboard.open_slots} / ${dashboard.max_slots}`,
      sub: `${Math.max(0, dashboard.max_slots - dashboard.open_slots)} slots free`,
      accent: "text-orange-500",
    },
    {
      label: "Next Slot Capital",
      value: formatInr(dashboard.next_slot_allocation),
      sub:
        dashboard.config.exit_mode === "trailing_sl"
          ? `No Target · ${dashboard.config.trail_pct ?? dashboard.config.sl_pct}% Trail SL`
          : `+${dashboard.config.target_pct}% Target / -${dashboard.config.sl_pct}% SL`,
      accent: "text-zinc-900 dark:text-white",
    },
  ];

  return (
    <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
      {cards.map((card) => (
        <div
          key={card.label}
          className="rounded-2xl border border-zinc-200 bg-white p-4 shadow-sm dark:border-zinc-800 dark:bg-obsidian-900"
        >
          <div className="text-[11px] font-semibold uppercase tracking-wider text-zinc-500 dark:text-zinc-400">
            {card.label}
          </div>
          <div className={`mt-1.5 text-lg font-extrabold tabular-nums ${card.accent}`}>{card.value}</div>
          <div className="mt-1 truncate text-xs text-zinc-500 dark:text-zinc-400">{card.sub}</div>
        </div>
      ))}
    </div>
  );
}
