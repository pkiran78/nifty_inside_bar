import { Download } from "lucide-react";
import { useMemo, useState } from "react";
import { getTradesCsvUrl } from "../api/client";
import type { AccountType, PaperTrade } from "../types/api";

interface ClosedTradesTableProps {
  trades: PaperTrade[];
  account?: AccountType;
}

export function ClosedTradesTable({ trades, account = "auto" }: ClosedTradesTableProps) {
  const [yearFilter, setYearFilter] = useState("ALL");
  const [reasonFilter, setReasonFilter] = useState("ALL");

  const years = useMemo(() => {
    const yrs = new Set<string>();
    trades.forEach((t) => {
      if (t.exit_date) yrs.add(t.exit_date.slice(0, 4));
    });
    return Array.from(yrs).sort().reverse();
  }, [trades]);

  const filtered = useMemo(() => {
    return trades.filter((t) => {
      if (yearFilter !== "ALL" && (!t.exit_date || !t.exit_date.startsWith(yearFilter))) {
        return false;
      }
      if (reasonFilter !== "ALL" && t.exit_reason !== reasonFilter) {
        return false;
      }
      return true;
    });
  }, [trades, yearFilter, reasonFilter]);

  return (
    <div className="rounded-2xl border border-zinc-200 bg-white shadow-sm dark:border-zinc-800 dark:bg-obsidian-900">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-zinc-200 px-5 py-4 dark:border-zinc-800">
        <div>
          <h3 className="text-sm font-bold text-zinc-900 dark:text-white">
            Closed Trades Ledger ({filtered.length})
          </h3>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <select
            value={yearFilter}
            onChange={(e) => setYearFilter(e.target.value)}
            className="rounded-xl border border-zinc-300 bg-zinc-50 px-3 py-1.5 text-xs font-medium dark:border-zinc-700 dark:bg-obsidian-950 dark:text-zinc-200"
          >
            <option value="ALL">All Years</option>
            {years.map((y) => (
              <option key={y} value={y}>
                {y}
              </option>
            ))}
          </select>

          <select
            value={reasonFilter}
            onChange={(e) => setReasonFilter(e.target.value)}
            className="rounded-xl border border-zinc-300 bg-zinc-50 px-3 py-1.5 text-xs font-medium dark:border-zinc-700 dark:bg-obsidian-950 dark:text-zinc-200"
          >
            <option value="ALL">All Reasons</option>
            <option value="TARGET">TARGET</option>
            <option value="TARGET_GAP">TARGET_GAP</option>
            <option value="SL">SL</option>
            <option value="SL_GAP">SL_GAP</option>
            <option value="TRAIL_SL">TRAIL_SL</option>
            <option value="TRAIL_SL_GAP">TRAIL_SL_GAP</option>
            <option value="MANUAL">MANUAL</option>
          </select>

          <a
            href={getTradesCsvUrl("CLOSED", account)}
            className="inline-flex items-center gap-1.5 rounded-xl bg-orange-500 px-3 py-1.5 text-xs font-semibold text-black hover:bg-orange-400"
          >
            <Download className="h-3.5 w-3.5" />
            Export CSV
          </a>
        </div>
      </div>

      {filtered.length === 0 ? (
        <div className="p-8 text-center text-sm text-zinc-500 dark:text-zinc-400">
          No closed trades match the selected filters yet.
        </div>
      ) : (
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-zinc-200 text-sm dark:divide-zinc-800">
            <thead className="bg-zinc-100/80 text-xs uppercase tracking-wider text-zinc-600 dark:bg-obsidian-950 dark:text-zinc-400">
              <tr>
                <th className="px-4 py-3 text-left">Symbol</th>
                <th className="px-4 py-3 text-left">Entry &rarr; Exit</th>
                <th className="px-4 py-3 text-right">Buy &rarr; Sell (₹)</th>
                <th className="px-4 py-3 text-right">Qty</th>
                <th className="px-4 py-3 text-center">Reason</th>
                <th className="px-4 py-3 text-right">P&amp;L (₹)</th>
                <th className="px-4 py-3 text-right">Return %</th>
                <th className="px-4 py-3 text-right">Hold</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-zinc-200 dark:divide-zinc-800/80">
              {filtered.map((t) => {
                const pnl = t.realized_pnl ?? 0;
                const ret = t.return_pct ?? 0;
                return (
                  <tr key={t.id} className="hover:bg-orange-500/5 dark:hover:bg-orange-500/10">
                    <td className="px-4 py-3 font-bold text-zinc-900 dark:text-white">{t.symbol}</td>
                    <td className="px-4 py-3 text-xs text-zinc-500 dark:text-zinc-400">
                      {t.entry_date} &rarr; {t.exit_date}
                    </td>
                    <td className="px-4 py-3 text-right tabular-nums">
                      ₹{t.entry_price.toFixed(2)} &rarr; ₹{(t.exit_price ?? 0).toFixed(2)}
                    </td>
                    <td className="px-4 py-3 text-right tabular-nums">{t.qty}</td>
                    <td className="px-4 py-3 text-center">
                      <span
                        className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                          (t.exit_reason || "").startsWith("TARGET")
                            ? "bg-emerald-500/15 text-emerald-500"
                            : (t.exit_reason || "").includes("SL")
                            ? "bg-rose-500/15 text-rose-500"
                            : "bg-zinc-200 text-zinc-700 dark:bg-zinc-800 dark:text-zinc-300"
                        }`}
                      >
                        {t.exit_reason}
                      </span>
                    </td>
                    <td className={`px-4 py-3 text-right font-bold tabular-nums ${pnl >= 0 ? "text-emerald-500" : "text-rose-500"}`}>
                      {pnl >= 0 ? "+" : "-"}₹{Math.abs(Math.round(pnl)).toLocaleString("en-IN")}
                    </td>
                    <td className={`px-4 py-3 text-right font-semibold tabular-nums ${ret >= 0 ? "text-emerald-500" : "text-rose-500"}`}>
                      {ret >= 0 ? "+" : ""}
                      {ret.toFixed(2)}%
                    </td>
                    <td className="px-4 py-3 text-right text-xs text-zinc-500">{t.hold_days ?? 0}d</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
