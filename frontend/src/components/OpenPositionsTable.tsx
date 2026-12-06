import { Trash2 } from "lucide-react";
import type { PaperTrade } from "../types/api";

interface OpenPositionsTableProps {
  trades: PaperTrade[];
  onCloseTrade: (trade: PaperTrade) => void;
  onDeleteTrade: (trade: PaperTrade) => void;
}

export function OpenPositionsTable({
  trades,
  onCloseTrade,
  onDeleteTrade,
}: OpenPositionsTableProps) {
  if (trades.length === 0) {
    return (
      <div className="rounded-2xl border border-zinc-200 bg-white p-8 text-center text-sm text-zinc-500 dark:border-zinc-800 dark:bg-obsidian-900 dark:text-zinc-400">
        No open paper positions right now. Pick top-ranked Buy Signals from the Screener tab or log a manual buy.
      </div>
    );
  }

  return (
    <div className="overflow-hidden rounded-2xl border border-zinc-200 bg-white shadow-sm dark:border-zinc-800 dark:bg-obsidian-900">
      <div className="overflow-x-auto">
        <table className="min-w-full divide-y divide-zinc-200 text-sm dark:divide-zinc-800">
          <thead className="bg-zinc-100/80 text-xs uppercase tracking-wider text-zinc-600 dark:bg-obsidian-950 dark:text-zinc-400">
            <tr>
              <th className="px-4 py-3 text-left">Symbol</th>
              <th className="px-4 py-3 text-left">Entry Date</th>
              <th className="px-4 py-3 text-right">Qty &times; Buy</th>
              <th className="px-4 py-3 text-right">Live CMP</th>
              <th className="px-4 py-3 text-right">Unrealized P&amp;L</th>
              <th className="px-4 py-3 text-right">Target / Peak &amp; SL</th>
              <th className="px-4 py-3 text-center">Alert</th>
              <th className="px-4 py-3 text-right">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-zinc-200 dark:divide-zinc-800/80">
            {trades.map((t) => {
              const pnl = t.unrealized_pnl ?? 0;
              const pct = t.unrealized_pct ?? 0;
              const alert = t.action_alert ?? "HOLD";
              return (
                <tr key={t.id} className="transition hover:bg-orange-500/5 dark:hover:bg-orange-500/10">
                  <td className="px-4 py-3">
                    <div className="font-bold text-zinc-900 dark:text-white">{t.symbol}</div>
                    <div className="text-xs text-zinc-500 dark:text-zinc-400">
                      ₹{Math.round(t.invested_amount).toLocaleString("en-IN")}
                    </div>
                  </td>
                  <td className="px-4 py-3 text-xs text-zinc-600 dark:text-zinc-300">{t.entry_date}</td>
                  <td className="px-4 py-3 text-right tabular-nums">
                    <span className="font-semibold">{t.qty}</span> &times; ₹{t.entry_price.toFixed(2)}
                  </td>
                  <td className="px-4 py-3 text-right font-semibold tabular-nums text-orange-500">
                    ₹{(t.live_cmp ?? t.entry_price).toFixed(2)}
                  </td>
                  <td className={`px-4 py-3 text-right font-bold tabular-nums ${pnl >= 0 ? "text-emerald-500" : "text-rose-500"}`}>
                    <div>
                      {pnl >= 0 ? "+" : "-"}₹{Math.abs(Math.round(pnl)).toLocaleString("en-IN")}
                    </div>
                    <div className="text-xs">
                      {pct >= 0 ? "+" : ""}
                      {pct.toFixed(2)}%
                    </div>
                  </td>
                  <td className="px-4 py-3 text-right text-xs tabular-nums">
                    {t.exit_mode === "trailing_sl" ? (
                      <>
                        <div className="text-emerald-500">
                          Peak: ₹{(t.peak_price ?? t.entry_price).toFixed(2)}
                        </div>
                        <div className="text-rose-500">
                          Trail SL (-{t.trail_pct ?? 20}%): ₹{t.sl_price.toFixed(2)}
                        </div>
                      </>
                    ) : (
                      <>
                        <div className="text-emerald-500">
                          T: ₹{(t.target_price ?? t.entry_price * 1.2).toFixed(2)}
                        </div>
                        <div className="text-rose-500">SL: ₹{t.sl_price.toFixed(2)}</div>
                      </>
                    )}
                  </td>
                  <td className="px-4 py-3 text-center">
                    <span
                      className={`inline-flex rounded-full px-2.5 py-0.5 text-xs font-bold ${
                        alert === "TARGET HIT"
                          ? "bg-emerald-500/20 text-emerald-500"
                          : alert === "SL HIT"
                          ? "bg-rose-500/20 text-rose-500"
                          : "bg-zinc-200 text-zinc-700 dark:bg-zinc-800 dark:text-zinc-300"
                      }`}
                    >
                      {alert}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-right">
                    <div className="inline-flex items-center gap-1.5">
                      <button
                        onClick={() => onCloseTrade(t)}
                        className="rounded-lg bg-orange-500 px-2.5 py-1 text-xs font-semibold text-black hover:bg-orange-400"
                      >
                        Close
                      </button>
                      <button
                        onClick={() => onDeleteTrade(t)}
                        title="Delete trade entry"
                        className="rounded-lg border border-zinc-300 p-1 text-zinc-500 hover:border-rose-500 hover:text-rose-500 dark:border-zinc-700"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}
